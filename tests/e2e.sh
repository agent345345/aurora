#!/usr/bin/env bash
# Aurora Media Engine end-to-end test suite (TAP output)
# Usage: tests/e2e.sh --engine /path/to/aurora-engine --probe /path/to/aurora-probe [--brand]
#
# The suite exercises the operations the Aurora CLI advertises: probe, encode,
# scale, trim, thumbnail, GIF, audio extraction and failure handling. It works
# against a stock FFmpeg binary too, which makes A/B verification possible.

set -u
set -o pipefail

ENGINE=""
PROBE=""
REQUIRE_BRAND=0

while [ $# -gt 0 ]; do
    case "$1" in
        --engine) ENGINE="$2"; shift 2 ;;
        --probe)  PROBE="$2";  shift 2 ;;
        --brand)  REQUIRE_BRAND=1; shift ;;
        -h|--help) sed -n '2,7p' "$0"; exit 0 ;;
        *) echo "unknown argument: $1" >&2; exit 2 ;;
    esac
done

if [ -z "$ENGINE" ] || [ -z "$PROBE" ]; then
    echo "usage: $0 --engine PATH --probe PATH [--brand]" >&2
    exit 2
fi
if [ ! -x "$ENGINE" ]; then echo "engine not executable: $ENGINE" >&2; exit 2; fi
if [ ! -x "$PROBE" ];  then echo "probe not executable: $PROBE" >&2; exit 2; fi

WORK="$(mktemp -d "${TMPDIR:-/tmp}/aurora-e2e.XXXXXX")" || exit 2
trap 'rm -rf "$WORK"' EXIT

pass=0
fail=0
n=0

ok() {
    n=$((n + 1)); pass=$((pass + 1))
    printf 'ok %d - %s\n' "$n" "$1"
}

not_ok() {
    n=$((n + 1)); fail=$((fail + 1))
    printf 'not ok %d - %s\n' "$n" "$1"
    [ $# -gt 1 ] && printf '# %s\n' "$2" | sed 's/^/# /'
}

# run_ok DESC CMD...
run_ok() {
    local desc="$1"; shift
    local log="$WORK/cmd.log"
    if "$@" >"$log" 2>&1; then
        ok "$desc"
    else
        not_ok "$desc" "$(tail -5 "$log")"
    fi
}

probe_json() {
    "$PROBE" -v error -print_format json -show_format -show_streams "$1" 2>/dev/null
}

field() { # FILE EXPR
    probe_json "$1" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(eval(sys.argv[1], {"d": d, "streams": d.get("streams", []), "fmt": d.get("format", {})}))' "$2" 2>/dev/null
}

num_close() { # ACTUAL EXPECTED TOLERANCE
    python3 -c 'import sys; a,b,t=map(float,sys.argv[1:]); sys.exit(0 if abs(a-b)<=t else 1)' "$1" "$2" "$3" 2>/dev/null
}

# --- 0. engine identity -----------------------------------------------------
VERSION_TEXT="$("$ENGINE" -version 2>&1)"
run_ok "engine starts and reports a version" "$ENGINE" -version
if printf '%s' "$VERSION_TEXT" | grep -q 'FFmpeg'; then
    ok "version keeps FFmpeg attribution"
else
    not_ok "version keeps FFmpeg attribution" "no FFmpeg credit found"
fi
if [ "$REQUIRE_BRAND" -eq 1 ]; then
    if printf '%s' "$VERSION_TEXT" | grep -qi 'aurora'; then
        ok "branded version banner"
    else
        not_ok "branded version banner" "$(printf '%s' "$VERSION_TEXT" | head -1)"
    fi
fi

# --- 1. synthetic source ----------------------------------------------------
VENC="libx264"; VOPTS=(-preset ultrafast -crf 28)
if ! "$ENGINE" -hide_banner -loglevel error -encoders 2>/dev/null | grep -q ' libx264 '; then
    VENC="mpeg4"; VOPTS=(-q:v 5)
fi
SRC="$WORK/source.mp4"
run_ok "generate 4s test source (${VENC})" \
    "$ENGINE" -hide_banner -loglevel error -y \
    -f lavfi -i "testsrc2=size=640x360:rate=30:duration=4" \
    -f lavfi -i "sine=frequency=440:sample_rate=48000:duration=4" \
    -shortest -c:v "$VENC" "${VOPTS[@]}" -pix_fmt yuv420p -c:a aac -b:a 96k "$SRC"

if [ -s "$SRC" ]; then
    ok "source file is non-empty"
else
    not_ok "source file is non-empty" "source missing"
    echo "1..$n"; printf '# %d passed, %d failed\n' "$pass" "$fail"
    exit 1
fi

check_field() { # DESC FILE EXPR EXPECTED
    local desc="$1" file="$2" expr="$3" expected="$4"
    local got; got="$(field "$file" "$expr")"
    if printf '%s' "$got" | grep -qx "$expected"; then
        ok "$desc"
    else
        not_ok "$desc" "got '$got', want '$expected'"
    fi
}

# --- 2. probe ---------------------------------------------------------------
check_field "probe reports 640x360" "$SRC" 'streams[0]["width"], streams[0]["height"]' "(640, 360)"
check_field "probe reports 30 fps" "$SRC" 'round(eval(streams[0]["r_frame_rate"]), 2)' "30.0"

# --- 3. H.264 encode (the core use case) ------------------------------------
OUT="$WORK/encode.mp4"
if [ "$VENC" = "libx264" ]; then
    run_ok "encode H.264 MP4" \
        "$ENGINE" -hide_banner -loglevel error -y -i "$SRC" \
        -c:v libx264 -preset medium -crf 23 -pix_fmt yuv420p \
        -c:a aac -b:a 128k -movflags +faststart "$OUT"
    check_field "output codec is h264" "$OUT" 'streams[0]["codec_name"]' "h264"
else
    run_ok "encode MPEG-4 MP4 (no H.264 encoder in this build)" \
        "$ENGINE" -hide_banner -loglevel error -y -i "$SRC" \
        -c:v mpeg4 -q:v 3 -c:a aac -b:a 128k -movflags +faststart "$OUT"
    check_field "output codec is mpeg4" "$OUT" 'streams[0]["codec_name"]' "mpeg4"
fi
check_field "output keeps audio" "$OUT" 'next((s["codec_name"] for s in streams if s["codec_type"]=="audio"), "none")' "aac"
if [ -s "$OUT" ]; then ok "encoded file is non-empty"; else not_ok "encoded file is non-empty"; fi

# faststart: moov should appear before mdat
if python3 - "$OUT" <<'PY'
import sys
b = open(sys.argv[1], 'rb').read(2_000_000)
m, d = b.find(b'moov'), b.find(b'mdat')
sys.exit(0 if 0 <= m and (d < 0 or m < d) else 1)
PY
then ok "faststart places moov before mdat"; else not_ok "faststart places moov before mdat"; fi

# --- 4. scale ---------------------------------------------------------------
SCALED="$WORK/scaled.mp4"
run_ok "scale to 320x180" \
    "$ENGINE" -hide_banner -loglevel error -y -i "$SRC" \
    -vf scale=320:180 -c:v "$VENC" "${VOPTS[@]}" -c:a copy "$SCALED"
check_field "scaled dimensions are 320x180" "$SCALED" 'streams[0]["width"], streams[0]["height"]' "(320, 180)"

# --- 5. trim (stream copy) --------------------------------------------------
TRIMMED="$WORK/trimmed.mp4"
run_ok "trim stream copy 1.0s..2.5s" \
    "$ENGINE" -hide_banner -loglevel error -y -ss 1.0 -i "$SRC" -t 1.5 -c copy "$TRIMMED"
DUR="$(field "$TRIMMED" 'round(float(fmt["duration"]), 1)')"
if num_close "$DUR" 1.5 0.35; then
    ok "trimmed duration is ~1.5s (got ${DUR}s)"
else
    not_ok "trimmed duration is ~1.5s" "got ${DUR:-?}s"
fi

# --- 6. thumbnail -----------------------------------------------------------
THUMB="$WORK/thumb.jpg"
run_ok "extract thumbnail at 2s" \
    "$ENGINE" -hide_banner -loglevel error -y -ss 2 -i "$SRC" -frames:v 1 -vf scale=480:-2 -q:v 3 "$THUMB"
if [ -s "$THUMB" ] && [ "$(head -c 2 "$THUMB" | od -An -tx1 | tr -d ' \n')" = "ffd8" ]; then
    ok "thumbnail is a valid JPEG"
else
    not_ok "thumbnail is a valid JPEG"
fi

# --- 7. GIF ----------------------------------------------------------------
GIF="$WORK/anim.gif"
run_ok "render 12fps GIF" \
    "$ENGINE" -hide_banner -loglevel error -y -ss 0 -t 1.5 -i "$SRC" \
    -vf "fps=12,scale=320:-1:flags=lanczos" -loop 0 "$GIF"
if [ "$(head -c 6 "$GIF" 2>/dev/null)" = "GIF89a" ] || [ "$(head -c 6 "$GIF" 2>/dev/null)" = "GIF87a" ]; then
    ok "GIF header is valid"
else
    not_ok "GIF header is valid"
fi

# --- 8. audio extraction ----------------------------------------------------
M4A="$WORK/audio.m4a"
run_ok "extract AAC audio to M4A" \
    "$ENGINE" -hide_banner -loglevel error -y -i "$SRC" -vn -c:a aac -b:a 128k "$M4A"
check_field "M4A contains AAC" "$M4A" 'next((s["codec_name"] for s in streams if s["codec_type"]=="audio"), "none")' "aac"

# --- 9. failure handling ----------------------------------------------------
if "$ENGINE" -hide_banner -loglevel error -y -i "$WORK/does-not-exist.mkv" "$WORK/nope.mp4" >"$WORK/err.log" 2>&1; then
    not_ok "missing input fails cleanly" "engine returned success"
else
    if grep -qiE 'no such file|invalid|not found' "$WORK/err.log"; then
        ok "missing input fails with a useful message"
    else
        not_ok "missing input fails with a useful message" "$(tail -2 "$WORK/err.log")"
    fi
fi
if [ -e "$WORK/nope.mp4" ]; then
    not_ok "failed run leaves no bogus output"
else
    ok "failed run leaves no bogus output"
fi

# --- 10. quality sanity (SSIM vs source, if supported) ----------------------
SSIM="$("$ENGINE" -hide_banner -i "$OUT" -i "$SRC" -lavfi ssim -f null - 2>&1 | grep -o 'All:[0-9.]*' | tail -1 | cut -d: -f2)"
if [ -n "$SSIM" ]; then
    if python3 -c 'import sys; sys.exit(0 if float(sys.argv[1])>=0.90 else 1)' "$SSIM" 2>/dev/null; then
        ok "SSIM >= 0.90 (got ${SSIM})"
    else
        not_ok "SSIM >= 0.90" "got ${SSIM}"
    fi
else
    echo "# skip - SSIM filter unavailable"
fi

printf '1..%d\n' "$n"
printf '# %d passed, %d failed\n' "$pass" "$fail"
[ "$fail" -eq 0 ]

#!/usr/bin/env bash
# Aurora CLI contract tests (TAP). Exercises the user-facing `aurora` command.
# Usage: tests/cli-contract.sh --cli PATH --engine PATH --probe PATH [--brand]
set -u
CLI=""; ENGINE=""; PROBE=""; BRAND=0
while [ $# -gt 0 ]; do
    case "$1" in
        --cli) CLI="$2"; shift 2 ;;
        --engine) ENGINE="$2"; shift 2 ;;
        --probe) PROBE="$2"; shift 2 ;;
        --brand) BRAND=1; shift ;;
        *) echo "unknown argument: $1" >&2; exit 2 ;;
    esac
done
[ -n "$CLI" ] && [ -n "$ENGINE" ] && [ -n "$PROBE" ] || {
    echo "usage: $0 --cli PATH --engine PATH --probe PATH [--brand]" >&2; exit 2; }
[ -x "$CLI" ] || { echo "cli not executable: $CLI" >&2; exit 2; }

export AURORA_CORE="$ENGINE" AURORA_PROBE="$PROBE"
W="$(mktemp -d "${TMPDIR:-/tmp}/aurora-cli.XXXXXX")"; trap 'rm -rf "$W"' EXIT
n=0; pass=0; fail=0
ok(){ n=$((n+1)); pass=$((pass+1)); printf 'ok %d - %s\n' "$n" "$1"; }
bad(){ n=$((n+1)); fail=$((fail+1)); printf 'not ok %d - %s\n' "$n" "$1"; [ $# -gt 1 ] && printf '# %s\n' "$2"; }

# 1-2 identity
if "$CLI" --version >"$W/v" 2>&1 && grep -qi 'aurora' "$W/v"; then
    ok "--version is branded and exits 0"
else
    bad "--version is branded and exits 0" "$(tail -2 "$W/v" 2>/dev/null)"
fi
if "$CLI" --help >"$W/h" 2>&1 && grep -q 'convert' "$W/h" && grep -q 'probe' "$W/h"; then
    ok "--help lists core commands"
else
    bad "--help lists core commands"
fi

# source
SRC="$W/source.mp4"
"$ENGINE" -hide_banner -loglevel error -y \
    -f lavfi -i "testsrc2=size=320x180:rate=30:duration=2" \
    -f lavfi -i "sine=duration=2" -shortest \
    -c:v mpeg4 -q:v 4 -c:a aac "$SRC" 2>/dev/null
[ -s "$SRC" ] || { bad "can generate test source"; echo "1..$n"; exit 1; }

# 3 doctor
if "$CLI" doctor >"$W/doc" 2>&1; then
    ok "doctor exits 0"
else
    bad "doctor exits 0" "$(tail -3 "$W/doc")"
fi

# 4 probe json
if "$CLI" probe "$SRC" --json >"$W/p.json" 2>"$W/p.err"; then
    if python3 - "$W/p.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
st = d.get("streams") or d.get("video") or []
sys.exit(0 if st else 1)
PY
    then ok "probe --json emits parseable stream data"; else bad "probe --json emits parseable stream data"; fi
else
    bad "probe --json exits 0" "$(tail -2 "$W/p.err")"
fi

# 5 convert
OUT="$W/out.mp4"
if "$CLI" convert "$SRC" "$OUT" --preset web --quiet >"$W/c" 2>&1; then
    [ -s "$OUT" ] && ok "convert --preset web produces output" || bad "convert produces non-empty output"
else
    bad "convert --preset web exits 0" "$(tail -3 "$W/c")"
fi

# 6 overwrite guard (output must not change)
before="$(sha256sum "$OUT" 2>/dev/null | cut -d' ' -f1)"
"$CLI" convert "$SRC" "$OUT" --preset web --quiet >"$W/c2" 2>&1
rc=$?
after="$(sha256sum "$OUT" 2>/dev/null | cut -d' ' -f1)"
if [ "$rc" -ne 0 ] && [ "$before" = "$after" ]; then
    ok "existing output is protected (non-zero, unchanged)"
else
    bad "existing output is protected" "rc=$rc"
fi

# 7 --overwrite
if "$CLI" convert "$SRC" "$OUT" --preset web --overwrite --quiet >"$W/c3" 2>&1; then
    ok "--overwrite replaces output"
else
    bad "--overwrite replaces output" "$(tail -2 "$W/c3")"
fi

# 8 dry-run
DRY="$W/dry.mp4"
"$CLI" convert "$SRC" "$DRY" --preset web --dry-run >"$W/d" 2>&1
if [ ! -e "$DRY" ] && grep -q . "$W/d"; then
    ok "--dry-run prints a command and writes nothing"
else
    bad "--dry-run prints a command and writes nothing"
fi

# 9 spaces in paths
SP="$W/a file with spaces.mp4"
if "$CLI" convert "$SRC" "$SP" --preset web --quiet >"$W/s" 2>&1 && [ -s "$SP" ]; then
    ok "paths with spaces work"
else
    bad "paths with spaces work" "$(tail -2 "$W/s")"
fi

# 10 missing input
"$CLI" convert "$W/nope.mov" "$W/x.mp4" --quiet >"$W/e" 2>&1
if [ $? -ne 0 ] && grep -qiE 'not found|no such|invalid' "$W/e"; then
    ok "missing input fails with an actionable message"
else
    bad "missing input fails with an actionable message" "$(tail -2 "$W/e")"
fi

# 11 presets
if "$CLI" presets >"$W/pr" 2>&1 && grep -qi 'web' "$W/pr"; then
    ok "presets lists web"
else
    bad "presets lists web"
fi

# 12 batch
mkdir -p "$W/batch-src" "$W/batch-out"
cp "$SRC" "$W/batch-src/a.mp4"; cp "$SRC" "$W/batch-src/b.mp4"
if "$CLI" batch "$W/batch-src/*.mp4" --out-dir "$W/batch-out" --preset web --quiet >"$W/b" 2>&1; then
    count=$(find "$W/batch-out" -type f | wc -l)
    [ "$count" -ge 2 ] && ok "batch converts 2 files" || bad "batch converts 2 files" "found $count"
else
    bad "batch exits 0" "$(tail -3 "$W/b")"
fi

printf '1..%d\n# %d passed, %d failed\n' "$n" "$pass" "$fail"
[ "$fail" -eq 0 ]

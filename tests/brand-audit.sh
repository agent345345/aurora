#!/usr/bin/env bash
# Aurora release audit: brand, licensing, packaging and runtime hygiene.
# Usage: tests/brand-audit.sh --root /path/to/aurora-package [--engine PATH] [--wrapper PATH]
set -u

ROOT=""
ENGINE=""
WRAPPER=""
while [ $# -gt 0 ]; do
    case "$1" in
        --root) ROOT="$2"; shift 2 ;;
        --engine) ENGINE="$2"; shift 2 ;;
        --wrapper) WRAPPER="$2"; shift 2 ;;
        *) echo "unknown argument: $1" >&2; exit 2 ;;
    esac
done
[ -n "$ROOT" ] || { echo "--root PATH required" >&2; exit 2; }
[ -d "$ROOT" ] || { echo "no such root: $ROOT" >&2; exit 2; }

n=0; pass=0; fail=0
ok()  { n=$((n+1)); pass=$((pass+1)); printf 'ok %d - %s\n' "$n" "$1"; }
bad() { n=$((n+1)); fail=$((fail+1)); printf 'not ok %d - %s\n' "$n" "$1"; [ $# -gt 1 ] && printf '# %s\n' "$2"; }

# 1. License / attribution files must ship.
found_license=0
for f in LICENSE LICENSE.md COPYING COPYING.GPLv2 COPYING.GPLv3 COPYING.LGPLv2.1; do
    [ -f "$ROOT/$f" ] && found_license=1
done
[ "$found_license" -eq 1 ] && ok "license file present" || bad "license file present"
if [ -f "$ROOT/NOTICE" ] && grep -qi 'FFmpeg' "$ROOT/NOTICE"; then
    ok "NOTICE credits FFmpeg"
else
    bad "NOTICE credits FFmpeg"
fi

# 2. No build-machine paths leaked into shipped text files.
leaks=$(grep -rIl '/home/agent/' "$ROOT" --exclude='*.a' --exclude='*.o' 2>/dev/null | head -5)
[ -z "$leaks" ] && ok "no build-machine absolute paths in text files" || bad "no build-machine absolute paths in text files" "$leaks"

# 3. Executables are executable.
for f in "$ROOT"/bin/*; do
    [ -e "$f" ] || continue
    if [ -x "$f" ]; then ok "executable bit: $(basename "$f")"; else bad "executable bit: $(basename "$f")"; fi
done

# 4. Engine brand.
if [ -n "$ENGINE" ] && [ -x "$ENGINE" ]; then
    v="$("$ENGINE" -version 2>&1)"
    printf '%s' "$v" | grep -qi 'aurora' && ok "engine version mentions Aurora" || bad "engine version mentions Aurora" "$(printf '%s' "$v" | head -1)"
    printf '%s' "$v" | grep -qi 'ffmpeg' && ok "engine version keeps FFmpeg attribution" || bad "engine version keeps FFmpeg attribution"
    # Warn (do not fail) on stale raw banner in first line.
    if printf '%s\n' "$v" | head -1 | grep -q '^ffmpeg version'; then
        bad "engine banner is fully rebranded" "$(printf '%s\n' "$v" | head -1)"
    else
        ok "engine banner is fully rebranded"
    fi
else
    echo "# skip - no --engine given or not executable"
fi

# 5. Wrapper brand and self-description.
if [ -n "$WRAPPER" ] && [ -e "$WRAPPER" ]; then
    if "$WRAPPER" --version >/tmp/opencode/aurora-wrap-ver.$$ 2>&1; then
        grep -qi 'aurora' /tmp/opencode/aurora-wrap-ver.$$ && ok "wrapper --version is branded" || bad "wrapper --version is branded"
    else
        bad "wrapper --version exits 0" "$(cat /tmp/opencode/aurora-wrap-ver.$$ 2>/dev/null | tail -2)"
    fi
    rm -f /tmp/opencode/aurora-wrap-ver.$$
else
    echo "# skip - no --wrapper given"
fi

# 6. Docs exist.
for f in README.md CHANGELOG.md; do
    [ -s "$ROOT/$f" ] && ok "docs present: $f" || bad "docs present: $f"
done

printf '1..%d\n# %d passed, %d failed\n' "$n" "$pass" "$fail"
[ "$fail" -eq 0 ]

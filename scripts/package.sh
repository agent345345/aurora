#!/bin/sh
# Build a self-contained Aurora release tarball.
#
# Engine paths can be overridden:
#   FULL_CORE=... FULL_PROBE=... EDGE_CORE=... EDGE_PROBE=... ./scripts/package.sh
set -eu

cd "$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"

VERSION=${VERSION:-1.1.0}
NAME="aurora-$VERSION"
DIST="dist"
STAGE="$DIST/$NAME"

FULL_CORE=${FULL_CORE:-/home/agent/workspace/aurora-improver/dist/aurora-core}
FULL_PROBE=${FULL_PROBE:-/home/agent/workspace/aurora-improver/dist/aurora-probe}
# A second engine is opt-in; v1.1 has one source-built engine plus the
# VMAF companion below.
EDGE_CORE=${EDGE_CORE:-}
EDGE_PROBE=${EDGE_PROBE:-}
# A VMAF-capable companion. The source-built engine has no libvmaf, so Lens
# measures with this static build while encoding with the default engine.
MEASURE_CORE=${MEASURE_CORE:-/home/agent/workspace/aurora-engine-verify/full/aurora-core}

for f in "$FULL_CORE" "$FULL_PROBE"; do
    test -f "$f" || { echo "missing full engine: $f" >&2; exit 1; }
done
# Never package a stock engine under the Aurora name: the banner is checked
# again by tests/verify_release.py, but fail early here with a clear message.
if ! "$FULL_CORE" -hide_banner -version 2>&1 | head -1 | grep -qi aurora; then
    echo "error: $FULL_CORE is not a branded Aurora engine (banner lacks 'aurora')" >&2
    exit 1
fi

rm -rf "$STAGE"
mkdir -p "$STAGE"
git archive --format=tar HEAD | tar -xf - -C "$STAGE"

install -m 0755 "$FULL_CORE"  "$STAGE/aurora-core"
install -m 0755 "$FULL_PROBE" "$STAGE/aurora-probe"
if [ -f "$EDGE_CORE" ] && [ -f "$EDGE_PROBE" ]; then
    install -m 0755 "$EDGE_CORE"  "$STAGE/aurora-core-edge"
    install -m 0755 "$EDGE_PROBE" "$STAGE/aurora-probe-edge"
fi

# Source builds link codecs dynamically. Their RPATH is $ORIGIN/lib (flat) or
# $ORIGIN/../lib (bin/), so keep one lib/ beside the staged engines.
ENGINE_LIB=""
for d in "$(dirname "$FULL_CORE")/lib" "$(dirname "$FULL_CORE")/../lib"; do
    if [ -d "$d" ]; then ENGINE_LIB=$d; break; fi
done
if [ -n "$ENGINE_LIB" ]; then
    mkdir -p "$STAGE/lib"
    cp -a "$ENGINE_LIB/." "$STAGE/lib/"
fi
# Lens needs libvmaf for its default quality metric. Only add the companion
# when the default engine is a source build without it.
if "$FULL_CORE" -hide_banner -filters 2>/dev/null | grep -q 'libvmaf'; then
    :
elif [ -f "$MEASURE_CORE" ] && "$MEASURE_CORE" -hide_banner -filters 2>/dev/null | grep -q 'libvmaf'; then
    install -m 0755 "$MEASURE_CORE" "$STAGE/aurora-measure"
else
    echo "warning: no libvmaf-capable measure engine; Lens will fall back to SSIM" >&2
fi

LENS_DIR=${LENS_DIR:-$PWD/lens}
if [ -f "$LENS_DIR/aurora_lens.py" ] && [ -f "$LENS_DIR/aurora-lens" ]; then
    install -d "$STAGE/lens"
    install -m 0755 "$LENS_DIR/aurora-lens" "$STAGE/lens/aurora-lens"
    install -m 0644 "$LENS_DIR/aurora_lens.py" "$STAGE/lens/aurora_lens.py"
    for f in README.md NOTICE LICENSE; do
        [ -f "$LENS_DIR/$f" ] && install -m 0644 "$LENS_DIR/$f" "$STAGE/lens/$f"
    done
fi
chmod 0755 "$STAGE/aurora" "$STAGE/install.sh" "$STAGE"/tests/*.sh

(
    cd "$STAGE"
    files="aurora aurora-core aurora-probe README.md LICENSE NOTICE SOURCE.md CHANGELOG.md install.sh"
    for f in COPYING.*; do [ -f "$f" ] && files="$files $f"; done
    [ -f aurora-core-edge ] && files="$files aurora-core-edge aurora-probe-edge"
    [ -f aurora-measure ] && files="$files aurora-measure"
    [ -f lens/aurora_lens.py ] && files="$files lens/aurora-lens lens/aurora_lens.py"
    sha256sum $files > SHA256SUMS
    if [ -d lib ]; then
        find lib -type f -exec sha256sum {} + | sort -k2 >> SHA256SUMS
    fi
)

tarball="$DIST/$NAME-linux-x86_64.tar.gz"
tar -C "$DIST" -czf "$tarball" "$NAME"
sha256sum "$tarball" | sed "s#  $DIST/#  #" > "$tarball.sha256"

echo "built $tarball"
cat "$tarball.sha256"

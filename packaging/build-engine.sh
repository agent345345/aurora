#!/bin/sh
# Build a source-branded Aurora engine from FFmpeg.
# Usage: sh packaging/build-engine.sh /path/to/ffmpeg-source
set -eu
src=${1:?usage: build-engine.sh /path/to/ffmpeg-source}
here=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$src"
git apply --check "$here/patches/0001-aurora-rebrand.patch" 2>/dev/null || {
    echo "patch does not apply; check the FFmpeg version" >&2; exit 1; }
git apply "$here/patches/0001-aurora-rebrand.patch"
./configure --disable-doc --disable-debug --enable-gpl --enable-version3 \
    --enable-libx264 --enable-libx265 --enable-libvpx --enable-libopus \
    --enable-libmp3lame --enable-libaom --enable-libdav1d
make -j"$(nproc)" ffmpeg ffprobe
echo "built: $src/ffmpeg and $src/ffprobe"
echo "install: cp ffmpeg $here/lib/aurora/aurora-core; cp ffprobe $here/lib/aurora/aurora-probe"

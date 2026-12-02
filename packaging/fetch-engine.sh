#!/bin/sh
# Download a full-featured FFmpeg static build and install it as the Aurora
# engine. Set AURORA_ENGINE_URL to use a mirror.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
url=${AURORA_ENGINE_URL:-https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-amd64-static.tar.xz}
tmp=${TMPDIR:-/tmp}/aurora-engine.$$
trap 'rm -rf "$tmp"' EXIT INT TERM
mkdir -p "$tmp"
echo "Downloading media engine (FFmpeg 7.0.2 static, GPLv3)..."
curl -fL --retry 3 -o "$tmp/ffmpeg.tar.xz" "$url"
tar -xJf "$tmp/ffmpeg.tar.xz" -C "$tmp"
src=$(find "$tmp" -maxdepth 1 -type d -name 'ffmpeg-*-static' | head -1)
[ -n "$src" ] || { echo "unexpected archive layout" >&2; exit 1; }
mkdir -p "$here/lib/aurora"
cp "$src/ffmpeg" "$here/lib/aurora/aurora-core"
cp "$src/ffprobe" "$here/lib/aurora/aurora-probe"
chmod +x "$here/lib/aurora/aurora-core" "$here/lib/aurora/aurora-probe"
python3 - "$here/lib/aurora/aurora-core" <<'PY'
import sys
p = sys.argv[1]
b = open(p, 'rb').read()
old = b'\x00ffmpeg\x00'
if old in b:
    open(p, 'wb').write(b.replace(old, b'\x00aurora\x00'))
PY
"$here/lib/aurora/aurora-core" -hide_banner -version | head -1
echo "Engine installed: $here/lib/aurora/aurora-core"

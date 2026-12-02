#!/bin/sh
# Reproduce the Aurora Lens demo from a synthetic source.
# Requires an FFmpeg-compatible engine with libx264 + libvmaf.
set -eu
DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$DIR"
ENGINE="${AURORA_FFMPEG:-${1:-}}"
if [ -z "$ENGINE" ]; then
    echo "usage: $0 /path/to/aurora-core   (or set AURORA_FFMPEG)" >&2
    exit 2
fi
mkdir -p demo
if [ ! -f demo/aurora-demo-source.mp4 ]; then
    "$ENGINE" -hide_banner -loglevel error \
        -f lavfi -i "testsrc2=size=1280x720:rate=30,noise=alls=6:allf=t+u" \
        -f lavfi -i "sine=frequency=330:sample_rate=48000" \
        -t 8 -c:v libx264 -preset ultrafast -crf 18 -pix_fmt yuv420p \
        -c:a aac -b:a 128k -y demo/aurora-demo-source.mp4
fi
./aurora-lens analyze demo/aurora-demo-source.mp4 \
    --engine "$ENGINE" --resolutions 720,480 --crfs 22,27,32 \
    --samples 2 --sample-duration 1 --measure-height 480 \
    --target 93 --ladder 95,92 \
    --json demo/aurora-lens-report.json | tee demo/aurora-lens-report.txt

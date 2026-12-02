# Aurora engine 1.1.0 — build provenance

This directory contains the source-built Aurora engine (`aurora-core` and
`aurora-probe`). It is a rebranded FFmpeg 9.1.git build with external codec
libraries enabled and x86 SIMD assembly enabled.

## Upstream

| item | value |
| --- | --- |
| project | FFmpeg 9.1.git |
| commit | `c8df5bb` |
| source | https://github.com/FFmpeg/FFmpeg |
| license | GPL-2.0-or-later (build enables GPL) |

The identity patch is `patches/0001-aurora-identity.patch` in the release
repository. It only changes `fftools/` program names, banner text, usage text
and ffprobe JSON identity; no codec, muxer, demuxer or filter code is modified.

## Configure

```sh
export PATH=/home/agent/workspace/local-prefix/usr/bin:$PATH
export PKG_CONFIG_PATH=/home/agent/workspace/local-prefix/usr/lib/x86_64-linux-gnu/pkgconfig

./configure --prefix="$PWD/build" --disable-doc --disable-debug --enable-gpl \
  --enable-libx264 --enable-libx265 --enable-libvpx --enable-libopus \
  --enable-libmp3lame --enable-libaom --enable-libdav1d --enable-zlib \
  --enable-ffmpeg --enable-ffprobe \
  --extra-cflags="-I/home/agent/workspace/local-prefix/usr/include" \
  --extra-ldflags="-L/home/agent/workspace/local-prefix/usr/lib/x86_64-linux-gnu \
    -Wl,-rpath,'\$ORIGIN/../lib' -Wl,--disable-new-dtags"
make -j3 ffmpeg ffprobe
```

x86 assembly (nasm) and autodetection are enabled. The resulting binaries use
DT_RPATH `$ORIGIN/../lib`; the required shared libraries are shipped in `lib/`
so the bundle is relocatable.

## Bundled shared libraries

`libx264.so.165`, `libx265.so.215`, `libvpx.so.12`, `libopus.so.0`,
`libmp3lame.so.0`, `libdav1d.so.7`, `libmpg123.so.0`, `libnuma.so.1`,
`liblzma.so.5`. System C/C++ runtime (glibc, libstdc++, libm, libgcc_s) is
not bundled.

## Enabled codecs (selected)

Encoders: libx264, libx264rgb, libx265, libvpx (VP8), libvpx-vp9, libaom-av1,
libopus, libmp3lame, aac, flac, ffv1, png, mjpeg, mpeg4.
Decoders: h264, hevc, vp9, av1 (native and libdav1d), opus, mp3, aac, flac.

## Verify

```sh
bin/aurora-core -version
bin/aurora-core -encoders | grep -E 'libx264|libx265|libvpx|libopus|libaom'
bin/aurora-probe -version
```

# Corresponding source

Aurora distributes GPLv3 binaries. This file identifies the exact source and
build configuration for each binary in the release, and the modifications made
by Aurora.

## `aurora-core`

- Project: FFmpeg, version **7.0.2**
- Upstream source: <https://ffmpeg.org/releases/ffmpeg-7.0.2.tar.xz>
- Binary base: the static Linux x86-64 build published at
  <https://johnvansickle.com/ffmpeg/> (its build configuration is printed by
  `aurora-core -version`)
- Aurora modification: the `program_name` string literal was changed from
  `ffmpeg` to `aurora` so the engine reports itself under the Aurora name.
  No algorithmic or codec changes were made. The same change, expressed as a
  source patch, is in `patches/0001-aurora-rebrand.patch`.
- Rebuild:

  ```sh
  curl -LO https://ffmpeg.org/releases/ffmpeg-7.0.2.tar.xz
  tar xf ffmpeg-7.0.2.tar.xz && cd ffmpeg-7.0.2
  git init -q && git add -A && git commit -qm base
  git apply /path/to/patches/0001-aurora-rebrand.patch
  ./configure --disable-doc --enable-gpl --enable-version3 \
              --enable-libx264 --enable-libx265 --enable-libvpx \
              --enable-libopus --enable-libmp3lame --enable-libaom \
              --enable-libdav1d
  make -j"$(nproc)"
  ```

## `aurora-probe`

- Project: FFmpeg, development tree at commit
  `c8df5bb` (2026-12-02), version string `9.1.git`
- Upstream source: <https://git.ffmpeg.org/ffmpeg.git>
  (`git clone https://git.ffmpeg.org/ffmpeg.git && git checkout c8df5bb`)
- Aurora modification: `patches/0001-aurora-rebrand.patch` (program name,
  version banner, and help epilogue). No codec or demuxer behaviour changes.
- Build configuration: `--disable-doc --disable-debug --enable-gpl
  --disable-x86asm --disable-autodetect --enable-ffmpeg --enable-ffprobe`
- Rebuild: apply the patch, run the configure line above, then `make ffprobe`.

## Written offer

If you received a binary and cannot obtain the corresponding source from the
upstream locations above, contact the Aurora maintainers through the repository
issue tracker and a copy of the exact source used for the binary will be made
available for at least three years, in accordance with GPLv3 section 6.

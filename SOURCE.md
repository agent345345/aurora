# Corresponding source

Aurora ships FFmpeg-based engines. They are GPL-licensed, and the complete
corresponding source for each is available.

## `aurora-core` / `aurora-probe` (default)

- Upstream: FFmpeg 9.1.git, commit `c8df5bb` (2026-12-02).
- Source delta: [`patches/0001-aurora-identity.patch`](patches/0001-aurora-identity.patch)
  changes program names, version/usage banners and ffprobe JSON identity only;
  no codec, muxer, demuxer or filter code is changed.
- Build record and exact configure line: [`patches/BUILD.md`](patches/BUILD.md).
  x86 SIMD and external codecs (x264, x265, vpx, opus, mp3lame, aom, dav1d)
  are enabled; the engine is GPL-2.0-or-later and this distribution is GPLv3.
- Upstream source: <https://github.com/FFmpeg/FFmpeg/tree/c8df5bb>
- The bundled `lib/` directory holds the shared codec libraries; keep it with
  the binaries. `aurora-core -version` prints the full build configuration.

## `aurora-measure` (optional VMAF companion)

- Upstream: FFmpeg 7.0.2 static build (`ffmpeg-7.0.2-amd64-static`).
- Modification: the embedded program name `ffmpeg` is replaced with `aurora`;
  no media code is changed. Reproduce with
  [`tools/rebrand-engine.py`](tools/rebrand-engine.py).
- Upstream source: <https://ffmpeg.org/releases/ffmpeg-7.0.2.tar.xz>
- Shipped only when the default engine lacks `libvmaf`; Aurora Lens uses it for
  VMAF measurement while encoding with the default engine.

## Additional engine builds

If a release bundles another engine build, its upstream commit, patches and
configure line are recorded in the release's `BUILD.md` and source archive.

## Release source asset

Every release includes a source archive containing:

- the FFmpeg source trees for each shipped engine,
- the Aurora rebrand patches and build record,
- a snapshot of this repository.

If the asset is missing, the same material is available from this repository
and from <https://ffmpeg.org/download.html>.

Aurora's own code is licensed under GPL-3.0-or-later; see [`LICENSE`](LICENSE).

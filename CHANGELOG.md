# Changelog

All notable changes to Aurora Media Engine are documented here.
Aurora is a rebranded, UX-focused distribution of FFmpeg; upstream media
functionality and copyright remain with the FFmpeg developers.

## 1.1.0 "Aurora" — 2026-12-02

### Added

- `convert --target-size SIZE` (alias `--size`): two-pass x264/x265 encode with
  one automatic retry when the first pass overshoots, for upload limits and
  attachment caps.
- Aurora Lens 0.1.0, bundled as `aurora lens` for VMAF/SSIM quality targeting,
  with a static `aurora-measure` companion when the default engine lacks
  `libvmaf`.
- `PREFIX=` support in `install.sh`, alongside `--prefix`, and engine libraries
  installed under `$PREFIX/bin/lib`.
- Man page, bash/zsh/fish completions, and `SOURCE.md` in the release and
  installed documentation.

### Changed

- Default engine is now a source build of FFmpeg 9.1.git (`c8df5bb`) with the
  Aurora identity patch, x86 SIMD, and libx264/libx265/libvpx/libaom/libdav1d/
  libopus/libmp3lame. Shared codec libraries ship in `lib/`.
- Release packaging handles dynamic engines and checksums `lib/`; the optional
  secondary provenance build is no longer shipped by default.

### Fixed

- Batch jobs with the same stem from different folders now reserve unique
  output names (`clip.mp4`, `clip-2.mp4`) instead of racing and losing a file;
  outputs skipped because they already exist are reported correctly.
- Container suffixes (`.webm`, `.opus`, `.m4a`) override preset defaults, and
  container-locked presets reject incompatible suffixes before encoding.
- Invalid scale/fps arguments, bad `--core`/`--probe` paths, empty outputs and
  failed jobs now exit non-zero with an actionable message.
- `aurora lens` works from extracted `bin/` trees and installed prefixes;
  `aurora lens doctor` no longer fails on an empty probe result.

### Licensing

- FFmpeg attribution and corresponding-source offer updated for the 9.1.git
  engine, its `lib/` closure, and the optional VMAF companion.

### Verification

- 25/25 engine e2e checks, 13/13 CLI unit tests, and 17/17 release checks
  (17/17 conformance) against engine `7ed05c35…`; clean-prefix install,
  `doctor`, and Lens VMAF fallback verified.

## 1.0.0 "Polar Light" — 2026-12-02

### Added — `aurora` front-end

- Zero-dependency Python CLI: `convert`, `probe`, `presets`, `doctor`, `batch`,
  `version`, with `--explain`, `--dry-run`, `--json` and `--quiet`.
- Ten quality-first presets (`web`, `web-4k`, `social`, `mobile`, `archive`,
  `audio`, `audio-flac`, `gif`, `thumb`, `remux`).
- Capability detection with transparent encoder fallback and a one-line note.
- Real progress (percentage, ETA, speed), machine-readable NDJSON events, and
  batch conversion with a manifest, collision-safe output names and
  continue-on-error semantics.
- Safety defaults: no silent overwrite, input validation, actionable hints for
  common FFmpeg failures.

### Engines

- `aurora-core` / `aurora-probe`: full-codec FFmpeg 7.0.2-static build
  (`libx264`, `libx265`, `libvpx-vp9`, `libaom-av1`, `libopus`, `libmp3lame`,
  `libvmaf`, and the usual filter set). The only modification is the embedded
  program name, applied reproducibly by `tools/rebrand-engine.py`.
- `aurora-core-edge` / `aurora-probe-edge`: source-built FFmpeg 9.1.git
  (`c8df5bb`) with `patches/0001-aurora-identity.patch`. Native encoders only
  (`mpeg4`, `aac`, `flac`, `ffv1`); intended for development and as proof that
  the rebrand builds from source.

### Licensing

- GPL-3.0 distribution with FFmpeg attribution in `NOTICE`.
- Corresponding source and the exact rebrand patch ship with every release.

### Verification

- 25/25 engine e2e checks (`tests/e2e.sh --brand`), 12/12 CLI contract checks,
  and clean-prefix install smoke tests.

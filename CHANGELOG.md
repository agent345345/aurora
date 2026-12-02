# Changelog

All notable changes to Aurora Media Engine are documented here.
Aurora is a rebranded, UX-focused distribution of FFmpeg; upstream media
functionality and copyright remain with the FFmpeg developers.

## 1.1.0 "Aurora" — 2026-12-02

### Engines

- `aurora-core` / `aurora-probe` are now a source build of FFmpeg 9.1.git
  (`c8df5bb`) with x86 SIMD and external codecs: libx264, libx265, libvpx-vp9,
  libaom-av1, libopus, libmp3lame and libdav1d. The required shared libraries
  ship in `lib/` and are found through the binaries' `$ORIGIN` RPATH.
- `aurora-measure` is bundled as a static, libvmaf-capable companion for
  Aurora Lens when the default engine has no VMAF filter.

### Added — Aurora Lens

- Per-title encode analysis: `aurora lens probe|analyze|compare|doctor`.
- VMAF/SSIM/PSNR measurement, alignment-safe sampling and preset
  recommendations. Installed as `aurora-lens` as well as a subcommand.

### CLI and packaging

- `aurora convert --target-size/--size` performs a real two-pass x264/x265
  encode with a bounded overshoot retry.
- Batch output names are reserved before workers start, so same-stem inputs
  from different folders can no longer overwrite each other.
- Release tarballs include the engine `lib/` tree, Aurora Lens, man page and
  shell completions; `install.sh` accepts both `PREFIX=` and `--prefix`.

### Verification

- Release gate: 42/42 checks pass (0 fail/warn/skip), benchmark 2 better /
  0 worse, average 0.886x size at matched VMAF.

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

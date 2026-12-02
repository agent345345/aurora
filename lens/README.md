# Aurora Lens

**Per-title encode optimization for the Aurora Media Engine.**
*See what your encoder can't.*

Stock FFmpeg tells you *how* to encode. Aurora Lens tells you **what** to encode.
It samples a title, runs a resolution × CRF grid, measures quality with VMAF,
SSIM or PSNR, finds the quality/bitrate knee, and hands you a ready-to-run
command — plus a machine-readable report and an ABR ladder.

It is exposed two ways:

```sh
aurora lens analyze wedding.mp4 --target 93   # inside the Aurora CLI
aurora-lens analyze wedding.mp4 --target 93   # standalone
```

```
$ aurora-lens analyze wedding.mp4 --target 93 --ladder 95,93,90,87

  Aurora Lens 0.1.0  ·  see what your encoder can't

  Source   wedding.mp4
           3840x2160  59.94 fps  hevc  1:42:18  48.2 GiB  67.3 Mb/s
  Method   VMAF on 3x2s segments, measured at 640p, trial preset veryfast

  Measured R-D points
    height   CRF   bitrate      quality   p5
     2160p     18   42.1 Mb/s      97.8   97.1
     2160p     23   18.4 Mb/s      95.2   94.4
     2160p     28    9.1 Mb/s      91.7   90.3
     1080p     18   12.0 Mb/s      96.9   96.0
     1080p     23    5.6 Mb/s      93.8   92.9
     1080p     28    2.9 Mb/s      89.4   87.8

  Recommended
    1080p  CRF 22.4  ~6.1 Mb/s  VMAF 93.0  (target 93)
    estimated output: 4.4 GiB for 1:42:18

  Run it
    aurora-core -i wedding.mp4 -vf 'scale=-2:1080:flags=lanczos' \
      -c:v libx264 -preset slow -crf 22.4 -c:a aac -b:a 160k wedding.aurora.mp4

  ABR ladder
    rung   resolution   CRF   bitrate      quality
    1        2160p        19   15.8 Mb/s      95.0
    2        1080p        22    6.1 Mb/s      93.0
    3        1080p        27    3.5 Mb/s      90.0
    4         720p        26    1.9 Mb/s      87.0
```

## Why

FFmpeg's defaults are generic. Every title has a different amount of grain,
motion, detail and noise, so the "right" CRF is different for every title —
and often for every *shot*. Netflix, YouTube and every serious streaming
service compute a per-title (or per-shot) encoding ladder. Aurora Lens makes
that capability a single command, with no cloud service and no proprietary
tooling.

## Install

From this directory:

```sh
./install.sh --prefix "$HOME/.local"
```

Requirements: Python 3.8+, and an FFmpeg-compatible engine (`aurora-core` or
`ffmpeg`) with `libx264` and `libvmaf`. Check with:

```sh
aurora-lens doctor
```

> **Engine note:** a minimal FFmpeg build without `--enable-libx264` or
> `--enable-libvmaf` can decode, but cannot run quality optimization. Aurora
> Lens preflights both and fails with an actionable message instead of
> producing meaningless numbers. If the engine has x264 but no libvmaf,
> `analyze` automatically uses another installed VMAF-capable engine for
> measurement only — `doctor` shows which one. Point `--engine` at a
> codec-complete build (for example the vendored FFmpeg 7.0.2 static build)
> when the branded `aurora-core` is minimal.

If the engine is not on `PATH`, point Lens at it directly:

```sh
export AURORA_CORE=/path/to/aurora-core        # canonical repo layout
export AURORA_FFMPEG=/path/to/aurora-core      # explicit Lens override
export AURORA_PROBE=/path/to/aurora-probe      # optional if next to the engine
```

`aurora lens` inherits `AURORA_CORE` from the CLI, so the same engine powers
both the normal commands and Lens.

## Commands

### `analyze` — find the best resolution and CRF

```sh
aurora-lens analyze input.mp4 --target 93
aurora-lens analyze input.mp4 --target 95 --resolutions 2160,1080,720 \
    --crfs 18,21,24,27,30 --samples 4 --sample-duration 2 --jobs 2
aurora-lens analyze input.mp4 --target 93 --ladder 95,93,90,87 \
    --json report.json --format json
```

Useful flags:

| flag | default | meaning |
| --- | --- | --- |
| `--target` | `93` | quality target (VMAF points, SSIM 0–1, PSNR dB) |
| `--metric` | `vmaf` | `vmaf`, `ssim` or `psnr` |
| `--crfs` | `18,21,24,27,30,33` | CRF values sampled |
| `--resolutions` | auto | trial heights; auto = source + next common step down |
| `--samples` | `3` | number of segments sampled across the title |
| `--sample-duration` | `2` | seconds per segment |
| `--measure-height` | `640` | quality is measured at this height (speed/accuracy trade-off) |
| `--encoder` | `libx264` | trial encoder (`libx264`, `libx265`) |
| `--measure-engine` | same as engine | engine used only for quality measurement (useful when the encode engine has no libvmaf) |
| `--trial-preset` | `veryfast` | x264 preset for trials |
| `--final-preset` | `slow` | preset written into the emitted command |
| `--jobs` | `1` | parallel trial encodes; raise on an idle machine |
| `--ladder` | off | also emit an ABR ladder for these quality targets |
| `--no-downscale` | off | only recommend at the source resolution |
| `--json PATH` | — | write the full report as JSON |
| `--keep` | off | keep trial encodes for inspection |

### `compare` — quality and bitrate delta between two files

```sh
aurora-lens compare reference.mp4 candidate.mp4 --metric vmaf
```

Reports mean/p5/min VMAF, frames measured, bitrate delta and sizes.

### `probe` — inspect a source

```sh
aurora-lens probe input.mp4 --format json
```

### `doctor` — verify the toolchain

```sh
aurora-lens doctor
```

## How it works

1. **Probe** the source (duration, resolution, fps, audio) with ffprobe.
2. **Sample** N short segments spread across the title (2 s each by default),
   which keeps a 2-hour movie to seconds of analysis footage.
3. **Trial encode** every (height, CRF) pair with libx264 at a fast preset.
4. **Measure** quality against the original segment with FFmpeg's `libvmaf`
   filter, scaled to a common measurement height so resolutions are comparable.
5. **Aggregate** frame-weighted VMAF and the 5th percentile (worst-case frames).
6. **Recommend** the lowest-bitrate point that meets the target, preferring a
   higher resolution when it is within 3% of the bitrate, then interpolate the
   CRF/bitrate to hit the target exactly.
7. **Ladder** pairs the highest quality target with the highest resolution, the
   next target with the next resolution, and so on (2160 → 1080 → 720 → 480).
   Distinct resolutions make the result usable as an HLS/DASH ladder; picking
   the globally cheapest point would collapse every rung to the smallest
   resolution.

### Measurement integrity

Trials and references use the same frame-accurate input seeking (`-ss` before
`-i`) and no `trim`, so there is no frame-rate reset and no one-frame drift.
Control tests on a 30 fps clip: source vs itself scores **VMAF 99.8**; the same
clip shifted by 0.5 s scores **21.7**, so a misaligned comparison cannot
silently pass a quality target.

## JSON report

`analyze --json report.json` emits a stable document:

```json
{
  "tool": "aurora-lens",
  "version": "0.1.0",
  "source": { "width": 1920, "height": 1080, "duration": 312.4, "...": "..." },
  "settings": { "target_vmaf": 93, "metric": "vmaf", "samples": 3 },
  "points": [
    { "height": 1080, "crf": 24, "bitrate_kbps": 4210.2, "quality": 93.8, "p5": 92.1 }
  ],
  "recommendation": {
    "height": 1080, "crf": 22.4, "estimated_bitrate_kbps": 5120.7,
    "estimated_quality": 93.0, "meets_target": true,
    "command": "aurora-core -i input.mp4 ..."
  },
  "native_alternative": {
    "height": 1920, "crf": 27.1, "estimated_bitrate_kbps": 14800.0,
    "estimated_quality": 93.0
  },
  "ladder": [ { "height": 1080, "crf": 22.4, "bitrate_kbps": 5120.7, "quality": 93.0 } ]
}
```

## Verified demo

`demo/aurora-lens-report.txt` is a real run on the synthetic 720p source in
`demo/` (2 samples × 1 s, 2 resolutions, 3 CRFs, 6 points, 46 s):

- Recommended: **480p CRF 25.7 at 538 kb/s, VMAF 93.0**
- Native alternative: **720p CRF 29.7 at 1.11 Mb/s, VMAF 93.0** — 2× bitrate for
  full resolution, shown so the trade-off is explicit
- Ladder: **720p @ VMAF 95 (1.41 Mb/s)** and **480p @ VMAF 92 (445 kb/s)**

Run it yourself with `demo/run-demo.sh /path/to/engine`.

**End-to-end proof:** executing the emitted 480p command produced a real file
at **688 kb/s total, VMAF 95.7** (target was 93). The trial preset is
conservative, so the final slow-preset encode lands slightly above target;
`demo/recommended-verification.txt` has the measurement.

## Integration with the Aurora CLI

Aurora Lens is a standalone executable *and* a library. The Aurora UX layer can
expose it as a subcommand:

```sh
aurora lens analyze input.mp4 --target 93
```

Integration is a one-line dispatch: if the first argument is `lens`, exec
`aurora-lens` with the remaining arguments and pass through stdin/stdout/exit
code. `AURORA_FFMPEG` already points at the engine, so no extra configuration
is needed. See `docs/INTEGRATION.md`.

## Performance

Measurement is the expensive part. On a 4-core machine, `--measure-height 480`
with 3×1 s samples and 4 CRF values typically finishes in 1–3 minutes for a
1080p source. On a 32-core workstation, raise `--jobs 4` and `--samples 5` for
more reliable per-shot coverage. VMAF is measured at 640p by default: this is a
proxy for 1080p VMAF and preserves the ranking between encode points, which is
what the recommendation needs.

## Honest limitations

- Trials use a faster x264 preset than the final encode. CRF is roughly
  comparable across presets, but the emitted `--final-preset slow` will usually
  be slightly better and smaller than the trial estimate.
- VMAF's default model is trained on 1080p. Measuring at 640p is a documented
  speed/accuracy trade-off; the *relative* ordering of points is stable.
- Sampling 3 segments cannot catch every difficult shot. Increase `--samples`
  for titles with highly variable content (sports, animation mixed with grain).
- Aurora Lens optimizes H.264/CRF. H.265/AV1 support is a matter of changing the
  trial encoder; the analysis approach is codec-agnostic.

## License and attribution

Aurora Lens is MIT-licensed. It calls FFmpeg as a subprocess; FFmpeg is a
separate work by the FFmpeg developers, licensed under LGPL/GPL depending on
the build. See `NOTICE` for full attribution. Aurora Lens does not claim to be
FFmpeg and does not remove FFmpeg's notices or `-version` output.

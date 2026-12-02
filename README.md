# Aurora Media Engine

**Media, illuminated.** Aurora is a rebranded, quality-first distribution of
[FFmpeg](https://ffmpeg.org/) with a human-friendly command line: named presets
instead of encoder-flag archaeology, real progress with an ETA, safe defaults,
batch manifests and machine-readable output.

The engine is FFmpeg. Aurora keeps its codec coverage, filters and drop-in flag
compatibility, and adds a small `aurora` front-end for the 90% case. FFmpeg
attribution and complete corresponding source are preserved — see
[License and attribution](#license-and-attribution).

```console
$ aurora convert holiday.mov holiday.mp4 --preset web
aurora: holiday.mov -> holiday.mp4  [web] H.264/AAC 1080p MP4 for the web
aurora: duration 3:41
  42.7%  1:34 / 3:41  1.8x  ETA 0:02:03
aurora: done in 2:03 -> holiday.mp4 (48.2 MiB)
```

## Why Aurora?

| | stock FFmpeg | Aurora |
|---|---|---|
| Typical command | a dozen codec flags to remember | `aurora convert in.mkv out.mp4 -p web` |
| Progress | frame/time/bitrate log lines | percentage, ETA, speed |
| Overwriting | silently replaces | refuses without `--overwrite` |
| Missing encoder | cryptic failure or wrong format | detects capability, falls back, says so |
| Errors | multi-page logs | one actionable line plus a hint |
| Automation | scrape stderr | `--json`, `--quiet`, `--dry-run`, `--explain` |
| Full control | yes | still yes: `--extra`, `--explain`, direct engine access |

## Install

Download the release tarball and extract it:

```sh
tar xf aurora-1.1.0-linux-x86_64.tar.gz
cd aurora-1.1.0
sudo ./install.sh               # /usr/local
# or, without root: ./install.sh --prefix "$HOME/.local"
aurora doctor
```

The release bundles one source-built default engine plus a VMAF companion:

- **`aurora-core`** — the default release engine: a full-codec Aurora/FFmpeg
  build (H.264/H.265/VP9/AV1/Opus/MP3 and the usual filter set). This is what
  `web`, `web-4k`, `mobile` and `social` use.
- **`aurora-measure`** — a static VMAF-capable companion used by Aurora Lens
  for quality measurement because the default engine has no `libvmaf`.

Engine builds that link codecs dynamically ship a `lib/` directory. Keep it
next to the binaries; `install.sh` installs it under `$PREFIX/bin/lib`.

The engines are GPL v2-or-later builds; this distribution is provided under
GPLv3. Point the CLI at any other FFmpeg build with:

```sh
AURORA_CORE=/usr/bin/ffmpeg AURORA_PROBE=/usr/bin/ffprobe \
  aurora convert in.mkv out.mp4 -p web
```

## Commands

| command | purpose |
|---|---|
| `aurora convert IN [OUT] -p PRESET` | transcode with a quality preset |
| `aurora probe IN [--json]` | human or JSON media summary |
| `aurora presets` | list presets and their settings |
| `aurora doctor [--json]` | check engines, encoders, filters, hardware |
| `aurora batch GLOB... -o DIR [-j N]` | parallel batch with a JSON manifest |
| `aurora lens ...` | per-title encode optimisation via Aurora Lens |
| `aurora version` | CLI and engine versions |

Useful flags: `--explain` (print the exact engine command), `--dry-run`,
`--overwrite`, `--ss`, `--t`, `--scale`, `--width`, `--fps`,
`--target-size SIZE`, `--metadata KEY=VALUE`, `--extra ...`, `--quiet`,
`--json`.

`convert --target-size 300KB` runs a two-pass encode and retries once if the
result overshoots, so upload limits and attachment caps are predictable.

### Presets

| preset | output | summary |
|---|---|---|
| `web` | `.mp4` | H.264/AAC, 1080p cap, CRF 20, faststart |
| `web-4k` | `.mp4` | H.264/AAC, 4K cap, CRF 22, faststart |
| `mobile` | `.mp4` | H.264/AAC, 720p cap, CRF 24, 96k audio |
| `social` | `.mp4` | 1080x1920 9:16, H.264/AAC |
| `archive` | `.mkv` | lossless FFV1 video + FLAC audio |
| `audio` | `.opus` | Opus 128k (falls back to AAC/M4A when needed) |
| `audio-flac` | `.flac` | lossless audio |
| `gif` | `.gif` | palette-generated high-quality GIF |
| `thumb` | `.jpg` | single frame at 1s, 1280px wide |
| `remux` | `.mkv` | stream copy, no re-encode |

Run `aurora presets` for the machine-readable list, or `aurora doctor` to see
which encoders the installed engine actually provides. If a preferred encoder
is missing, Aurora selects an available one and prints an honest note.

### Automation

```sh
aurora convert in.mov out.mp4 -p web --json
# {"event":"progress","media_s":1.2,"percent":24.0,"speed":1.8,"eta_s":2.7}
# {"event":"done","output":"out.mp4","bytes":1234567,"elapsed_s":3.1}
```

Exit codes: `0` success, `1` runtime failure, `2` usage error, `130`
interrupted. Batch mode writes `aurora-manifest.json` next to the outputs.

### Aurora Lens

`aurora lens` hands a clip to **Aurora Lens**, the per-title optimiser: it
measures the source and searches encoder settings for the best quality at a
chosen size or quality target, instead of using one fixed recipe for every
title. The release bundles `aurora-lens`; if it lives elsewhere, point
`AURORA_LENS` at it. When the default engine has no `libvmaf`, Lens measures
with the bundled `aurora-measure` companion and encodes with your chosen engine.

```sh
aurora lens analyze in.mp4
aurora lens compare in.mp4 --preset web
aurora lens --help
```

## Build the source engine

The default `aurora-core` is a rebranded FFmpeg 9.1.git build (`c8df5bb`) with
x86 SIMD and external codecs enabled. The identity patch in `patches/` changes
only program names and banner/usage text:

```sh
git clone https://github.com/FFmpeg/FFmpeg.git
cd FFmpeg && git checkout c8df5bb
git apply ../patches/0001-aurora-identity.patch
./configure --disable-doc --disable-debug --enable-gpl \
            --enable-libx264 --enable-libx265 --enable-libvpx \
            --enable-libopus --enable-libmp3lame --enable-libaom \
            --enable-libdav1d --enable-zlib \
            --enable-ffmpeg --enable-ffprobe \
            --extra-ldflags="-Wl,-rpath,'\$ORIGIN/lib'"
make -j"$(nproc)" ffmpeg ffprobe
cp ffmpeg aurora-core
cp ffprobe aurora-probe
```

Ship the required codec libraries beside the binaries in `lib/`; the engine
bundle's `BUILD.md` lists the exact set. `aurora-measure` is a VMAF-capable
build that Aurora Lens uses when the default engine has no `libvmaf`.

## Tests

```sh
bash tests/cli-contract.sh --cli ./aurora --engine ./aurora-core --probe ./aurora-probe
bash tests/e2e.sh --engine ./aurora-core --probe ./aurora-probe
python3 tests/verify_release.py --release dist/aurora-1.1.0-linux-x86_64.tar.gz
```

The test suite covers branding and attribution, encode/decode round-trips,
filters, GIF and thumbnail paths, JSON output, no-clobber behaviour, batch
collisions, unicode paths, error codes and release-asset consistency.

## License and attribution

Aurora is a distribution of FFmpeg, not a replacement or a fork of its codec
stack. FFmpeg is a trademark of the FFmpeg project; Aurora is not affiliated
with or endorsed by it.

- The bundled engines are built from FFmpeg with GPL components. FFmpeg is
  licensed under the **GPL v2 or later** when those components are enabled;
  this distribution is provided under **GPLv3** (see [`LICENSE`](LICENSE),
  [`COPYING.GPLv2`](COPYING.GPLv2)). Complete corresponding source is
  available from [ffmpeg.org](https://ffmpeg.org/download.html) and from the
  Aurora repository and release assets.
- The `aurora` front-end is distributed under **GPL-3.0-or-later**. Aurora
  Lens is an independent **MIT**-licensed component.
- See [`NOTICE`](NOTICE) for the full attribution, source offer and upstream
  credits.

**Media, illuminated.**

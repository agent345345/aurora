# Aurora Media Engine

**Media, without the friction.** A rebranded, quality-first FFmpeg distribution
with a human command line, readable progress, safe presets, and a real
drop-in escape hatch.

Aurora keeps the engine that powers the world's video pipelines and fixes the
parts people struggle with: flag archaeology, silent failures, unreadable
progress, and "which encoder was I supposed to use?".

```console
$ aurora convert holiday.mov holiday.mp4 --preset web
  transcoding holiday.mov → holiday.mp4
  preset      web
  done  holiday.mp4  48.2 MB  in 12.4s, -63% vs input

$ aurora probe holiday.mp4
  holiday.mp4
  container  QuickTime / MOV
  duration   1:42
  video      h264 High, 1920×1080, 30 fps, yuv420p
  audio      aac, 48000 Hz, stereo
```

## Why Aurora?

| Task | Raw FFmpeg | Aurora |
|---|---|---|
| Web-ready MP4 | 8 flags + a preset guess | `aurora convert in.mov out.mp4 --preset web` |
| Hit a file-size limit | two-pass bitrate maths | `aurora compress in.mov out.mp4 --size 25MB` |
| Readable file summary | `ffprobe -show_streams -of json` | `aurora probe in.mov` |
| Progress you can read | `-progress pipe:1` parsing | built in, with percentage and ETA |
| Fix a wrong container | cryptic muxer error | explainer + suggested preset |
| Process a folder | a shell loop | `aurora batch 'raw/*.mov' -p mobile -o web -j 4` |
| Find out why it broke | read 40 lines of logs | actionable error hints |
| See the real command | — | `aurora plan in.mov out.mp4 --preset web` |
| Use a flag we don't wrap | — | `aurora run -i in.mov -c:v libx264 out.mp4` |

Aurora is a distribution, not a walled garden. The complete FFmpeg CLI is still
one command away, and every high-level command can print the exact engine
invocation it would run.

## Install

Download the release tarball and verify it:

```sh
curl -LO https://github.com/agent345345/aurora/releases/download/v1.0.0/aurora-1.0.0-linux-x86_64.tar.gz
echo "41ae2a8c260ec881c77755bb769892d1b9b66239c8fbfd19dcda99ce9f14b660  aurora-1.0.0-linux-x86_64.tar.gz" | sha256sum -c -
tar xf aurora-1.0.0-linux-x86_64.tar.gz
cd aurora-1.0.0
sh install.sh                 # installs into ~/.local
# or: PREFIX=/usr/local sudo ./install.sh
aurora doctor
```

Working from a source checkout instead? `sh install.sh` downloads a
full-featured FFmpeg engine once if `lib/aurora/aurora-core` is absent; set
`AURORA_ENGINE=/path/to/ffmpeg` to use your own build.

The tarball is self-contained: the CLI, a full-featured media engine, and a
branded probe. No Python packages, no shared-library hunting, no network.

Requirements: Linux x86-64 and Python 3.9+ (standard library only).

## Commands

| Command | What it does |
|---|---|
| `probe` | readable stream/container summary, `--json` for machines |
| `convert` | transcode with a preset, or explicit codecs |
| `smart` | remux when the source is already efficient, otherwise encode |
| `compress` | two-pass encode to a target file size |
| `gif` | palette-optimised GIF from any video |
| `thumb` | evenly spaced or scene-detected thumbnails |
| `batch` | parallel glob processing with resume |
| `cut` | trim frame-accurately, or stream-copy for speed |
| `audio` | extract or convert the audio track |
| `frame` | extract one frame as an image |
| `speed` | change playback speed, audio pitch-corrected |
| `join` | concatenate clips in order |
| `plan` | print the exact engine command, with `--explain` |
| `doctor` | check engine, encoders, filters, and workspace |
| `presets` | list presets and whether this engine supports them |
| `run` | pass arguments straight to the engine |
| `version` | CLI, engine, and attribution |

## Examples

```sh
# Quality-first web master
aurora convert master.mov site.mp4 --preset web-hq

# Fit under a 25 MB upload limit
aurora compress talk.mkv talk-small.mp4 --size 25MB

# Silent 6-second loop
aurora gif demo.mp4 loop.gif --width 640 --fps 15

# Contact sheet from a long recording
aurora thumb lecture.mp4 -n 12 -o sheet

# Normalise a folder in parallel, skipping finished files
aurora batch 'raw/*.mov' -p social -o out -j 4 --resume

# Inspect before committing to a long encode
aurora plan master.mov final.mp4 --preset hevc --explain

# Anything Aurora does not wrap
aurora run -i in.mkv -map 0:v -c:v copy -map 0:a -c:a libopus out.webm
```

## Presets

`web`, `web-hq`, `hevc`, `webm`, `mobile`, `social`, `archive`, `audio`.

Presets are quality-first and explicit. Aurora checks the engine for the
required encoders and tells you when one is unavailable; it refuses impossible
codec/container combinations (for example H.264 into WebM) with a fix instead
of FFmpeg's "could not write header" error.

## Engine and attribution

Aurora is an independent front-end and distribution. The media engine is
**FFmpeg**, the work of the FFmpeg developers, licensed under the GPL. Aurora is
not affiliated with or endorsed by the FFmpeg project.

This release bundles:

- `aurora-core` — FFmpeg 7.0.2 static (GPLv3), rebranded program identity;
- `aurora-probe` — a probe built from the FFmpeg 9.1.git fork with the Aurora
  branding patch.

See `NOTICE` for full attribution and `SOURCE.md` for the corresponding-source
offer. The repository includes `patches/0001-aurora-rebrand.patch` and a build
script so the engine can be rebuilt from FFmpeg source.

## Build the engine yourself

```sh
git clone https://git.ffmpeg.org/ffmpeg.git
cd ffmpeg
git checkout <commit shown in SOURCE.md>
git apply /path/to/patches/0001-aurora-rebrand.patch
./configure --disable-doc --enable-gpl --enable-version3 \
            --enable-libx264 --enable-libx265 --enable-libvpx \
            --enable-libopus --enable-libmp3lame --enable-libaom
make -j"$(nproc)"
```

Copy `ffmpeg` to `lib/aurora/aurora-core` next to the CLI, or set
`AURORA_ENGINE=/path/to/ffmpeg`.

## Test

```sh
python3 -m unittest discover -s tests -v
```

The suite generates its own fixtures with the engine's `lavfi` sources, so it
needs no sample media and no network.

## License

The Aurora CLI is GPL-3.0-or-later. The bundled engine and probe are GPLv3,
inherited from FFmpeg. See `LICENSE`, `NOTICE`, and `SOURCE.md`.

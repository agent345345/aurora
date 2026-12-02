# Presets

Presets are opinionated, readable recipes. They choose the codec, quality
target, pixel format, and container flags that make a file work for a specific
destination — and nothing else. You can always inspect the exact command with
`--explain` and add flags with `--extra`.

List them at any time:

```bash
aurora presets
aurora presets --json
```

## At a glance

| Preset | Default output | Video | Audio | Notes |
| --- | --- | --- | --- | --- |
| `web` | `.mp4` | H.264, CRF 20, `medium`, capped at 1920 px wide | AAC 128 kbit/s | `yuv420p`, `+faststart` |
| `web-4k` | `.mp4` | H.264, CRF 22, `slow`, capped at 3840 px wide | AAC 128 kbit/s | Same compatibility flags |
| `mobile` | `.mp4` | H.264, CRF 24, capped at 1280 px wide | AAC 96 kbit/s | Small files, fast start |
| `social` | `.mp4` | H.264, CRF 21, 1080×1920 9:16 | AAC 128 kbit/s | Scale-and-crop, no letterboxing |
| `archive` | `.mkv` | FFV1 (lossless) | FLAC (lossless) | For preservation, not playback |
| `audio` | `.opus` | — | Opus 128 kbit/s | Falls back to AAC in `.m4a` on lean cores |
| `audio-flac` | `.flac` | — | FLAC | Lossless audio |
| `gif` | `.gif` | Palette-generated GIF, 640 px, 12 fps | — | Use `--fps` / `--width` to tune |
| `thumb` | `.jpg` | One frame, 1280 px wide, quality 2 | — | Frame at 1 s by default; use `--ss` |
| `remux` | `.mkv` | Stream copy | Stream copy | No re-encode |

## What each preset does

### `web` — the default

```text
-c:v libx264 -preset medium -crf 20
-c:a aac -b:a 128k
-vf scale='min(1920,iw)':-2
-movflags +faststart -pix_fmt yuv420p
```

`scale='min(1920,iw)':-2` only ever downscales: a 4K source becomes 1080p, a
720p source stays 720p. `yuv420p` is the pixel format that plays in Safari,
QuickTime, browsers, phones, and TVs. `+faststart` moves the index to the front
so playback can begin before the whole file is downloaded.

Use it for: review copies, websites, presentations, email, anything where
"just works" matters more than the last 5% of compression.

### `web-4k`

Same idea, capped at 3840 px wide, CRF 22, `slow` preset. Use it when the
destination is a 4K screen and encode time is cheaper than storage. It does not
upscale: a 1080p source stays 1080p.

### `mobile`

720p cap, CRF 24, 96 kbit/s audio. Good for messaging, offline viewing, and
low-bandwidth delivery. The quality drop is deliberate and visible only on
large screens.

### `social`

Scales to fill a 1080×1920 frame, then center-crops:

```text
-vf scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920
```

This produces a true vertical video with no black bars. Check the crop before
publishing: the sides of a 16:9 source will be removed.

### `archive`

FFV1 video and FLAC audio in Matroska. Lossless, deterministic, and widely
supported by archives and restoration tools. Files are large; that is the
point. Do not use this preset for playback on phones.

### `audio` and `audio-flac`

`audio` writes Opus at 128 kbit/s when the core provides `libopus` (or
FFmpeg's native `opus` encoder). If neither is available but AAC is, Aurora
switches to AAC in an `.m4a` container and says so:

```text
aurora: note: libopus unavailable; using aac
```

Write `.m4a` instead and Aurora will use AAC in an MP4 container:

```bash
aurora convert talk.mov talk.m4a --preset audio
```

An explicit `.opus` output on an AAC-only core fails with a hint to use
`.m4a`, instead of leaving a broken file.

`audio-flac` is lossless and needs no external libraries.

### `gif`

Two-pass palette generation, not the washed-out default:

```text
fps=12,scale=640:-1:flags=lanczos,
split[s0][s1];[s0]palettegen=max_colors=256[p];[s1][p]paletteuse=dither=bayer
```

Tune with `--fps` and `--width`:

```bash
aurora convert clip.mov loop.gif --preset gif --fps 18 --width 800
```

GIF is still a poor video format. For anything longer than a few seconds,
`web` MP4 or `webm` via `--extra` will be smaller and sharper.

### `thumb`

One JPEG at 1 second, 1280 px wide, quality 2:

```bash
aurora convert clip.mov cover.jpg --preset thumb --ss 12.5
```

### `remux`

```text
-c:v copy -c:a copy
```

Changes the container without touching the encoded streams. Fast and lossless,
but the codecs must already be compatible with Matroska. If the source has
weird streams, expect the core to complain; fall back to `web` or `archive`.

## Codec fallbacks

Aurora checks the core's encoder list before every run. If the preferred codec
is missing, it tries the next safe option and says so on stderr:

```text
aurora: note: libx264 is unavailable; using mpeg4
```

The fallback order for video is `libx264` → `h264_nvenc` → `mpeg4`. `mpeg4` is
compatible but visibly worse at the same quality; use it only when the core
genuinely lacks H.264. Audio falls back to AAC when `libopus` is missing (and
refuses to put AAC in a `.opus` file).

A release tarball ships a core with the common GPL encoders. A minimal
from-source build may not; `aurora doctor` tells you exactly what you have.

## Adding your own preset

Presets are data, not a plugin API. In the single-file CLI they live in the
`PRESETS` dictionary near the top; each entry declares a description, default
extension, candidate video/audio codecs, CRF, speed, filter, and extra flags.
Add an entry, add it to the docs table, and test it with a short sample before
shipping. Keep the existing presets stable: people script against them.

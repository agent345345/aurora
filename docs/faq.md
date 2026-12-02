# FAQ

## Is Aurora a fork of FFmpeg?

It is a **distribution and front-end** built on FFmpeg. The engine is upstream
FFmpeg with a small branding patch (program name and version line). The CLI is
an independent Python program that chooses safe arguments, runs the engine, and
reports progress. Aurora does not reimplement codecs, muxers, or filters.

## Is it faster than FFmpeg?

Not inherently. Encoding speed is FFmpeg's, plus a negligible process launch.
Aurora is faster **to use**: one command instead of a dozen flags, presets that
avoid common mistakes, and batch mode that does not need shell glue. For
single-pass encodes, expect the same fps you would get from the same engine
with the same flags. `--explain` shows those flags exactly.

## Why not just learn FFmpeg?

You should. Aurora is for the 90% of jobs where you already know what you want
and do not want to look up the safe pixel format, audio bitrate, and faststart
flag again. When you need the last 10%, use `--extra` or call `aurora-core`
directly. The goal is to make the good path obvious, not to hide the engine.

## Does it work on macOS or Windows?

The CLI is plain Python 3.10+ and is portable. The official release tarball
targets Linux x86-64, and the bundled engine is a Linux binary. On other
platforms, install Python and point `AURORA_CORE` / `AURORA_PROBE` at a native
FFmpeg build. Packaging for macOS and Windows is on the roadmap.

## Which codecs do I need in the engine?

For the standard presets: `libx264` (web, web-4k, mobile, social), the native
`aac` encoder, `libopus` (audio), and native `ffv1` + `flac` (archive). The
release engine includes them. A minimal build with `--disable-autodetect` has
only native encoders; Aurora will note the fallback and `aurora doctor` will
show the gap.

## Why did my output get smaller in resolution?

`web` caps width at 1920 and `mobile` at 1280; they only downscale, never
upscale. A 4K source becomes 1080p with `web`. Use `web-4k` for a 4K cap, or
`--scale` / `--width` for explicit control.

## Why is my vertical video cropped?

`social` fills a 1080×1920 frame and center-crops the overflow. That is what
social feeds expect, but it removes the sides of a landscape source. Use `web`
or `mobile` to keep the full frame.

## Why does it refuse to overwrite?

Overwriting media silently is how good takes disappear. Aurora requires
`--overwrite` (`-y`) when the destination exists. Batch mode applies the same
rule to every output.

## Is `aurora-core` a drop-in replacement for `ffmpeg`?

Yes for command-line use: it keeps FFmpeg's flags, formats, and behaviour. The
banner says `aurora-core` and includes Aurora and FFmpeg attribution. The
`aurora` CLI is not flag-compatible with `ffmpeg`; it is deliberately a
higher-level tool.

## What about GPL/LGPL?

FFmpeg is LGPL-2.1-or-later by default. Enabling GPL components such as
`libx264` makes the resulting binary GPL. Aurora's release binaries are
distributed under GPL-3.0-or-later, with licence texts and a corresponding
source offer in `NOTICE`. If you build a custom engine, your obligations depend
on the flags you enable. The Python CLI is under the same licence for
simplicity; Aurora Lens is a separate MIT-licensed component.

## Is Aurora affiliated with the FFmpeg project?

No. Aurora is an independent project. FFmpeg is a trademark of Fabrice Bellard,
originator of the FFmpeg project. Aurora does not claim endorsement and keeps
upstream attribution visible in the engine banner, `NOTICE`, and docs.

## How do I report a bug?

Run `aurora doctor`, reproduce with the smallest input you can share, and
include:

- Aurora version (`aurora --version`)
- engine banner (`aurora-core -version`)
- the command, including `--explain` output
- the first real error line, not the whole progress log

Open an issue at <https://github.com/agent345345/aurora/issues>.

# Aurora command reference

Run `aurora <command> --help` for every flag. Global behavior: overwrite is
refused unless `-y`, output directories are created as needed, and all errors
exit non-zero with an actionable message.

## probe

```sh
aurora probe movie.mkv
aurora probe movie.mkv --json
```

Readable summary by default; `--json` returns FFprobe-compatible JSON for
scripts.

## convert

```sh
aurora convert in.mov out.mp4 --preset web
aurora convert in.mov out.mp4 --crf 20 --scale 1080p
aurora convert in.mov out.webm --preset webm
```

Presets: `web`, `web-hq`, `hevc`, `webm`, `mobile`, `social`, `archive`,
`audio`. Without a preset, the codec is chosen from the output extension.
Impossible codec/container pairs are rejected with a suggested fix.

## smart

```sh
aurora smart in.mp4 --output-dir out
aurora smart in.mov --target-size 25MB --output-dir out
```

Remuxes when the source is already efficient; otherwise picks a preset from
resolution. With `--target-size`, delegates to `compress`.

## compress

```sh
aurora compress in.mov out.mp4 --size 25MB
```

Two-pass video bitrate calculated from duration, audio bitrate, and container
overhead. Reports the achieved size against the target.

## gif, thumb

```sh
aurora gif in.mp4 loop.gif --width 640 --fps 15
aurora thumb in.mp4 -n 12 -o sheet
aurora thumb in.mp4 --scene -n 8 -o cuts
```

GIF uses a generated palette for clean colour and small files. Thumbnails are
JPEGs, either evenly spaced or at scene changes.

## cut, join, speed

```sh
aurora cut in.mp4 clip.mp4 --start 00:01:20 --duration 30
aurora cut in.mp4 clip.mp4 --start 10 --end 20 --copy
aurora join a.mp4 b.mp4 -o full.mp4
aurora speed in.mp4 fast.mp4 --factor 2
aurora speed in.mp4 slow.mp4 --factor 0.5
```

`cut --copy` is fast and keyframe-accurate; without it, the cut is
frame-accurate. `join` re-encodes unless `--copy`; `speed` keeps audio in sync
and pitch-corrected.

## audio, frame

```sh
aurora audio in.mp4 track.mp3
aurora audio in.mp4 voice.flac --channels 1 --sample-rate 48000
aurora frame in.mp4 poster.jpg -t 12.5 --width 1920
```

## batch

```sh
aurora batch 'raw/*.mov' -p mobile -o web -j 4 --resume
aurora batch clip1.mp4 clip2.mp4 -p webm -o out -y
```

Globs and explicit paths, parallel workers, continue-on-error, and `--resume`
to skip existing outputs. Prints a summary with per-file results.

## plan, doctor, presets, version

```sh
aurora plan in.mov out.mp4 --preset hevc --explain
aurora doctor
aurora presets
aurora version
```

`plan` prints the exact engine command; `--explain` annotates the flags.
`doctor` checks engine discovery, encoders, filters, and workspace. `presets`
marks unavailable encoders. `version` prints CLI, engine, and attribution.

## run

```sh
aurora run -i in.mkv -map 0:v -c:v copy -map 0:a -c:a libopus out.webm
```

Everything after `run` goes to the engine untouched, including leading flags.
Use `aurora run -- ...` if your arguments include `--`.

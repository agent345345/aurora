# CLI reference

```text
aurora [-h] [--version] {convert,probe,presets,doctor,batch,version,lens} ...
```

`aurora` exits `0` on success, `1` on a fatal error, `2` on a usage error,
and `130` when interrupted. Errors go to stderr; results, JSON, and probe output go to stdout.
Progress goes to stderr so it never contaminates machine-readable output.

## Global options

| Option | Meaning |
| --- | --- |
| `--core PATH` | Path to `aurora-core` or any FFmpeg binary |
| `--probe PATH` | Path to `aurora-probe` or any ffprobe binary |
| `--json` | Newline-delimited JSON events on stdout |
| `-q`, `--quiet` | Suppress non-error output |
| `-h`, `--help` | Help for the program or a subcommand |
| `--version` | Print `aurora 1.0.0 (Aurora Media Engine)` |

Global options may be given before or after the subcommand.

## `aurora convert`

```text
aurora convert [-h] [--preset PRESET] [--overwrite] [--explain] [--dry-run]
               [--ss SS] [--t T] [--scale SCALE] [--width WIDTH] [--fps FPS]
               [--metadata KEY=VALUE] [--extra ...] [--core CORE]
               [--probe PROBE] [--json] [--quiet] input [output]
```

| Option | Meaning |
| --- | --- |
| `input` | Source file (required) |
| `output` | Destination; inferred from input + preset when omitted |
| `-p`, `--preset` | Preset name; default `web` |
| `-y`, `--overwrite` | Replace an existing output |
| `--explain` | Print the exact engine command and exit |
| `--dry-run` | Validate paths and print the plan; do not encode |
| `--ss SECONDS` | Seek before decoding |
| `--t SECONDS` | Stop after this much output |
| `--scale W:H` | Custom scale filter, e.g. `1280:-2` |
| `--width PX` | Target width, height derived |
| `--fps RATE` | Target frame rate |
| `--target-size SIZE`, `--size SIZE` | Two-pass encode to a target size, e.g. `300KB` or `8MB` |
| `--metadata K=V` | Attach metadata; repeatable |
| `--extra ARGS...` | Pass all remaining args to the engine; must be last |

Output naming: `input.mov -p web` becomes `input.mp4`; `-p audio` becomes
`input.opus`; `-p archive` becomes `input.mkv`; and so on. The preset's default
extension is used only when `output` is omitted.

### Examples

```bash
# Safe web copy
aurora convert camera.mov web.mp4 --preset web

# Trim to 8 seconds starting at 12.5
aurora convert talk.mov clip.mp4 -p web --ss 12.5 --t 8

# Hit a 300 KB upload limit (two-pass)
aurora convert in.mov out.mp4 -p web --target-size 300KB

# 1280 px wide, 24 fps, custom title metadata
aurora convert in.mov out.mp4 -p web --width 1280 --fps 24 \
  --metadata title="Launch reel"

# Inspect the engine command
aurora convert in.mov out.mkv -p archive --explain

# Escape hatch: tune the encoder yourself
aurora convert in.mov out.mp4 -p web --extra -crf 18 -preset slow
```

## `aurora probe`

```text
aurora probe [-h] [--core CORE] [--probe PROBE] [--json] [--quiet] input
```

Human output has one line per stream. JSON output is a stable summary:

```json
{
  "file": "input.mp4",
  "format": "mov,mp4,m4a,3gp,3g2,mj2",
  "duration_s": 92.48,
  "size_bytes": 193278112,
  "bitrate": 16692000,
  "streams": [
    {
      "type": "video",
      "codec": "h264",
      "width": 3840,
      "height": 2160,
      "fps": "30000/1001",
      "fps_num": 29.97002997002997,
      "pix_fmt": "yuv420p"
    },
    {
      "type": "audio",
      "codec": "aac",
      "sample_rate": 48000,
      "channels": 2,
      "channel_layout": "stereo"
    }
  ]
}
```

Subtitle and data streams appear with their `type` and `codec` and no media
dimensions. Unknown fields may be added in future versions.

## `aurora presets`

```text
aurora presets [--json]
```

Human output is a table. JSON output is an object keyed by preset name:

```json
{
  "web": {
    "description": "H.264/AAC 1080p MP4 for the web (quality-first)",
    "extension": ".mp4",
    "video": ["libx264", "h264_nvenc", "mpeg4"],
    "audio": ["aac"]
  }
}
```

## `aurora doctor`

```text
aurora doctor [--core CORE] [--probe PROBE] [--json]
```

Checks, in order:

1. core executable exists and runs
2. probe executable exists and runs
3. encoders used by the presets (`libx264`, `aac`, `libopus`, `ffv1`,
   `flac`, …); a missing optional encoder is a warning and triggers the
   documented fallback, while a missing `aac`/`scale` is fatal
4. required filters (`scale`, `palettegen`, `paletteuse`)
5. hardware acceleration advertised by the core

A missing optional encoder is a warning; an unusable core is fatal. Sample
text output:

```text
Aurora Media Engine doctor
  aurora    1.0.0
  [ok] aurora-core found        /usr/local/bin/aurora-core
  [ok] aurora-probe found       /usr/local/bin/aurora-probe
  [ok] encoder libx264          available
  [ok] encoder aac              available
  [ok] encoder libopus          available
  [ok] encoder ffv1             available
  [ok] encoder flac             available
  [ok] filter scale             available
  [ok] filter palettegen        available
  [ok] filter paletteuse        available
  [ok] hardware acceleration    vdpau
```

## `aurora batch`

```text
aurora batch [-h] --out-dir OUT_DIR [--preset PRESET] [--jobs JOBS]
             [--overwrite] [--core CORE] [--probe PROBE] [--json] [--quiet]
             inputs [inputs ...]
```

| Option | Meaning |
| --- | --- |
| `inputs` | One or more files or glob patterns |
| `-o`, `--out-dir` | Output directory; required, created if missing |
| `-p`, `--preset` | Preset for every input; default `web` |
| `-j`, `--jobs` | Parallel workers; default `min(4, CPUs)` |
| `-y`, `--overwrite` | Replace existing outputs |

Individual failures do not stop the batch. At the end, Aurora writes
`aurora-manifest.json` in the output directory and exits `1` if anything
failed. Collisions between inputs that map to the same output name are detected
instead of silently overwriting each other.

```bash
aurora batch 'footage/*.mov' -o web -p web -j 4
aurora batch a.mov b.mov c.mkv -o archive -p archive -j 1
```

## `aurora version`

```text
aurora version [--core CORE]
```

Prints the CLI version and the resolved engine path. `aurora --version` prints
only the one-line version. `aurora-core -version` prints the engine banner,
including the upstream FFmpeg version and the Aurora version line.

## `aurora lens`

```text
aurora lens ...
```

Runs Aurora Lens, the per-title encode optimiser. Every argument after `lens`
is passed through unchanged; `aurora lens --help` lists its subcommands
(`probe`, `doctor`, `analyze`, `compare`). Lens is a separate executable found
next to `aurora` (in `lens/`) or via `AURORA_LENS`. If the selected engine has
no `libvmaf`, Lens falls back to the bundled `aurora-measure` companion for
VMAF measurement and still encodes with the selected engine.

## Environment

| Variable | Meaning |
| --- | --- |
| `AURORA_CORE` | Default engine path |
| `AURORA_PROBE` | Default probe path |
| `AURORA_LENS` | Path to the `aurora-lens` executable |
| `PATH` | Used after bundled/relative locations |

## JSON event stream

Conversion with `--json`:

```text
{"event": "progress", "media_s": 1.2, "percent": 24.0, "speed": 2.37, "eta_s": 1.6}
{"event": "progress", "media_s": 2.7, "percent": 54.0, "speed": 2.67, "eta_s": 0.9}
{"event": "done", "output": "out.mp4", "bytes": 717287, "elapsed_s": 1.36}
```

`probe --json` emits one object; `presets --json` emits one array; `doctor
--json` emits one object with a `checks` array. `batch --json` emits per-file
events and a final summary. Consumers should ignore unknown output keys.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Success |
| 1 | Fatal error or at least one failed batch job |
| 2 | Usage error (unknown option, bad argument) |
| 130 | Interrupted (Ctrl-C) |

## See also

- [Quick start](quickstart.md)
- [Presets](presets.md)
- [Architecture](architecture.md)
- `man aurora`

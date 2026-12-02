# Integrating Aurora Lens into the Aurora CLI

Aurora Lens is a standalone executable and a plain Python module. It has no
third-party dependencies and no import-time side effects.

## Option A — exec passthrough (recommended)

If the Aurora CLI has subcommands, reserve `lens` and dispatch:

```python
import os
import sys


def handle_lens(argv):
    tool = os.environ.get("AURORA_LENS", "aurora-lens")
    os.execvp(tool, [tool, *argv])
```

Then:

```sh
aurora lens analyze input.mp4 --target 93
```

`AURORA_CORE` (or `AURORA_FFMPEG`) is inherited, so the lens uses the same
engine as the rest of the CLI. If that engine has x264 but no libvmaf, Lens
automatically uses a VMAF-capable companion for measurement only; set
`AURORA_MEASURE_ENGINE` or `--measure-engine` to choose it explicitly. Exit
codes are passthrough (0 success, 2 usage/environment error, 130 interrupted).

## Option B — subprocess + JSON

For progress UIs, call Aurora Lens with `--format json` and parse stdout:

```python
import json
import subprocess

raw = subprocess.check_output(
    ["aurora-lens", "analyze", src, "--target", "93", "--format", "json"],
    text=True,
)
report = json.loads(raw)
print(report["recommendation"]["command"])
```

`--json PATH` writes the same document to a file and keeps the human report on
stdout, which is useful for batch jobs that want an artifact per title.

## Option C — import the module

```python
from aurora_lens import (
    find_engine, find_probe, probe, pick_samples,
    build_analysis, refine_recommendation, recommendation_command,
)
```

The reusable API is deliberately small:

| function | purpose |
| --- | --- |
| `find_engine(path=None)` | locate a raw FFmpeg-compatible engine |
| `find_probe(engine, path=None)` | locate ffprobe-compatible binary |
| `probe(probe_bin, path)` | `MediaInfo` dataclass |
| `pick_samples(duration, count, seconds)` | deterministic segment selection |
| `build_analysis(...)` | run the trial grid, return `Point` list |
| `refine_recommendation(points, target)` | quality-targeted recommendation |
| `build_ladder(points, heights, targets)` | ABR rungs |
| `recommendation_command(...)` | ready-to-run CLI string |

## Contract

- **Engine**: anything that accepts FFmpeg's CLI (`-ss`, `-t`, `-i`,
  `-lavfi`, `-c:v libx264`, `libvmaf`) and is paired with a probe that accepts
  `-print_format json -show_format -show_streams`. The encode engine and the
  measurement engine may differ (this is how a libx264-only `aurora-core-edge`
  pairs with a libvmaf-capable `aurora-core`).
- **stdout**: only the report (text or JSON). Progress goes to stderr, so
  `aurora lens analyze ... --format json | jq` is clean.
- **Exit codes**: `0` success, `2` invalid input / missing engine / failed
  measurement, `130` Ctrl-C.
- **Locations**: if `--engine` is absent, `AURORA_LENS_ENGINE`, `AURORA_FFMPEG`
  or `AURORA_CORE`, then `aurora-core`/`ffmpeg` next to the tool (including the
  release root), then `PATH`, then `vendor/ffmpeg` are tried. An explicit
  `--engine` that does not exist is an error, never a silent fallback.

## Suggested CLI surface

```text
aurora lens probe INPUT
aurora lens doctor
aurora lens analyze INPUT [--target 93] [--ladder 95,93,90,87]
aurora lens compare REFERENCE DISTORTED
```

Keep `aurora lens` as an alias; do not rename the JSON fields, as dashboards
and CI may parse them.

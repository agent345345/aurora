# Architecture

Aurora is deliberately small. There are three moving parts:

```text
┌──────────────────────────────┐
│ aurora                       │  Python 3.10+, no third-party packages
│ presets · progress · batch   │
│ probe summary · JSON events  │
└──────────────┬───────────────┘
               │ subprocess, argv (no shell)
       ┌───────┴────────┐
       ▼                ▼
┌──────────────┐  ┌──────────────┐
│ aurora-core  │  │ aurora-probe │
│ FFmpeg       │  │ ffprobe      │
└──────────────┘  └──────────────┘
```

The Python layer never decodes or encodes media. It resolves paths, validates
inputs, chooses safe arguments, launches the engine, parses
`-progress pipe:1`, and turns failures into sentences. The engine remains a
normal FFmpeg binary with the full FFmpeg command-line interface.

## Why split the CLI from the engine?

- **Trust:** the expensive, battle-tested part stays FFmpeg. Aurora does not
  reimplement codecs or muxers.
- **Compatibility:** `aurora-core` accepts FFmpeg flags, so existing scripts can
  call it directly.
- **Portability:** the CLI is one Python file; a new engine build can be swapped
  in without reinstalling the front-end.
- **Testability:** the wrapper can be tested against any FFmpeg build, including
  the system one, while release packaging pins a known-good core.

The trade-off is process overhead (negligible next to encoding) and one more
binary to ship.

## Binary resolution

`aurora` and `aurora-probe` are resolved in this order:

1. `--core` / `--probe` on the command line
2. `AURORA_CORE` / `AURORA_PROBE` environment variables
3. next to the `aurora` executable (`aurora-core`, `ffmpeg`;
   `aurora-probe`, `ffprobe`)
4. `../libexec/aurora/` relative to the CLI, then
   `/usr/local/libexec/aurora/`, `/usr/libexec/aurora/`
5. `aurora-core` / `ffmpeg` / `aurora-probe` / `ffprobe` on `PATH`

The first executable file wins. If nothing is found, the CLI exits with a
message that names the missing binary and the two ways to fix it. There is no
implicit download and no network access at runtime.

## Convert pipeline

1. Parse flags and resolve the preset.
2. Resolve the core and probe; read the core's encoder list once.
3. Probe the input for duration (used by the progress bar) and stream sanity.
4. Refuse to overwrite an existing output unless `--overwrite` is set.
5. Build the argv list — never a shell string.
6. Run the core with `-progress pipe:1 -nostats`, streaming key=value blocks.
7. Render a single progress line on a TTY, percentage lines when piped, or JSON
   events with `--json`.
8. On failure, match the engine's stderr against known patterns and print a
   hint; otherwise show the first real error line.

`--explain` stops after step 5 and prints the exact command. `--dry-run` also
validates the input and output path. Neither writes media.

## Progress protocol

FFmpeg's `-progress` output is a sequence of `key=value` lines ending in
`progress=continue` or `progress=end`. Aurora uses:

- `out_time_us` (or `out_time_ms`) for media time
- `speed` for the encode rate
- input duration from `aurora-probe` for percentage and ETA

The progress bar is written to **stderr**, so stdout stays clean for results
and JSON. On a TTY it redraws at most five times per second; when piped it
prints at 10% steps to avoid log spam. Batch mode uses the same machinery per
worker and never interleaves partial lines.

## JSON events

`--json` is newline-delimited JSON on stdout. Conversion emits:

```json
{"event":"progress","media_s":12.4,"percent":41.2,"speed":1.8,"eta_s":8.1}
{"event":"done","output":"out.mp4","bytes":717287,"elapsed_s":1.36}
```

`probe --json` emits one summary object; `doctor --json` emits
`{"ok": bool, "core": ..., "probe": ..., "checks": [...]}`; `batch --json`
streams per-file events and writes `aurora-manifest.json`. Treat unknown keys
as forward-compatible additions.

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Success (including a clean `doctor` with warnings) |
| `1` | Fatal error: missing core, bad input, failed conversion |
| `130` | Interrupted with Ctrl-C |

`batch` exits `1` if any input failed, `0` only when every input succeeded. The
manifest is the source of truth for what happened.

## Error translation

The wrapper keeps a small table of high-frequency FFmpeg failures and maps them
to actionable hints: missing file, unknown encoder, corrupt input, odd
dimensions, permission denied, disk full, unsupported codec/container pair.
Unmatched errors are shown verbatim — no error is swallowed.

## Security model

- argv arrays, not shell strings; no command injection from filenames
- no network access
- no implicit overwrite
- no root requirement; installs under `~/.local` by default
- the engine runs with the invoking user's privileges, like FFmpeg itself
- release tarballs publish SHA-256 checksums

## Building the engine

The engine is upstream FFmpeg plus a small branding patch. The patch changes
`program_name` in `fftools/ffmpeg.c` and `fftools/ffprobe.c` and adds the Aurora
version line in `fftools/opt_common.c`. It does not touch codecs, filters,
muxers, or the libraries.

Official Linux builds enable the common GPL encoders:

```bash
sudo apt install build-essential nasm pkg-config \
  libx264-dev libx265-dev libvpx-dev libopus-dev libmp3lame-dev \
  libaom-dev libdav1d-dev

git clone https://github.com/FFmpeg/FFmpeg.git ffmpeg-src
cd ffmpeg-src
git checkout c8df5bb
git apply /path/to/aurora/patches/0001-aurora-identity.patch

./configure \
  --prefix=/usr/local \
  --enable-gpl \
  --enable-libx264 --enable-libx265 --enable-libvpx \
  --enable-libopus --enable-libmp3lame \
  --enable-libaom --enable-libdav1d --enable-zlib \
  --enable-ffmpeg --enable-ffprobe \
  --disable-doc

make -j"$(nproc)"
make install
```

The shipped engine links codec libraries dynamically; keep its `lib/`
directory beside the binaries or install it under `$PREFIX/bin/lib`.

A minimal build for constrained environments is also possible:

```bash
./configure --disable-doc --disable-debug --enable-gpl \
  --disable-autodetect --enable-ffmpeg --enable-ffprobe
make -j"$(nproc)" ffmpeg ffprobe
```

That build has only native encoders (`ffv1`, `flac`, `aac`, `mpeg4`) and no
`libx264`/`libopus`; the CLI will report the fallback and `aurora doctor` will
show what is missing. Do not ship a minimal build as the default release engine
if you promise `web` H.264 output.

`--disable-x86asm` is a last resort for toolchains without `nasm`; it costs
significant encode speed.

## Packaging layout

The release tarball is deliberately boring:

```text
aurora-<version>-linux-x86_64/
├── aurora                 # Python CLI
├── aurora-core            # rebranded FFmpeg engine
├── aurora-probe           # rebranded ffprobe
├── aurora-measure         # VMAF companion for Aurora Lens (optional)
├── lib/                   # shared codec libraries for the engine
├── lens/                  # Aurora Lens
├── install.sh
├── README.md
├── SOURCE.md
├── BRAND.md
├── NOTICE
├── LICENSE
├── man/aurora.1
├── completions/
└── docs/
```

`install.sh` copies the binaries to `/usr/local/bin` by default (or a prefix
given with `--prefix` or `PREFIX=`), puts the engine libraries under
`$PREFIX/bin/lib`, and installs the man page and completions when the target
directories exist. The engine is also published as a GitHub Release asset
because a 60–80 MB binary does not belong in git history.

## Licence compliance

FFmpeg is LGPL-2.1-or-later by default; enabling GPL components (for example
`libx264`) makes the resulting binary GPL. Aurora ships those binaries under
GPL-3.0-or-later, includes the licence texts, and offers corresponding source:
the exact FFmpeg commit, the branding patch, and the build configuration are in
the repository and the release notes. The CLI is distributed under the same
terms for simplicity; Aurora Lens is a separate MIT-licensed component.
`NOTICE` names FFmpeg and states that Aurora is not affiliated with or endorsed
by the FFmpeg project.

## Testing strategy

- **Unit-ish CLI tests:** preset selection, output naming, overwrite refusal,
  argv construction, error hints.
- **Golden smoke tests:** generate media with lavfi, then round-trip through
  every preset; assert the output exists, is non-empty, and probes back.
- **Brand audit:** `aurora-core -version` contains both "Aurora" and "FFmpeg";
  `NOTICE` exists; no source file claims official FFmpeg endorsement.
- **Fallback tests:** run with a core that lacks `libx264`/`libopus` and assert
  clear notes/errors instead of broken files.
- **Packaging test:** unpack the tarball in a clean directory, run `doctor`,
  convert a synthetic clip, compare SHA-256 of the release assets.

Tests must not require a GPU or network. Hardware acceleration is detected and
reported by `doctor`, but presets use software encoders unless the core lacks
them.

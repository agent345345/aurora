# Quick start

## 1. Install

Unpack the release tarball and run the installer:

```bash
tar -xzf aurora-1.1.0-linux-x86_64.tar.gz
cd aurora-1.1.0
sudo ./install.sh                       # /usr/local
# or, without root:
./install.sh --prefix "$HOME/.local"
```

The installer defaults to `/usr/local`; `--prefix` keeps everything under your
home directory. Make sure the chosen `bin` directory is on your `PATH`, then
check the installation:

```bash
aurora doctor
```

You should see the resolved core and probe paths, the encoders the presets
need, and any hardware acceleration the build knows about.

If you prefer to keep everything local:

```bash
./aurora --core ./aurora-core --probe ./aurora-probe doctor
```

## 2. Inspect a file

```bash
aurora probe input.mov
```

```text
file      input.mov
format    mov,mp4,m4a,3gp,3g2,mj2
duration  1:32 (92.480s)
size      184.2 MiB
bitrate   16692 kbit/s
video #0   h264  3840x2160  29.970 fps  yuv420p
audio #0   aac  48000 Hz  2 ch  stereo
```

For scripts:

```bash
aurora probe input.mov --json
```

## 3. Convert

```bash
aurora convert input.mov output.mp4 --preset web
```

That produces an H.264/AAC MP4 capped at 1080p, with `yuv420p` and faststart —
the file that plays in browsers, QuickTime, phones, and TVs. If the output
already exists, Aurora refuses to replace it; add `--overwrite` when you mean
it.

Other common jobs:

```bash
aurora convert input.mov phone.mp4   --preset mobile
aurora convert input.mov vertical.mp4 --preset social
aurora convert input.mov audio.opus  --preset audio
aurora convert input.mov master.mkv  --preset archive
aurora convert input.mov cover.jpg   --preset thumb --ss 12
```

## 4. Learn what a preset does

```bash
aurora convert input.mov output.mp4 --preset web --explain
```

```text
/usr/local/bin/aurora-core -hide_banner -nostdin -y -i input.mov \
  -c:v libx264 -preset medium -crf 20 -c:a aac -b:a 128k \
  -vf scale='min(1920,iw)':-2 -movflags +faststart -pix_fmt yuv420p \
  -progress pipe:1 -nostats -loglevel warning output.mp4
```

Use `--dry-run` to validate the input and output path without encoding, and
`--extra` to append any FFmpeg flags after the preset:

```bash
aurora convert input.mov output.mp4 --preset web \
  --extra -vf "eq=contrast=1.08:saturation=1.05"
```

Put `--extra` last: everything after it goes to the engine untouched.

## 5. Batch a folder

```bash
aurora batch 'footage/*.mov' --out-dir web --preset web --jobs 4
```

Aurora expands the glob, converts up to four files at a time, continues after
individual failures, and writes `web/aurora-manifest.json`:

```json
{
  "preset": "web",
  "total": 12,
  "ok": 11,
  "failed": 1,
  "files": [
    {"input": "footage/a.mov", "output": "web/a.mp4", "ok": true, "bytes": 8123456},
    {"input": "footage/b.mov", "output": "web/b.mp4", "ok": false, "error": "invalid data"}
  ]
}
```

Quoting the glob lets Aurora expand it consistently and avoids surprising the
shell when there are no matches. You can also pass explicit paths.

## 6. Script it

```bash
# Stream JSON events
aurora convert in.mov out.mp4 --preset web --json

# Pick fields with jq
aurora probe in.mov --json | jq -r '.streams[] | select(.type=="video") | "\(.width)x\(.height) \(.codec)"'

# Fail the script if any batch job failed (exit code 1)
aurora batch 'in/*.mov' -o out -p web -j 4 || echo "some files failed"
```

## Troubleshooting

**`aurora: error: Aurora core not found`** — install the full tarball, or point
at an engine explicitly:

```bash
export AURORA_CORE=/path/to/ffmpeg
export AURORA_PROBE=/path/to/ffprobe
```

**`libx264 is unavailable; using mpeg4`** — the engine was built without
x264. Use a release core with the common GPL encoders, or accept the visibly
lower quality of `mpeg4` for a one-off.

**`this core has no libopus encoder`** — write `.m4a` instead of `.opus`, or
use `--preset audio-flac`.

**Output is vertical but the sides are gone** — `social` fills and crops to
9:16 by design. Use `web` or `mobile` to preserve the full frame.

**It refuses to overwrite** — that is intentional. Add `--overwrite`.

Still stuck? Run `aurora doctor`, then include its output and the first error
line in an issue.

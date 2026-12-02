# Aurora patches

## `0001-aurora-identity.patch`

The source-level rebrand applied to the FFmpeg git tree (`c8df5bb`, 2026-12-02)
used for the `aurora-core-edge` binaries. It changes the program names
(`ffmpeg` → `aurora-core`, `ffprobe` → `aurora-probe`, `ffplay` → `aurora-play`)
and the version banner. Media behaviour is untouched; FFmpeg copyright and
configuration output are preserved.

## `0002-autofill-filter.patch`

An optional, reviewed feature patch that adds the `autofill` video filter: fit
an input into a target frame and fill the remaining area with a blurred,
darkened cover. It is **not** applied to the 1.0.0 binaries; it is the first
candidate for 1.1 and can be applied on top of a source checkout to test it.

```sh
git -C ffmpeg apply /path/to/aurora/patches/0002-autofill-filter.patch
```

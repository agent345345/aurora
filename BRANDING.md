# Aurora Media Engine — brand guide

**Tagline:** media, illuminated.

Aurora is a rebranded, improved distribution of FFmpeg. The brand wraps the
engine; it never hides it. Attribution is a product requirement, not a footer.

## Names

| Thing | Name | Notes |
| --- | --- | --- |
| Product | Aurora Media Engine | Full name, first mention |
| Short product | Aurora | UI, prose after first mention |
| Engine binary | `aurora-core` | FFmpeg-compatible CLI |
| Probe binary | `aurora-probe` | ffprobe-compatible CLI |
| Play binary | `aurora-play` | build only if SDL is enabled |
| User CLI | `aurora` | presets, batch, explain, safe defaults |
| File extension | none | Aurora reads/writes standard media containers |

Never call the engine "Aurora FFmpeg" or imply FFmpeg endorsed the project.
Correct: "Aurora Media Engine, powered by FFmpeg."

## Voice

- Direct, calm, specific. No hype adjectives.
- Explain the *intent* ("make a web-ready MP4") before the flags.
- Errors say what happened, why, and the next command to try.
- Never blame the user. Never dump a raw stack trace by default.

## Version string

The engine prints one identity line that keeps upstream visible:

```
aurora-core version 1.0.0 (Aurora Media Engine; FFmpeg core git-2026-12-02-c8df5bb)
 Copyright (c) 2000-2026 the FFmpeg developers and Aurora contributors
```

Rules:
1. The word `version` stays, so existing parsers keep working.
2. `Aurora Media Engine` and the product version come first.
3. `FFmpeg core <id>` and the FFmpeg copyright always remain visible.
4. `-hide_banner` still hides the banner.

## Colors

| Token | Hex | Use |
| --- | --- | --- |
| Aurora green | `#3DDC97` | primary accent, success |
| Polar night | `#0B132B` | dark background |
| Ice | `#E8F1F2` | light text on dark |
| Solar flare | `#FFB703` | warnings, highlights |
| Signal red | `#EF476F` | errors only |

Use one accent per surface. Never place green text on white at body size.

## Attribution rules

- `NOTICE` ships with every binary and source archive.
- `aurora-core -version` and `aurora-probe -version` always name FFmpeg.
- The repo README says "powered by FFmpeg" above the fold.
- Do not remove FFmpeg copyright headers from source files.
- Do not rename FFmpeg libraries or claim their code as original.
- GPL binaries are distributed with corresponding source.

## CLI naming

- Subcommands are verbs: `probe`, `convert`, `shrink`, `clip`, `gif`, `batch`.
- Presets are nouns: `web`, `social`, `archive`, `audio`, `thumbnail`.
- Flags are long and readable: `--target-size`, `--dry-run`, `--json`.
- Exactly one short flag may be memorable: `-o` for output.
- `aurora ffmpeg ...` forwards raw arguments to the engine unchanged.

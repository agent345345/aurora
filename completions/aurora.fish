# fish completion for aurora(1)
# Install: cp aurora.fish ~/.config/fish/completions/aurora.fish

set -l aurora_presets archive audio audio-flac gif mobile remux social thumb web web-4k
set -l aurora_commands convert probe presets doctor batch version lens help

complete -c aurora -f

# Subcommands
complete -c aurora -n "not __fish_seen_subcommand_from $aurora_commands" \
    -a "convert" -d "Transcode a file with a preset"
complete -c aurora -n "not __fish_seen_subcommand_from $aurora_commands" \
    -a "probe" -d "Inspect a media file"
complete -c aurora -n "not __fish_seen_subcommand_from $aurora_commands" \
    -a "presets" -d "List quality presets"
complete -c aurora -n "not __fish_seen_subcommand_from $aurora_commands" \
    -a "doctor" -d "Check the core, encoders and filters"
complete -c aurora -n "not __fish_seen_subcommand_from $aurora_commands" \
    -a "batch" -d "Transcode many files"
complete -c aurora -n "not __fish_seen_subcommand_from $aurora_commands" \
    -a "version" -d "Show version and core path"
complete -c aurora -n "not __fish_seen_subcommand_from $aurora_commands" \
    -a "lens" -d "Per-title encode optimisation (Aurora Lens)"

# Global options
complete -c aurora -l core -r -d "Path to aurora-core/ffmpeg"
complete -c aurora -l probe -r -d "Path to aurora-probe/ffprobe"
complete -c aurora -l json -d "Machine-readable output"
complete -c aurora -s q -l quiet -d "Suppress non-error output"
complete -c aurora -s h -l help -d "Show help"
complete -c aurora -l version -d "Show version"

# convert
complete -c aurora -n "__fish_seen_subcommand_from convert" \
    -s p -l preset -x -a "$aurora_presets" -d "Preset"
complete -c aurora -n "__fish_seen_subcommand_from convert" \
    -s y -l overwrite -d "Replace existing output"
complete -c aurora -n "__fish_seen_subcommand_from convert" \
    -l explain -d "Print the exact core command"
complete -c aurora -n "__fish_seen_subcommand_from convert" \
    -l dry-run -d "Validate without encoding"
complete -c aurora -n "__fish_seen_subcommand_from convert" \
    -l ss -x -d "Seek to seconds"
complete -c aurora -n "__fish_seen_subcommand_from convert" \
    -l t -x -d "Stop after seconds"
complete -c aurora -n "__fish_seen_subcommand_from convert" \
    -l scale -x -d "Scale filter"
complete -c aurora -n "__fish_seen_subcommand_from convert" \
    -l width -x -d "Target width"
complete -c aurora -n "__fish_seen_subcommand_from convert" \
    -l fps -x -d "Target frame rate"
complete -c aurora -n "__fish_seen_subcommand_from convert" \
    -l target-size -x -d "Two-pass target size"
complete -c aurora -n "__fish_seen_subcommand_from convert" \
    -l size -x -d "Two-pass target size"
complete -c aurora -n "__fish_seen_subcommand_from convert" \
    -l metadata -x -d "Metadata key=value"
complete -c aurora -n "__fish_seen_subcommand_from convert" \
    -l extra -d "Pass remaining args to the core"

# probe
complete -c aurora -n "__fish_seen_subcommand_from probe" -F

# batch
complete -c aurora -n "__fish_seen_subcommand_from batch" \
    -s o -l out-dir -r -a "(__fish_complete_directories)" -d "Output directory"
complete -c aurora -n "__fish_seen_subcommand_from batch" \
    -s p -l preset -x -a "$aurora_presets" -d "Preset"
complete -c aurora -n "__fish_seen_subcommand_from batch" \
    -s j -l jobs -x -d "Parallel jobs"
complete -c aurora -n "__fish_seen_subcommand_from batch" \
    -s y -l overwrite -d "Replace existing outputs"
complete -c aurora -n "__fish_seen_subcommand_from batch" -F

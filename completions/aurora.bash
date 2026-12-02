# bash completion for aurora(1)
# Install: put this file in /usr/share/bash-completion/completions/aurora
# or source it from ~/.bashrc.

_aurora_presets="archive audio audio-flac gif mobile remux social thumb web web-4k"

_aurora() {
    local cur prev words cword
    _init_completion 2>/dev/null || {
        COMPREPLY=()
        cur="${COMP_WORDS[COMP_CWORD]}"
        prev="${COMP_WORDS[COMP_CWORD-1]}"
        words=("${COMP_WORDS[@]}")
        cword=$COMP_CWORD
    }

    local commands="convert probe presets doctor batch version lens help"
    local common="--core --probe --json --quiet -q -h --help --version"

    # Find the subcommand (first non-option word after "aurora").
    local cmd="" i
    for ((i = 1; i < cword; i++)); do
        case "${words[i]}" in
            convert|probe|presets|doctor|batch|version|lens|help) cmd="${words[i]}"; break ;;
        esac
    done

    if [[ -z "$cmd" ]]; then
        COMPREPLY=($(compgen -W "$commands $common" -- "$cur"))
        return
    fi

    case "$prev" in
        --preset|-p)
            COMPREPLY=($(compgen -W "$_aurora_presets" -- "$cur"))
            return ;;
        --core|--probe)
            COMPREPLY=($(compgen -f -- "$cur"))
            return ;;
        --out-dir|-o)
            COMPREPLY=($(compgen -d -- "$cur"))
            return ;;
        --jobs|-j|--ss|--t|--width|--fps|--scale|--target-size|--size)
            COMPREPLY=()
            return ;;
    esac

    case "$cmd" in
        convert)
            if [[ "$cur" == -* ]]; then
                COMPREPLY=($(compgen -W "--preset -p --overwrite -y --explain --dry-run --ss --t --scale --width --fps --target-size --size --metadata --extra $common" -- "$cur"))
            else
                COMPREPLY=($(compgen -f -- "$cur"))
            fi ;;
        probe)
            if [[ "$cur" == -* ]]; then
                COMPREPLY=($(compgen -W "$common" -- "$cur"))
            else
                COMPREPLY=($(compgen -f -- "$cur"))
            fi ;;
        presets|version)
            COMPREPLY=($(compgen -W "$common" -- "$cur")) ;;
        doctor)
            COMPREPLY=($(compgen -W "$common" -- "$cur")) ;;
        batch)
            if [[ "$cur" == -* ]]; then
                COMPREPLY=($(compgen -W "--out-dir -o --preset -p --jobs -j --overwrite -y $common" -- "$cur"))
            else
                COMPREPLY=($(compgen -f -- "$cur"))
            fi ;;
        lens)
            COMPREPLY=($(compgen -W "probe doctor analyze compare --help --version" -- "$cur")) ;;
        help)
            COMPREPLY=($(compgen -W "$commands" -- "$cur")) ;;
    esac
}

complete -F _aurora aurora

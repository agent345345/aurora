#!/bin/sh
# Aurora Media Engine installer.
# Usage: ./install.sh [--prefix /usr/local] [--no-engine]
set -eu

PREFIX=/usr/local
WITH_ENGINE=1
for arg in "$@"; do
    case "$arg" in
        --prefix=*) PREFIX=${arg#*=} ;;
        --prefix) shift; PREFIX=${1:-/usr/local} ;;
        --no-engine) WITH_ENGINE=0 ;;
        -h|--help)
            echo "usage: $0 [--prefix DIR] [--no-engine]"
            exit 0 ;;
        *) echo "install.sh: unknown option: $arg" >&2; exit 2 ;;
    esac
done

HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
BINDIR=$PREFIX/bin
DOCDIR=$PREFIX/share/doc/aurora
MANDIR=$PREFIX/share/man/man1

need() {
    [ -f "$HERE/$1" ] || { echo "install.sh: missing $1 in $HERE" >&2; exit 1; }
}

need aurora
install -d "$BINDIR" "$DOCDIR" "$MANDIR"
install -m 0755 "$HERE/aurora" "$BINDIR/aurora"

if [ "$WITH_ENGINE" = 1 ]; then
    if [ -f "$HERE/aurora-core" ]; then
        install -m 0755 "$HERE/aurora-core" "$BINDIR/aurora-core"
    fi
    if [ -f "$HERE/aurora-probe" ]; then
        install -m 0755 "$HERE/aurora-probe" "$BINDIR/aurora-probe"
    fi
    if [ -f "$HERE/aurora-core-edge" ]; then
        install -m 0755 "$HERE/aurora-core-edge" "$BINDIR/aurora-core-edge"
        install -m 0755 "$HERE/aurora-probe-edge" "$BINDIR/aurora-probe-edge"
    fi
fi

for f in NOTICE LICENSE README.md CHANGELOG.md BRANDING.md; do
    [ -f "$HERE/$f" ] && install -m 0644 "$HERE/$f" "$DOCDIR/$f"
done
[ -f "$HERE/man/aurora.1" ] && install -m 0644 "$HERE/man/aurora.1" "$MANDIR/aurora.1"

if [ -f "$HERE/completions/aurora.bash" ]; then
    install -d "$PREFIX/share/bash-completion/completions"
    install -m 0644 "$HERE/completions/aurora.bash" \
        "$PREFIX/share/bash-completion/completions/aurora"
fi
if [ -f "$HERE/completions/_aurora" ]; then
    install -d "$PREFIX/share/zsh/site-functions"
    install -m 0644 "$HERE/completions/_aurora" "$PREFIX/share/zsh/site-functions/_aurora"
fi
if [ -f "$HERE/completions/aurora.fish" ]; then
    install -d "$PREFIX/share/fish/vendor_completions.d"
    install -m 0644 "$HERE/completions/aurora.fish" \
        "$PREFIX/share/fish/vendor_completions.d/aurora.fish"
fi

echo "installed aurora -> $BINDIR/aurora"
if [ "$WITH_ENGINE" = 1 ] && [ -f "$BINDIR/aurora-core" ]; then
    echo "installed engine -> $BINDIR/aurora-core"
fi
echo "run: aurora doctor && aurora presets"

#!/bin/sh
# Aurora Media Engine installer.
# Usage:
#   ./install.sh                 install under ~/.local
#   PREFIX=/usr/local ./install.sh
set -eu

here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PREFIX=${PREFIX:-$HOME/.local}
DESTDIR=${DESTDIR:-}

if [ "$(id -u)" -ne 0 ] && [ "$PREFIX" = "/usr/local" ]; then
    echo "install.sh: /usr/local needs root; run with sudo or choose PREFIX" >&2
    exit 1
fi

if [ ! -x "$here/lib/aurora/aurora-core" ]; then
    echo "No bundled engine found; fetching one..."
    sh "$here/packaging/fetch-engine.sh"
fi

install -d "$DESTDIR$PREFIX/bin" \
           "$DESTDIR$PREFIX/lib/aurora" \
           "$DESTDIR$PREFIX/share/doc/aurora" \
           "$DESTDIR$PREFIX/share/man/man1"

install -m 0755 "$here/bin/aurora"            "$DESTDIR$PREFIX/bin/aurora"
install -m 0755 "$here/lib/aurora/aurora-core"  "$DESTDIR$PREFIX/lib/aurora/aurora-core"
install -m 0755 "$here/lib/aurora/aurora-probe" "$DESTDIR$PREFIX/lib/aurora/aurora-probe"
install -m 0644 "$here/README.md" "$here/NOTICE" "$here/SOURCE.md" "$here/LICENSE" \
    "$DESTDIR$PREFIX/share/doc/aurora/"
[ -f "$here/docs/aurora.1" ] && install -m 0644 "$here/docs/aurora.1" \
    "$DESTDIR$PREFIX/share/man/man1/aurora.1"

echo "Aurora installed in $PREFIX"
echo "  binary:  $PREFIX/bin/aurora"
echo "  engine:  $PREFIX/lib/aurora/aurora-core"
case ":$PATH:" in
    *":$PREFIX/bin:"*) ;;
    *) echo "Add $PREFIX/bin to PATH, then run: aurora doctor" ;;
esac

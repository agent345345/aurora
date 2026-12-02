#!/bin/sh
# Aurora Media Engine installer.
#
#   ./install.sh                     install to /usr/local
#   ./install.sh --prefix "$HOME/.local"
#   ./install.sh --prefix /opt/aurora --no-completions
#
set -eu

prefix=${PREFIX:-/usr/local}
completions=yes
man=yes

usage() {
    cat <<'EOF'
usage: install.sh [--prefix DIR] [--no-completions] [--no-man] [--help]

Installs the aurora CLI, the bundled engines, the manual page, shell
completions and documentation. Defaults to /usr/local; PREFIX=DIR works too.
EOF
}

while [ $# -gt 0 ]; do
    case "$1" in
        --prefix)      prefix=${2:?--prefix needs a directory}; shift 2 ;;
        --prefix=*)    prefix=${1#*=}; shift ;;
        --no-completions) completions=no; shift ;;
        --no-man)      man=no; shift ;;
        -h|--help)     usage; exit 0 ;;
        *)             echo "install.sh: unknown option: $1" >&2; usage >&2; exit 2 ;;
    esac
done

here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
bindir="$prefix/bin"
docdir="$prefix/share/doc/aurora"

install -d "$bindir" "$docdir"

for bin in aurora aurora-core aurora-probe aurora-measure aurora-core-edge aurora-probe-edge; do
    if [ -f "$here/$bin" ]; then
        install -m 0755 "$here/$bin" "$bindir/$bin"
    fi
done

# Source-built engines link codec libraries dynamically. Their RPATH points at
# $ORIGIN/lib, so keep the bundle self-contained under the install prefix.
if [ -d "$here/lib" ]; then
    install -d "$bindir/lib"
    for f in "$here"/lib/*; do
        [ -f "$f" ] && install -m 0755 "$f" "$bindir/lib/$(basename "$f")"
    done
fi

install -m 0644 "$here/README.md" "$docdir/README.md"
install -m 0644 "$here/LICENSE" "$docdir/LICENSE"
install -m 0644 "$here/NOTICE" "$docdir/NOTICE"
[ -f "$here/SOURCE.md" ] && install -m 0644 "$here/SOURCE.md" "$docdir/SOURCE.md"
for f in "$here"/COPYING.*; do
    [ -f "$f" ] && install -m 0644 "$f" "$docdir/$(basename "$f")"
done
[ -f "$here/CHANGELOG.md" ] && install -m 0644 "$here/CHANGELOG.md" "$docdir/CHANGELOG.md"
[ -f "$here/BRAND.md" ] && install -m 0644 "$here/BRAND.md" "$docdir/BRAND.md"
if [ -d "$here/docs" ]; then
    install -d "$docdir/docs"
    cp -R "$here/docs/." "$docdir/docs/"
fi

if [ "$man" = yes ] && [ -f "$here/man/aurora.1" ]; then
    install -d "$prefix/share/man/man1"
    install -m 0644 "$here/man/aurora.1" "$prefix/share/man/man1/aurora.1"
fi

if [ "$completions" = yes ]; then
    if [ -f "$here/completions/aurora.bash" ]; then
        install -d "$prefix/share/bash-completion/completions"
        install -m 0644 "$here/completions/aurora.bash" \
            "$prefix/share/bash-completion/completions/aurora"
    fi
    if [ -f "$here/completions/_aurora" ]; then
        install -d "$prefix/share/zsh/site-functions"
        install -m 0644 "$here/completions/_aurora" "$prefix/share/zsh/site-functions/_aurora"
    fi
    if [ -f "$here/completions/aurora.fish" ]; then
        install -d "$prefix/share/fish/vendor_completions.d"
        install -m 0644 "$here/completions/aurora.fish" \
            "$prefix/share/fish/vendor_completions.d/aurora.fish"
    fi
fi

# Aurora Lens is a separate MIT-licensed executable; `aurora lens` finds it
# next to the CLI or via $AURORA_LENS.
if [ -f "$here/lens/aurora_lens.py" ]; then
    install -d "$prefix/lib/aurora-lens"
    install -m 0644 "$here/lens/aurora_lens.py" "$prefix/lib/aurora-lens/aurora_lens.py"
    cat > "$bindir/aurora-lens" <<EOF
#!/bin/sh
exec python3 "$prefix/lib/aurora-lens/aurora_lens.py" "\$@"
EOF
    chmod 0755 "$bindir/aurora-lens"
    install -d "$prefix/share/doc/aurora-lens"
    for f in README.md NOTICE LICENSE; do
        [ -f "$here/lens/$f" ] && install -m 0644 "$here/lens/$f" "$prefix/share/doc/aurora-lens/$f"
    done
fi

cat <<EOF
Aurora installed under $prefix

  $bindir/aurora
  $bindir/aurora-core        (full-codec engine)
  $bindir/aurora-measure     (VMAF companion for Aurora Lens, if bundled)
  $bindir/aurora-core-edge   (source-built edge engine, if bundled)

Try:
  aurora doctor
  aurora convert input.mov output.mp4 --preset web
EOF

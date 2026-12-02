#!/usr/bin/env python3
"""Rebrand an FFmpeg static binary's program name in place.

The FFmpeg static builds from johnvansickle.com embed a single NUL-terminated
``program_name`` string ("ffmpeg" / "ffprobe").  Replacing that string with a
same-length product name changes the banner, usage line and log prefix without
touching code or behaviour.  FFmpeg's copyright and license notices are kept.

Usage:
    python3 tools/rebrand-engine.py aurora-core ffmpeg aurora
    python3 tools/rebrand-engine.py aurora-probe ffprobe aurora

Safety: the replacement must not be longer than the original string (it writes
in place), must occur exactly once, and the result is verified by running the
binary with ``-version``.
"""
from __future__ import annotations

import os
import subprocess
import sys


def patch(path: str, old: str, new: str) -> None:
    if len(new) > len(old):
        raise SystemExit(f"replacement {new!r} is longer than {old!r}")
    data = bytearray(open(path, "rb").read())
    needle = b"\0" + old.encode() + b"\0"
    hits = []
    start = 0
    while True:
        i = data.find(needle, start)
        if i < 0:
            break
        hits.append(i)
        start = i + 1
    if len(hits) != 1:
        raise SystemExit(f"expected exactly one {old!r} string, found {len(hits)}")
    i = hits[0] + 1
    data[i : i + len(old)] = new.encode() + b"\0" * (len(old) - len(new))
    open(path, "wb").write(data)
    os.chmod(path, 0o755)
    print(f"patched {path}: {old} -> {new}")


def verify(path: str) -> None:
    out = subprocess.run([os.path.abspath(path), "-version"], capture_output=True, text=True).stdout
    first = out.splitlines()[0] if out else ""
    print(first)
    if not first.startswith(("aurora", "Aurora")):
        raise SystemExit("verification failed: banner does not start with aurora")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    patch(sys.argv[1], sys.argv[2], sys.argv[3])
    verify(sys.argv[1])

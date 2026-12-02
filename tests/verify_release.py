#!/usr/bin/env python3
"""Verify an Aurora release directory or tarball before publishing.

Checks layout, attribution/licensing, executable bits, branding of the engine
and CLI, optional SHA256SUMS, then (optionally) runs the full conformance
suite against what is actually inside the package.

Usage:
    python3 verify_release.py --release dist/aurora-1.1.0-linux-x86_64.tar.gz
    python3 verify_release.py --release dist/ --write-sha
    python3 verify_release.py --release dist/ --no-selftest --json report.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile

CHECKS: list[dict] = []


def add(name: str, ok: bool, detail: str) -> None:
    CHECKS.append({"check": name, "status": "pass" if ok else "fail", "detail": detail})
    print(f"[{'PASS' if ok else 'FAIL'}] {name:<32} {detail}")


def find(root: str, *names: str) -> str | None:
    for name in names:
        p = os.path.join(root, name)
        if os.path.exists(p):
            return p
    return None


def run(cmd: list[str], timeout: int = 60, stdin: str | None = None):
    return subprocess.run(cmd, input=stdin.encode() if stdin else None,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--release", required=True, help="release dir or .tar.gz")
    ap.add_argument("--json", dest="json_path")
    ap.add_argument("--write-sha", action="store_true")
    ap.add_argument("--no-selftest", action="store_true")
    ap.add_argument("--skip-engine-branding", action="store_true",
                    help="allow an unbranded (stock) engine for wrapper-only packages")
    ap.add_argument("--timeout", type=int, default=180)
    args = ap.parse_args()

    tmp = None
    rel = os.path.abspath(args.release)
    if os.path.isfile(rel):
        tmp = tempfile.mkdtemp(prefix="aurora-verify-")
        try:
            with tarfile.open(rel, "r:*") as tf:
                tf.extractall(tmp, filter="data")
        except Exception as e:  # noqa: BLE001
            sys.exit(f"cannot extract {rel}: {e}")
        roots = [os.path.join(tmp, e) for e in os.listdir(tmp)]
        root = roots[0] if len(roots) == 1 and os.path.isdir(roots[0]) else tmp
        print(f"tarball: {rel}\nextracted: {root}\n")
    else:
        root = rel
        print(f"release dir: {root}\n")

    engine = find(root, "bin/aurora-core", "libexec/aurora/aurora-core",
                  "aurora-core", "bin/ffmpeg", "ffmpeg")
    probe = find(root, "bin/aurora-probe", "libexec/aurora/aurora-probe",
                 "aurora-probe", "bin/ffprobe", "ffprobe")
    wrapper = find(root, "bin/aurora", "aurora")
    add("layout.engine", bool(engine), os.path.relpath(engine, root) if engine else "missing")
    add("layout.wrapper", bool(wrapper), os.path.relpath(wrapper, root) if wrapper else "missing")
    add("layout.probe", bool(probe), os.path.relpath(probe, root) if probe else "missing (optional)")
    add("layout.license", bool(find(root, "LICENSE", "LICENSE.md", "COPYING.GPLv3", "COPYING")),
        "present" if find(root, "LICENSE", "LICENSE.md", "COPYING.GPLv3", "COPYING") else "missing")
    notice = find(root, "NOTICE", "NOTICE.md", "docs/NOTICE")
    add("layout.notice", bool(notice), "present" if notice else "missing")

    if notice:
        text = open(notice, encoding="utf-8", errors="replace").read()
        add("legal.ffmpeg_attribution", "FFmpeg" in text, "mentions FFmpeg")
        add("legal.gpl", "GPL" in text or "General Public License" in text, "mentions GPL")
        add("legal.source_offer", any(k in text.lower() for k in ("source", "github.com", "git ")),
            "mentions source availability")
    else:
        add("legal.ffmpeg_attribution", False, "no NOTICE")
        add("legal.gpl", False, "no NOTICE")
        add("legal.source_offer", False, "no NOTICE")

    readme = find(root, "README.md", "README")
    add("layout.readme", bool(readme), "present" if readme else "missing")

    if engine:
        add("perm.engine", os.access(engine, os.X_OK), "executable" if os.access(engine, os.X_OK) else "NOT executable")
        p = run([engine, "-hide_banner", "-version"], timeout=30)
        out = (p.stdout + p.stderr).decode(errors="replace")
        add("engine.runs", p.returncode == 0, out.splitlines()[0] if out else "no output")
        branding_ok = "aurora" in out.lower() and "ffmpeg" in out.lower()
        if args.skip_engine_branding and not branding_ok:
            add("engine.branding", True, "SKIPPED (stock engine allowed: wrapper-only package)")
        else:
            add("engine.branding", branding_ok,
                "aurora + FFmpeg attribution" if branding_ok else "missing aurora or FFmpeg in -version")
        add("engine.license_line", "gpl" in out.lower() or "license" in out.lower(),
            "license reported" if ("gpl" in out.lower() or "license" in out.lower()) else "no license line")
    if wrapper:
        add("perm.wrapper", os.access(wrapper, os.X_OK), "executable" if os.access(wrapper, os.X_OK) else "NOT executable")
        p = run([wrapper, "--version"], timeout=30)
        out = (p.stdout + p.stderr).decode(errors="replace")
        add("wrapper.version", p.returncode == 0 and "aurora" in out.lower(),
            out.strip().splitlines()[0] if out.strip() else "no output")

    manifest = find(root, "SHA256SUMS", "SHA256SUMS.txt", "checksums.txt")
    if manifest:
        bad = 0
        lines = open(manifest, encoding="utf-8").read().splitlines()
        for line in lines:
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) < 2:
                continue
            digest, name = parts[0], parts[-1].lstrip("*")
            target = os.path.join(root, name)
            if not os.path.exists(target):
                bad += 1
                continue
            if sha256(target) != digest:
                bad += 1
        add("integrity.manifest", bad == 0, f"{len(lines)} entries, {bad} bad")
    else:
        if args.write_sha:
            lines = []
            for dirpath, _dirs, files in os.walk(root):
                for f in sorted(files):
                    if f in ("SHA256SUMS", "SHA256SUMS.txt") or f.endswith(".sha256"):
                        continue
                    full = os.path.join(dirpath, f)
                    lines.append(f"{sha256(full)}  {os.path.relpath(full, root)}")
            with open(os.path.join(root, "SHA256SUMS"), "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
            add("integrity.manifest", True, f"generated {len(lines)} entries")
        else:
            add("integrity.manifest", True, "absent (use --write-sha to generate)")

    if args.no_selftest:
        add("conformance.suite", True, "skipped (--no-selftest)")
    elif engine and wrapper:
        suite = os.path.join(os.path.dirname(os.path.abspath(__file__)), "selftest.py")
        cmd = [sys.executable, suite, "--engine", engine, "--wrapper", wrapper,
               "--timeout", str(args.timeout)]
        if probe:
            cmd += ["--probe", probe]
        if args.skip_engine_branding:
            cmd += ["--skip-branding"]
        env = dict(os.environ)
        if engine:
            env.setdefault("AURORA_ENGINE", engine)
        if probe:
            env.setdefault("AURORA_PROBE", probe)
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           timeout=args.timeout * 20, env=env)
        tail = p.stdout.decode(errors="replace").strip().splitlines()[-1] if p.stdout else ""
        add("conformance.suite", p.returncode == 0, tail or "no output")
    else:
        add("conformance.suite", False, "need both engine and wrapper to run")

    failed = sum(c["status"] == "fail" for c in CHECKS)
    report = {
        "release": rel,
        "root": root,
        "failed": failed,
        "checks": CHECKS,
        "sha256_tarball": sha256(rel) if os.path.isfile(rel) else None,
    }
    print(f"\n{len(CHECKS) - failed}/{len(CHECKS)} checks passed")
    if os.path.isfile(rel):
        print(f"tarball sha256: {report['sha256_tarball']}")
    if args.json_path:
        with open(args.json_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
        print(f"report: {args.json_path}")
    if tmp:
        shutil.rmtree(tmp, ignore_errors=True)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""End-to-end tests for the aurora CLI.

Run:
    AURORA_CORE=/path/to/ffmpeg AURORA_PROBE=/path/to/ffprobe \
        python3 -m unittest discover -s tests -v

The suite generates its own fixtures with the engine (lavfi), so it needs no
network access and no checked-in sample media.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AURORA = ROOT / "aurora"


def find_tool(*names: str) -> str:
    engine = any(n in ("ffmpeg", "aurora-core") for n in names)
    envs = ("AURORA_CORE", "AURORA_FFMPEG") if engine else ("AURORA_PROBE", "AURORA_FFPROBE")
    for env in envs:
        value = os.environ.get(env)
        if value and Path(value).is_file():
            return value
    for name in names:
        local = ROOT / name
        if local.is_file() and os.access(local, os.X_OK):
            return str(local)
        found = shutil.which(name)
        if found:
            return found
    raise unittest.SkipTest(f"no engine/probe found ({names})")


def run(cmd, **kw):
    return subprocess.run(cmd, text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, timeout=180, **kw)


class AuroraTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = find_tool("aurora-core", "ffmpeg")
        cls.probe = find_tool("aurora-probe", "ffprobe")
        cls.env = dict(os.environ, AURORA_CORE=cls.engine, AURORA_PROBE=cls.probe)
        cls.tmp = tempfile.TemporaryDirectory(prefix="aurora-test-")
        cls.dir = Path(cls.tmp.name)
        cls.src = cls.dir / "sample.mp4"
        p = run([
            cls.engine, "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=24",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
            "-t", "2", "-c:v", "mpeg4", "-q:v", "4", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", str(cls.src),
        ])
        if p.returncode != 0:
            raise unittest.SkipTest("engine cannot generate a test fixture: " + p.stderr[-300:])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def aurora(self, *args):
        return run([sys.executable, str(AURORA), *map(str, args)], env=self.env)

    def test_version_brand(self):
        p = self.aurora("--version")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("Aurora", p.stdout)

    def test_help(self):
        p = self.aurora("--help")
        self.assertEqual(p.returncode, 0)
        self.assertIn("usage", p.stdout.lower())

    def test_lens_is_bundled(self):
        lens = ROOT / "lens" / "aurora-lens"
        if not lens.is_file():
            self.skipTest("lens/ not bundled in this checkout")
        p = self.aurora("lens", "--version")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("Aurora Lens", p.stdout + p.stderr)

    def test_probe_json(self):
        p = self.aurora("probe", self.src, "--json")
        self.assertEqual(p.returncode, 0, p.stderr)
        data = json.loads(p.stdout)
        self.assertEqual(data["file"], str(self.src))
        self.assertTrue(any(s["type"] == "video" for s in data["streams"]))

    def test_convert_default_name_does_not_overwrite_source(self):
        before = self.src.read_bytes()
        p = self.aurora("convert", self.src, "-p", "mobile", "--overwrite", "--quiet")
        self.assertEqual(p.returncode, 0, p.stderr)
        expected = self.dir / "sample-mobile.mp4"
        self.assertTrue(expected.is_file())
        self.assertEqual(before, self.src.read_bytes(), "source was modified")

    def test_convert_explicit_output(self):
        out = self.dir / "explicit.mp4"
        p = self.aurora("convert", self.src, out, "-p", "web", "--overwrite", "--quiet")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertGreater(out.stat().st_size, 0)
        q = run([self.probe, "-v", "error", "-select_streams", "v:0",
                 "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(out)])
        self.assertIn(q.stdout.strip(), ("h264", "mpeg4"))

    def test_same_path_refused(self):
        p = self.aurora("convert", self.src, self.src, "-p", "web")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("overwrite the input", p.stderr)

    def test_dry_run_writes_nothing(self):
        out = self.dir / "dry.mp4"
        p = self.aurora("convert", self.src, out, "-p", "web", "--dry-run")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse(out.exists())
        self.assertRegex(p.stdout, r"-c:v (libx264|h264_nvenc|mpeg4)")

    def test_json_progress_is_monotonic(self):
        out = self.dir / "json.mp4"
        p = self.aurora("convert", self.src, out, "-p", "mobile", "--overwrite", "--json")
        self.assertEqual(p.returncode, 0, p.stderr)
        events = [json.loads(line) for line in p.stdout.splitlines() if line.strip()]
        pcts = [e["percent"] for e in events if e.get("event") == "progress"]
        media = [e["media_s"] for e in events if e.get("event") == "progress"]
        self.assertTrue(events and events[-1]["event"] == "done")
        self.assertEqual(pcts, sorted(pcts), f"percent went backwards: {pcts}")
        self.assertEqual(media, sorted(media), f"media time went backwards: {media}")
        self.assertEqual(len(pcts), len(set(zip(media, pcts))), "duplicate progress events")

    def test_batch_manifest(self):
        outdir = self.dir / "batch"
        p = self.aurora("batch", self.src, "-o", outdir, "-p", "thumb", "--overwrite", "--json")
        self.assertEqual(p.returncode, 0, p.stderr)
        manifest = outdir / "aurora-manifest.json"
        self.assertTrue(manifest.is_file())
        data = json.loads(manifest.read_text())
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["failed"], 0)

    def test_batch_same_stem_never_collides(self):
        d1 = self.dir / "dup" / "one"
        d2 = self.dir / "dup" / "two"
        d1.mkdir(parents=True)
        d2.mkdir(parents=True)
        for d in (d1, d2):
            shutil.copy2(self.src, d / "clip.mp4")
        outdir = self.dir / "dupout"
        p = self.aurora("batch", d1 / "clip.mp4", d2 / "clip.mp4",
                        "-o", outdir, "-p", "web", "--overwrite", "--json")
        self.assertEqual(p.returncode, 0, p.stderr)
        data = json.loads((outdir / "aurora-manifest.json").read_text())
        outputs = [r["output"] for r in data["results"]]
        self.assertEqual(len(outputs), 2)
        self.assertEqual(len(set(outputs)), 2, f"outputs collided: {outputs}")
        for out in outputs:
            self.assertTrue(Path(out).is_file())
            self.assertGreater(Path(out).stat().st_size, 0)

    def test_batch_same_stem_with_existing_first_output(self):
        d1 = self.dir / "dup2" / "one"
        d2 = self.dir / "dup2" / "two"
        d1.mkdir(parents=True)
        d2.mkdir(parents=True)
        for d in (d1, d2):
            shutil.copy2(self.src, d / "clip.mp4")
        outdir = self.dir / "dup2out"
        outdir.mkdir()
        sentinel = outdir / "clip.mp4"
        sentinel.write_bytes(b"keep me")
        p = self.aurora("batch", d1 / "clip.mp4", d2 / "clip.mp4",
                        "-o", outdir, "-p", "web")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(sentinel.read_bytes(), b"keep me")
        second = outdir / "clip-2.mp4"
        self.assertTrue(second.is_file(), p.stderr)
        self.assertGreater(second.stat().st_size, 0)

    def test_missing_input_is_actionable(self):
        p = self.aurora("probe", self.dir / "nope.mp4")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("input not found", p.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)

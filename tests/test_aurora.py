#!/usr/bin/env python3
"""End-to-end tests for the Aurora CLI.

The suite builds its own fixtures with lavfi, so no sample media or network is
needed. Run from the release root:

    python3 -m unittest discover -s tests -v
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
AURORA = ROOT / "bin" / "aurora"
ENGINE = ROOT / "lib" / "aurora" / "aurora-core"
PROBE = ROOT / "lib" / "aurora" / "aurora-probe"


def run(*args, cwd=None, timeout=180):
    return subprocess.run(
        [sys.executable, str(AURORA), *map(str, args)],
        cwd=cwd, capture_output=True, text=True, timeout=timeout,
    )


def probe_json(path):
    out = subprocess.run(
        [str(PROBE), "-v", "error", "-show_format", "-show_streams",
         "-of", "json", str(path)],
        capture_output=True, text=True, timeout=60,
    )
    return json.loads(out.stdout)


class AuroraTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not AURORA.is_file():
            raise unittest.SkipTest("bin/aurora not found")
        if not ENGINE.is_file():
            raise unittest.SkipTest("lib/aurora/aurora-core not found")
        cls.work = Path(tempfile.mkdtemp(prefix="aurora-test-", dir=ROOT))
        cls.clip = cls.work / "clip.mp4"
        subprocess.run([
            str(ENGINE), "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=24",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
            "-t", "2", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "30",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(cls.clip),
        ], check=True, timeout=120)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.work, ignore_errors=True)

    # -- basics ---------------------------------------------------------
    def test_version_reports_aurora_engine(self):
        r = run("version")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("aurora", r.stdout.lower())
        self.assertIn("aurora version", r.stdout)

    def test_doctor(self):
        r = run("doctor")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("libx264", r.stdout)

    def test_probe_json_is_machine_readable(self):
        r = run("probe", self.clip, "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        info = json.loads(r.stdout)
        self.assertIn("streams", info)

    # -- conversion -----------------------------------------------------
    def test_convert_mp4(self):
        out = self.work / "web.mp4"
        r = run("convert", self.clip, out, "--preset", "web")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(out.is_file() and out.stat().st_size > 1000)
        codecs = {s.get("codec_name") for s in probe_json(out)["streams"]}
        self.assertIn("h264", codecs)
        self.assertIn("aac", codecs)

    def test_convert_webm(self):
        out = self.work / "web.webm"
        r = run("convert", self.clip, out, "--preset", "webm")
        self.assertEqual(r.returncode, 0, r.stderr)
        codecs = {s.get("codec_name") for s in probe_json(out)["streams"]}
        self.assertIn("vp9", codecs)

    def test_impossible_container_is_explained(self):
        r = run("convert", self.clip, self.work / "bad.webm", "--preset", "web")
        self.assertEqual(r.returncode, 1)
        self.assertIn("cannot be written", r.stderr)
        self.assertIn("--preset webm", r.stderr)

    def test_compress_hits_target(self):
        out = self.work / "small.mp4"
        r = run("compress", self.clip, out, "--size", "120KB")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertLessEqual(out.stat().st_size, 120 * 1024 * 1.15)

    def test_gif(self):
        out = self.work / "loop.gif"
        r = run("gif", self.clip, out, "--width", "240")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(out.read_bytes()[:6], b"GIF89a")

    def test_thumbnails(self):
        r = run("thumb", self.clip, "-n", "3", "-o", self.work / "t")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertGreaterEqual(len(list(self.work.glob("t-*.jpg"))), 2)

    def test_audio_extract(self):
        out = self.work / "audio.mp3"
        r = run("audio", self.clip, out)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertGreater(out.stat().st_size, 1000)

    def test_frame(self):
        out = self.work / "frame.png"
        r = run("frame", self.clip, out, "-t", "1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(out.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")

    def test_cut(self):
        out = self.work / "cut.mp4"
        r = run("cut", self.clip, out, "--start", "0.5", "--duration", "1")
        self.assertEqual(r.returncode, 0, r.stderr)
        duration = float(probe_json(out)["format"]["duration"])
        self.assertAlmostEqual(duration, 1.0, delta=0.25)

    def test_speed(self):
        out = self.work / "fast.mp4"
        r = run("speed", self.clip, out, "--factor", "2")
        self.assertEqual(r.returncode, 0, r.stderr)
        duration = float(probe_json(out)["format"]["duration"])
        self.assertAlmostEqual(duration, 1.0, delta=0.25)

    def test_join(self):
        a, b = self.work / "j1.mp4", self.work / "j2.mp4"
        run("cut", self.clip, a, "--start", "0", "--duration", "1")
        run("cut", self.clip, b, "--start", "1", "--duration", "1")
        out = self.work / "joined.mp4"
        r = run("join", a, b, "-o", out, "-y")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertGreater(float(probe_json(out)["format"]["duration"]), 1.5)

    def test_batch(self):
        outdir = self.work / "batch"
        r = run("batch", str(self.clip), "-p", "mobile", "-o", outdir, "-j", "2")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(list(outdir.glob("*.mp4")))

    def test_plan_and_run(self):
        r = run("plan", self.clip, self.work / "p.mp4", "--preset", "web")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("-c:v", r.stdout)
        out = self.work / "raw.mp4"
        r = run("run", "-hide_banner", "-loglevel", "error", "-y",
                "-i", self.clip, "-t", "0.5", "-c", "copy", out)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(out.is_file())


if __name__ == "__main__":
    unittest.main(verbosity=2)

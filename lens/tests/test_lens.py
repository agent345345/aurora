#!/usr/bin/env python3
"""Unit tests for Aurora Lens (no network, no media needed for most tests)."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import aurora_lens as lens  # noqa: E402


class TestInterpolation(unittest.TestCase):
    def test_linear_midpoint(self):
        self.assertAlmostEqual(lens._interp(2.5, [1, 2, 3, 4], [10, 20, 30, 40]), 25.0)

    def test_clamps_low_high(self):
        self.assertEqual(lens._interp(0, [1, 2], [5, 6]), 5)
        self.assertEqual(lens._interp(9, [1, 2], [5, 6]), 6)

    def test_degenerate(self):
        self.assertEqual(lens._interp(5, [2, 2], [1, 2]), 2)


class TestSampling(unittest.TestCase):
    def test_single_sample_centered(self):
        samples = lens.pick_samples(60.0, 1, 2.0)
        self.assertEqual(len(samples), 1)
        self.assertAlmostEqual(samples[0].start, 29.0)

    def test_multiple_samples_inside_bounds(self):
        samples = lens.pick_samples(120.0, 5, 2.0)
        self.assertEqual(len(samples), 5)
        self.assertGreaterEqual(samples[0].start, 0)
        self.assertLessEqual(samples[-1].start + samples[-1].duration, 120.0)
        starts = [s.start for s in samples]
        self.assertEqual(starts, sorted(starts))

    def test_short_source(self):
        samples = lens.pick_samples(1.0, 3, 2.0)
        self.assertEqual(len(samples), 1)
        self.assertLessEqual(samples[0].duration, 1.0)

    def test_zero_duration(self):
        with self.assertRaises(lens.LensError):
            lens.pick_samples(0.0, 3, 2.0)


class TestHeights(unittest.TestCase):
    def test_auto_1080(self):
        self.assertEqual(lens._auto_heights(1080, None), [1080, 720])

    def test_auto_720(self):
        self.assertEqual(lens._auto_heights(720, None), [720, 480])

    def test_auto_360(self):
        self.assertEqual(lens._auto_heights(360, None), [360])

    def test_explicit_capped_and_even(self):
        self.assertEqual(lens._auto_heights(1080, [1081, 999]), [1080, 998])

    def test_never_below_source(self):
        self.assertEqual(lens._auto_heights(480, [1080]), [480])


class TestRecommendation(unittest.TestCase):
    def pts(self):
        return [
            lens.Point(height=1080, crf=18, bitrate_kbps=8000, quality=97, p5=96, frames=60, encoded_bytes=1, segment_seconds=1),
            lens.Point(height=1080, crf=24, bitrate_kbps=3000, quality=93, p5=91, frames=60, encoded_bytes=1, segment_seconds=1),
            lens.Point(height=1080, crf=30, bitrate_kbps=1500, quality=87, p5=84, frames=60, encoded_bytes=1, segment_seconds=1),
            lens.Point(height=720, crf=18, bitrate_kbps=4000, quality=96, p5=95, frames=60, encoded_bytes=1, segment_seconds=1),
            lens.Point(height=720, crf=24, bitrate_kbps=1500, quality=92, p5=90, frames=60, encoded_bytes=1, segment_seconds=1),
            lens.Point(height=720, crf=30, bitrate_kbps=700, quality=86, p5=83, frames=60, encoded_bytes=1, segment_seconds=1),
        ]

    def test_picks_lowest_bitrate_meeting_target(self):
        # target 90: 720p CRF 24 at 1500 kb/s beats 1080p CRF ~25 (between 3 Mbps and ...)
        rec = lens.refine_recommendation(self.pts(), 90)
        self.assertTrue(rec["meets_target"])
        self.assertEqual(rec["height"], 720)
        self.assertLessEqual(rec["estimated_bitrate_kbps"], 1500)

    def test_prefers_higher_resolution_within_3pct(self):
        points = [
            lens.Point(height=1080, crf=24, bitrate_kbps=1000, quality=90, p5=89, frames=60, encoded_bytes=1, segment_seconds=1),
            lens.Point(height=1080, crf=27, bitrate_kbps=800, quality=88, p5=87, frames=60, encoded_bytes=1, segment_seconds=1),
            lens.Point(height=720, crf=24, bitrate_kbps=1000, quality=90, p5=89, frames=60, encoded_bytes=1, segment_seconds=1),
            lens.Point(height=720, crf=27, bitrate_kbps=780, quality=89, p5=88, frames=60, encoded_bytes=1, segment_seconds=1),
        ]
        rec = lens.refine_recommendation(points, 89.5)
        self.assertTrue(rec["meets_target"])
        # 720p at 1000 is minimal; 1080p at 1000 is within 3%, so 1080p wins
        self.assertEqual(rec["height"], 1080)

    def test_infeasible_returns_best_effort(self):
        rec = lens.refine_recommendation(self.pts(), 99.9)
        self.assertFalse(rec["meets_target"])
        self.assertGreaterEqual(rec["estimated_quality"], 96)

    def test_interpolates_crf(self):
        points = [
            lens.Point(height=1080, crf=20, bitrate_kbps=5000, quality=95, p5=94, frames=60, encoded_bytes=1, segment_seconds=1),
            lens.Point(height=1080, crf=24, bitrate_kbps=3000, quality=91, p5=90, frames=60, encoded_bytes=1, segment_seconds=1),
            lens.Point(height=1080, crf=28, bitrate_kbps=1800, quality=87, p5=86, frames=60, encoded_bytes=1, segment_seconds=1),
        ]
        rec = lens.refine_recommendation(points, 93)
        self.assertTrue(rec["meets_target"])
        self.assertTrue(20 < rec["crf"] < 24)
        self.assertTrue(3000 < rec["estimated_bitrate_kbps"] < 5000)
        self.assertAlmostEqual(rec["estimated_quality"], 93.0, places=2)


class TestLadder(unittest.TestCase):
    def test_ladder_pairs_targets_with_distinct_resolutions(self):
        points = TestRecommendation().pts()
        rungs = lens.build_ladder(points, [1080, 720], [95, 90])
        self.assertEqual([r["height"] for r in rungs], [1080, 720])
        self.assertEqual(rungs[0]["target"], 95)
        self.assertEqual(rungs[1]["target"], 90)
        self.assertGreater(rungs[0]["estimated_bitrate_kbps"], rungs[1]["estimated_bitrate_kbps"])

    def test_ladder_skips_missing_height(self):
        rungs = lens.build_ladder(TestRecommendation().pts(), [1080, 9999], [95, 90])
        self.assertEqual(len(rungs), 1)
        self.assertEqual(rungs[0]["height"], 1080)


class TestCommand(unittest.TestCase):
    def test_scale_and_audio(self):
        cmd = lens.recommendation_command("in.mov", 720, 1080, 23, "slow", "aac")
        self.assertIn("scale=-2:720", cmd)
        self.assertIn("-crf 23", cmd)
        self.assertIn("-c:a aac", cmd)
        self.assertTrue(cmd.startswith("aurora-core -i"))

    def test_no_scale_when_same_height(self):
        cmd = lens.recommendation_command("in.mp4", 1080, 1080, 20, "slow", None)
        self.assertNotIn("scale=", cmd)
        self.assertIn("-an", cmd)


class TestVmafParsing(unittest.TestCase):
    def test_parses_frames_and_skips_nan(self):
        payload = {
            "version": "2.3.0",
            "frames": [
                {"frameNum": 0, "metrics": {"vmaf": 95.5}},
                {"frameNum": 1, "metrics": {"vmaf": 94.0}},
                {"frameNum": 2, "metrics": {"vmaf": None}},
                {"frameNum": 3, "metrics": {}},
            ],
        }
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump(payload, fh)
            path = fh.name
        try:
            values = lens._parse_vmaf_json(path)
        finally:
            os.unlink(path)
        self.assertEqual(values, [95.5, 94.0])

    def test_summary_is_sane(self):
        m = lens._summarize([90, 95, 100, 80, 99, 98], "vmaf")
        self.assertAlmostEqual(m.mean, 93.6667, places=3)
        self.assertEqual(m.frames, 6)
        self.assertEqual(m.minimum, 80)
        self.assertGreater(m.harmonic, 80)
        self.assertLess(m.harmonic, m.mean)

    def test_empty_raises(self):
        with self.assertRaises(lens.LensError):
            lens._summarize([], "vmaf")


class TestCli(unittest.TestCase):
    def test_parser_requires_command(self):
        parser = lens.build_parser()
        with self.assertRaises(SystemExit):
            parser.parse_args([])

    def test_analyze_defaults(self):
        parser = lens.build_parser()
        args = parser.parse_args(["analyze", "x.mp4"])
        self.assertEqual(args.command, "analyze")
        self.assertEqual(args.metric, "vmaf")
        self.assertEqual(args.target, 93.0)
        self.assertEqual(args.jobs, 1)

    def test_explicit_engine_must_exist(self):
        with self.assertRaises(lens.LensError) as ctx:
            lens.find_engine("/nonexistent/aurora-core")
        self.assertIn("not an executable", str(ctx.exception))

    def test_doctor_survives_silent_probe(self):
        with tempfile.TemporaryDirectory() as td:
            eng = Path(td) / "engine"
            eng.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            eng.chmod(0o755)
            probe = Path(td) / "probe"
            probe.write_text("#!/bin/sh\necho 'libvpx.so.12: missing' >&2\nexit 1\n",
                             encoding="utf-8")
            probe.chmod(0o755)
            report = lens.doctor(str(eng), str(probe), measure_engine=str(eng))
            checks = {c["name"]: c for c in report["checks"]}
            self.assertFalse(checks["probe"]["ok"])
            self.assertIn("libvpx", checks["probe"]["detail"])
            self.assertFalse(report["ready"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

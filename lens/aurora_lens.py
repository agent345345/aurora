#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Aurora Lens — per-title encode optimization for the Aurora media engine.

Stock FFmpeg tells you *how* to encode. Aurora Lens tells you *what* to encode:
it runs sampled resolution x CRF trials, measures quality (VMAF/SSIM/PSNR),
finds the quality/bitrate knee, and emits a ready-to-run command and an
ABR-ready ladder.

Aurora Lens is part of the Aurora Media Engine project and calls FFmpeg as its
engine. FFmpeg remains the work of the FFmpeg developers; see NOTICE.

Zero third-party dependencies. Python 3.8+.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

VERSION = "0.1.0"
PRODUCT = "Aurora Lens"
TAGLINE = "see what your encoder can't"

# ---------------------------------------------------------------------------
# small utilities
# ---------------------------------------------------------------------------

_ANSI = sys.stdout.isatty() and os.environ.get("NO_COLOR") is None


def _c(code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _ANSI else text


def bold(t: str) -> str:
    return _c("1", t)


def cyan(t: str) -> str:
    return _c("36", t)


def green(t: str) -> str:
    return _c("32", t)


def yellow(t: str) -> str:
    return _c("33", t)


def red(t: str) -> str:
    return _c("31", t)


def dim(t: str) -> str:
    return _c("2", t)


class LensError(RuntimeError):
    """A user-facing error."""


def log(msg: str, quiet: bool = False) -> None:
    if not quiet:
        print(msg, file=sys.stderr, flush=True)


def fmt_kbps(kbps: Optional[float]) -> str:
    if kbps is None:
        return "?"
    if kbps >= 1000:
        return f"{kbps / 1000:.2f} Mb/s"
    return f"{kbps:.0f} kb/s"


def fmt_bytes(n: Optional[float]) -> str:
    if n is None:
        return "?"
    units = ["B", "KiB", "MiB", "GiB", "TiB"]
    i = 0
    while n >= 1024 and i < len(units) - 1:
        n /= 1024.0
        i += 1
    return f"{n:.1f} {units[i]}"


def fmt_duration(sec: Optional[float]) -> str:
    if sec is None:
        return "?"
    sec = float(sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    if h:
        return f"{h}:{m:02d}:{s:05.2f}"
    return f"{m}:{s:05.2f}"


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def even_height(h: float, source_h: int) -> int:
    """Nearest even height at or below the requested value, capped to source."""
    h = int(h) // 2 * 2
    h = max(144, min(source_h, h))
    return h


def parse_csv_floats(value: str) -> List[float]:
    try:
        return [float(x) for x in value.replace(";", ",").split(",") if x.strip()]
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"expected comma-separated numbers: {value}") from exc


def parse_csv_ints(value: str) -> List[int]:
    try:
        return [int(x) for x in value.replace(";", ",").split(",") if x.strip()]
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"expected comma-separated integers: {value}") from exc


# ---------------------------------------------------------------------------
# engine discovery / subprocess
# ---------------------------------------------------------------------------

def _is_executable(path: str) -> bool:
    return bool(path) and os.path.isfile(path) and os.access(path, os.X_OK)


def _search_names(name: str) -> Iterable[str]:
    yield name
    yield f"{name}-core"
    yield f"aurora-{name}"


def find_engine(explicit: Optional[str] = None, exclude: Sequence[str] = ()) -> str:
    """Find a *raw* FFmpeg-compatible engine binary (not the aurora UX wrapper)."""
    skip = {os.path.abspath(x) for x in exclude if x}
    candidates: List[str] = []
    if explicit:
        if not _is_executable(explicit):
            raise LensError(
                f"--engine is not an executable file: {explicit} "
                "(relative paths are resolved from the current directory)"
            )
        candidates.append(explicit)
    for var in ("AURORA_LENS_ENGINE", "AURORA_FFMPEG", "AURORA_CORE"):
        env = os.environ.get(var)
        if env:
            candidates.append(env)
    here = Path(__file__).resolve().parent
    for base in (here, here.parent, here.parent.parent, Path.cwd()):
        for rel in (
            "vendor/ffmpeg-7.0.2-amd64-static/ffmpeg",
            "vendor/ffmpeg-static/ffmpeg",
            "vendor/ffmpeg",
            "vendor/bin/ffmpeg",
            "bin/ffmpeg",
            "bin/aurora-core",
            "bin/aurora-core-edge",
            "bin/aurora-measure",
            "aurora/aurora-core",
            "lib/aurora/aurora-core",
            "lib/aurora-core",
            "dist/aurora-core",
            "dist/aurora-measure",
            "dist/ffmpeg",
            "aurora-core",
            "aurora-measure",
            "aurora-core-edge",
            "ffmpeg",
            "ffmpeg-rewrite/vendor/ffmpeg-7.0.2-amd64-static/ffmpeg",
            "aurora-hub/dist/ffmpeg",
        ):
            candidates.append(str(base / rel))
    for name in ("aurora-core", "ffmpeg"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    for c in candidates:
        if c and _is_executable(c) and os.path.abspath(c) not in skip:
            return os.path.abspath(c)
    raise LensError(
        "no FFmpeg-compatible engine found. Pass --engine /path/to/aurora-core "
        "or set AURORA_FFMPEG."
    )


def resolve_measure_engine(primary: str, metric: str, explicit: Optional[str] = None) -> str:
    """Pick an engine that can actually compute `metric`.

    The source-built Aurora engine may have x264 but no libvmaf. The release also
    bundles a VMAF-capable static FFmpeg; use it for measurement without
    changing the encode engine.
    """
    filt = {"vmaf": "libvmaf", "ssim": "ssim", "psnr": "psnr"}[metric]
    explicit = explicit or os.environ.get("AURORA_MEASURE_ENGINE")
    chosen = find_engine(explicit) if explicit else primary
    if filt in engine_capabilities(chosen)["filters"]:
        return chosen
    if explicit:
        raise LensError(f"measure engine has no '{filt}' filter: {chosen}")
    # There may be several engine binaries (e.g. core-edge and a VMAF-capable
    # measure companion). Walk the candidate list instead of trusting the first.
    skip = {os.path.abspath(primary), os.path.abspath(chosen)}
    while True:
        try:
            alt = find_engine(None, exclude=skip)
        except LensError:
            break
        if filt in engine_capabilities(alt)["filters"]:
            return alt
        skip.add(os.path.abspath(alt))
    raise LensError(
        f"no '{filt}' filter in the engine or bundled fallback. Use --metric ssim "
        "or point --measure-engine at a libvmaf-enabled build."
    )


def find_probe(engine: str, explicit: Optional[str] = None) -> str:
    candidates: List[str] = []
    if explicit:
        candidates.append(explicit)
    env = os.environ.get("AURORA_FFPROBE")
    if env:
        candidates.append(env)
    env = os.environ.get("AURORA_PROBE")
    if env:
        candidates.append(env)
    d = Path(engine).resolve().parent
    for name in ("ffprobe", "aurora-probe", "ffprobe-static"):
        candidates.append(str(d / name))
        found = shutil.which(name)
        if found:
            candidates.append(found)
    for c in candidates:
        if c and _is_executable(c):
            return os.path.abspath(c)
    raise LensError(
        "no ffprobe-compatible binary found next to the engine. Pass --ffprobe."
    )


def run(cmd: Sequence[str], timeout: Optional[float] = None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            list(cmd),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise LensError(f"command timed out after {timeout}s: {' '.join(cmd[:4])} ...") from exc
    except OSError as exc:
        raise LensError(f"could not run {cmd[0]}: {exc}") from exc


def ff_error(proc: subprocess.CompletedProcess, context: str) -> str:
    tail = (proc.stderr or b"").decode("utf-8", "replace").strip().splitlines()
    tail = tail[-6:]
    return f"{context} failed (exit {proc.returncode})" + (
        "\n  " + "\n  ".join(tail) if tail else ""
    )


# ---------------------------------------------------------------------------
# probing
# ---------------------------------------------------------------------------

@dataclass
class MediaInfo:
    path: str
    duration: float
    size_bytes: int
    bitrate_kbps: Optional[float]
    width: int
    height: int
    fps: float
    codec: str
    pix_fmt: str
    audio_codec: Optional[str]
    audio_channels: Optional[int]
    audio_rate: Optional[int]
    has_video: bool

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["duration_hms"] = fmt_duration(self.duration)
        d["filesize_human"] = fmt_bytes(self.size_bytes)
        return d


def probe(probe_bin: str, path: str) -> MediaInfo:
    if not os.path.exists(path):
        raise LensError(f"input not found: {path}")
    cmd = [
        probe_bin,
        "-v", "error",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        path,
    ]
    proc = run(cmd, timeout=60)
    if proc.returncode != 0:
        raise ff_error(proc, f"probing {path}")
    try:
        data = json.loads(proc.stdout.decode("utf-8", "replace"))
    except json.JSONDecodeError as exc:
        raise LensError(f"could not parse ffprobe output for {path}: {exc}") from exc

    fmt = data.get("format", {}) or {}
    streams = data.get("streams", []) or []
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if video is None:
        raise LensError(f"{path} has no video stream")

    def _float(value: Any, default: Optional[float] = None) -> Optional[float]:
        try:
            return float(value)
        except (TypeError, ValueError):
            return default

    fps = 0.0
    rate = video.get("avg_frame_rate") or video.get("r_frame_rate") or "0/1"
    try:
        num, den = rate.split("/")
        fps = float(num) / float(den) if float(den) else 0.0
    except (ValueError, ZeroDivisionError):
        fps = _float(video.get("r_frame_rate"), 0.0) or 0.0

    duration = _float(fmt.get("duration")) or _float(video.get("duration")) or 0.0
    size_bytes = int(_float(fmt.get("size"), 0) or 0)
    if not size_bytes:
        try:
            size_bytes = os.path.getsize(path)
        except OSError:
            size_bytes = 0
    bitrate = _float(fmt.get("bit_rate"))
    if bitrate:
        bitrate = bitrate / 1000.0

    return MediaInfo(
        path=path,
        duration=duration,
        size_bytes=size_bytes,
        bitrate_kbps=bitrate,
        width=int(_float(video.get("width"), 0) or 0),
        height=int(_float(video.get("height"), 0) or 0),
        fps=fps,
        codec=str(video.get("codec_name") or "?"),
        pix_fmt=str(video.get("pix_fmt") or "?"),
        audio_codec=(audio or {}).get("codec_name"),
        audio_channels=int(_float((audio or {}).get("channels"), 0) or 0) or None,
        audio_rate=int(_float((audio or {}).get("sample_rate"), 0) or 0) or None,
        has_video=True,
    )


# ---------------------------------------------------------------------------
# quality metrics
# ---------------------------------------------------------------------------

@dataclass
class MetricResult:
    mean: float
    p5: float
    minimum: float
    harmonic: float
    frames: int
    metric: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _parse_vmaf_json(path: str) -> List[float]:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        raise LensError(f"could not read VMAF log: {exc}") from exc
    values: List[float] = []
    for frame in data.get("frames", []):
        v = (frame.get("metrics") or {}).get("vmaf")
        if v is None:
            continue
        try:
            v = float(v)
        except (TypeError, ValueError):
            continue
        if math.isfinite(v):
            values.append(v)
    return values


def _summarize(values: List[float], metric: str) -> MetricResult:
    if not values:
        raise LensError(f"no frames measured for {metric}")
    n = len(values)
    mean = sum(values) / n
    harmonic = n / sum(1.0 / max(v, 0.01) for v in values)
    ordered = sorted(values)
    p5 = ordered[max(0, int(round(0.05 * (n - 1))))]
    return MetricResult(
        mean=round(mean, 4),
        p5=round(p5, 4),
        minimum=round(ordered[0], 4),
        harmonic=round(harmonic, 4),
        frames=n,
        metric=metric,
    )


def measure(
    engine: str,
    source: str,
    distorted: str,
    start: float,
    duration: float,
    metric: str,
    measure_height: int,
    workdir: str,
    tag: str,
    threads: int = 2,
) -> MetricResult:
    """Measure quality of `distorted` vs `source` over a segment."""
    scale = f"scale=-2:{measure_height}:flags=bicubic"
    if metric == "vmaf":
        log_path = os.path.join(workdir, f"vmaf_{tag}.json")
        lavfi = (
            f"[0:v]{scale},setpts=PTS-STARTPTS[dist];"
            f"[1:v]{scale},setpts=PTS-STARTPTS[ref];"
            f"[dist][ref]libvmaf=log_fmt=json:log_path={log_path}:"
            f"n_threads={threads}:shortest=1"
        )
        # distorted is already the segment; only the source needs seeking.
        # libvmaf convention: first input distorted, second reference.
        cmd = [
            engine, "-hide_banner", "-loglevel", "error",
            "-i", distorted,
            "-ss", f"{start:.3f}", "-t", f"{duration:.3f}", "-i", source,
            "-lavfi", lavfi, "-f", "null", "-",
        ]
        proc = run(cmd)
        if proc.returncode != 0:
            raise ff_error(proc, "VMAF measurement")
        return _summarize(_parse_vmaf_json(log_path), "vmaf")

    if metric in ("ssim", "psnr"):
        stats_path = os.path.join(workdir, f"{metric}_{tag}.log")
        filter_expr = f"{metric}=stats_file={stats_path}"
        lavfi = (
            f"[0:v]{scale},setpts=PTS-STARTPTS[dist];"
            f"[1:v]{scale},setpts=PTS-STARTPTS[ref];"
            f"[dist][ref]{filter_expr}"
        )
        cmd = [
            engine, "-hide_banner", "-loglevel", "info",
            "-i", distorted,
            "-ss", f"{start:.3f}", "-t", f"{duration:.3f}", "-i", source,
            "-lavfi", lavfi, "-f", "null", "-",
        ]
        proc = run(cmd)
        if proc.returncode != 0:
            raise ff_error(proc, f"{metric.upper()} measurement")
        stderr = (proc.stderr or b"").decode("utf-8", "replace")
        if metric == "ssim":
            matches = re.findall(r"All:([0-9.]+)", stderr)
            if not matches:
                raise LensError("could not parse SSIM result")
            return _summarize([float(matches[-1])], "ssim")
        matches = re.findall(r"average:([0-9.]+|inf)", stderr)
        if not matches:
            raise LensError("could not parse PSNR result")
        val = matches[-1]
        # PSNR is dB; map to a 0-100-ish scale only for display comparisons
        score = 100.0 if val == "inf" else clamp(float(val), 0, 100)
        return _summarize([score], "psnr")

    raise LensError(f"unsupported metric: {metric}")


# ---------------------------------------------------------------------------
# analysis
# ---------------------------------------------------------------------------

@dataclass
class Point:
    height: int
    crf: float
    bitrate_kbps: float
    quality: float
    p5: float
    frames: int
    encoded_bytes: int
    segment_seconds: float

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["bitrate_human"] = fmt_kbps(self.bitrate_kbps)
        d["quality"] = round(self.quality, 2)
        d["p5"] = round(self.p5, 2)
        return d


@dataclass
class Sample:
    start: float
    duration: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def pick_samples(duration: float, count: int, seg: float) -> List[Sample]:
    if duration <= 0:
        raise LensError("input has no duration")
    seg = min(seg, duration)
    if count <= 1 or duration <= seg * 1.5:
        return [Sample(round(max(0.0, (duration - seg) / 2.0), 3), round(seg, 3))]
    margin = min(seg, duration * 0.05)
    span = max(0.0, duration - 2 * margin - seg)
    starts = [margin + span * i / (count - 1) for i in range(count)]
    return [Sample(round(s, 3), round(seg, 3)) for s in starts]


def engine_capabilities(engine: str) -> Dict[str, set]:
    """Return encoder and filter names advertised by the engine."""
    caps: Dict[str, set] = {"encoders": set(), "filters": set()}
    for key, flag in (("encoders", "-encoders"), ("filters", "-filters")):
        proc = run([engine, "-hide_banner", flag], timeout=30)
        text = (proc.stdout or b"").decode("utf-8", "replace")
        names = set()
        for line in text.splitlines():
            m = re.match(r"^\s*[A-Z.]{2,6}\s+(\S+)\s", line)
            if m and not m.group(1).startswith("="):
                names.add(m.group(1))
        caps[key] = names
    return caps


def trial_encode(
    engine: str,
    source: str,
    sample: Sample,
    height: int,
    crf: float,
    preset: str,
    workdir: str,
    tag: str,
    threads: int,
    encoder: str = "libx264",
) -> Tuple[str, int]:
    out = os.path.join(workdir, f"trial_{tag}.mp4")
    vf = f"scale=-2:{height}:flags=lanczos"
    cmd = [
        engine, "-hide_banner", "-loglevel", "error",
        "-ss", f"{sample.start:.3f}", "-t", f"{sample.duration:.3f}", "-i", source,
        "-map", "0:v:0", "-an", "-sn", "-dn",
        "-vf", vf,
        "-c:v", encoder, "-preset", preset, "-crf", f"{crf:g}",
        "-pix_fmt", "yuv420p", "-threads", str(threads),
        "-movflags", "+faststart", "-y", out,
    ]
    t0 = time.time()
    proc = run(cmd)
    if proc.returncode != 0:
        raise ff_error(proc, f"trial encode {height}p CRF {crf:g}")
    try:
        size = os.path.getsize(out)
    except OSError:
        size = 0
    elapsed = time.time() - t0
    log(dim(f"      encoded {height}p crf={crf:g} in {elapsed:.1f}s -> {fmt_bytes(size)}"), quiet=False)
    return out, size


def _interp(x: float, xs: Sequence[float], ys: Sequence[float]) -> float:
    """Piecewise-linear interpolation with clamped ends."""
    if not xs:
        return 0.0
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    for i in range(1, len(xs)):
        if x <= xs[i]:
            x0, x1 = xs[i - 1], xs[i]
            y0, y1 = ys[i - 1], ys[i]
            if x1 == x0:
                return y1
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return ys[-1]


def _points_for(points: Sequence[Point], height: int) -> List[Point]:
    pts = sorted((p for p in points if p.height == height), key=lambda p: p.crf)
    return pts


def refine_recommendation(points: Sequence[Point], target: float) -> Optional[Dict[str, Any]]:
    """Pick the lowest-bitrate point meeting `target`, then interpolate CRF."""
    if not points:
        return None
    feasible = [p for p in points if p.quality >= target]
    if not feasible:
        best = max(points, key=lambda p: p.quality)
        return {
            "height": best.height,
            "crf": float(round(best.crf)),
            "estimated_bitrate_kbps": round(best.bitrate_kbps, 1),
            "estimated_quality": round(best.quality, 2),
            "meets_target": False,
            "note": f"target {target:g} not reached; showing best measured point",
        }

    # lowest bitrate that meets target
    best = min(feasible, key=lambda p: (p.bitrate_kbps, -p.height))
    # prefer a higher resolution within 3% bitrate (perceptually usually better)
    for p in sorted(feasible, key=lambda p: p.height):
        if p.height > best.height and p.bitrate_kbps <= best.bitrate_kbps * 1.03:
            best = p

    pts = _points_for(points, best.height)
    crf = float(best.crf)
    quality = best.quality
    bitrate = best.bitrate_kbps
    # interpolate between the two neighboring CRFs bracketing the target
    for i in range(1, len(pts)):
        a, b = pts[i - 1], pts[i]
        if a.quality >= target >= b.quality and a.quality != b.quality:
            t = (a.quality - target) / (a.quality - b.quality)
            crf = a.crf + (b.crf - a.crf) * t
            quality = target
            bitrate = math.exp(
                math.log(max(a.bitrate_kbps, 1e-6))
                + (math.log(max(b.bitrate_kbps, 1e-6)) - math.log(max(a.bitrate_kbps, 1e-6))) * t
            )
            break

    return {
        "height": best.height,
        "crf": round(crf, 1),
        "estimated_bitrate_kbps": round(bitrate, 1),
        "estimated_quality": round(quality, 2),
        "meets_target": True,
    }


def refine_at_height(points: Sequence[Point], height: int, target: float) -> Optional[Dict[str, Any]]:
    """Best CRF at a fixed resolution for a quality target."""
    pts = _points_for(points, height)
    if not pts:
        return None
    feasible = [p for p in pts if p.quality >= target]
    if feasible:
        best = min(feasible, key=lambda p: p.bitrate_kbps)
    else:
        best = max(pts, key=lambda p: p.quality)
    crf = float(best.crf)
    quality = best.quality
    bitrate = best.bitrate_kbps
    for i in range(1, len(pts)):
        a, b = pts[i - 1], pts[i]
        if a.quality >= target >= b.quality and a.quality != b.quality:
            t = (a.quality - target) / (a.quality - b.quality)
            crf = a.crf + (b.crf - a.crf) * t
            quality = target
            bitrate = math.exp(
                math.log(max(a.bitrate_kbps, 1e-6))
                + (math.log(max(b.bitrate_kbps, 1e-6)) - math.log(max(a.bitrate_kbps, 1e-6))) * t
            )
            break
    return {
        "height": height,
        "crf": round(crf, 1),
        "estimated_bitrate_kbps": round(bitrate, 1),
        "estimated_quality": round(quality, 2),
        "meets_target": bool(feasible),
    }


def build_ladder(
    points: Sequence[Point], heights: Sequence[int], targets: Sequence[float]
) -> List[Dict[str, Any]]:
    """Pair the highest quality target with the highest resolution, etc.

    A ladder rung is (resolution, quality target). Keeping resolutions distinct
    is what makes a ladder useful for ABR; picking the global cheapest point per
    target would collapse every rung to the smallest resolution.
    """
    rungs: List[Dict[str, Any]] = []
    usable = sorted(set(heights), reverse=True)
    ordered_targets = sorted(set(targets), reverse=True)
    for height, target in zip(usable, ordered_targets):
        r = refine_at_height(points, height, target)
        if not r:
            continue
        r["target"] = target
        rungs.append(r)
    return rungs


def recommendation_command(
    src: str, height: int, source_height: int, crf: float, preset: str,
    audio: Optional[str], encoder: str = "libx264",
) -> str:
    args = ["aurora-core", "-i", shlex.quote(src)]
    if height != source_height:
        args += ["-vf", shlex.quote(f"scale=-2:{height}:flags=lanczos")]
    args += ["-c:v", encoder, "-preset", preset, "-crf", f"{crf:g}"]
    if audio:
        args += ["-c:a", "aac", "-b:a", "160k"]
    else:
        args += ["-an"]
    stem = Path(src).with_suffix("")
    args += [shlex.quote(f"{stem}.aurora.mp4")]
    return " ".join(args)


def build_analysis(
    engine: str,
    probe_bin: str,
    source: str,
    source_info: MediaInfo,
    heights: Sequence[int],
    crfs: Sequence[float],
    samples: Sequence[Sample],
    metric: str,
    trial_preset: str,
    measure_height: int,
    jobs: int,
    workdir: str,
    quiet: bool,
    encoder: str = "libx264",
    measure_engine: Optional[str] = None,
) -> Dict[str, Any]:
    os.makedirs(workdir, exist_ok=True)
    measure_engine = measure_engine or engine
    cpu_threads = max(1, min(4, (os.cpu_count() or 2)))
    per_encode_threads = max(1, cpu_threads // max(1, jobs))

    tasks = []
    for height in heights:
        if height > source_info.height:
            continue
        for crf in crfs:
            for si, sample in enumerate(samples):
                tag = f"h{height}_c{str(crf).replace('.', 'p')}_s{si}"
                tasks.append((height, crf, sample, tag))

    total = len(tasks)
    log(bold(f"  Trials  ") + f"{total} encodes ({len(heights)} resolutions x {len(crfs)} CRFs x {len(samples)} segments)")

    results: Dict[Tuple[int, float, int], Tuple[List[MetricResult], int, float]] = {}
    done = 0
    t_start = time.time()

    def work(task):
        height, crf, sample, tag = task
        encoded, size = trial_encode(
            engine, source, sample, height, crf, trial_preset, workdir, tag,
            per_encode_threads, encoder,
        )
        m = measure(
            measure_engine, source, encoded, sample.start, sample.duration, metric,
            measure_height, workdir, tag, threads=per_encode_threads,
        )
        return task, m, size

    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
            futures = [pool.submit(work, t) for t in tasks]
            for fut in concurrent.futures.as_completed(futures):
                task, m, size = fut.result()
                _, crf, sample, _ = task
                key = (task[0], float(task[1]), samples.index(sample))
                results[key] = ([m], size, sample.duration)
                done += 1
                if not quiet:
                    elapsed = max(0.001, time.time() - t_start)
                    eta = (total - done) / (done / elapsed) if done else 0
                    print(
                        f"\r  Progress {done}/{total}  {100*done/total:5.1f}%  "
                        f"elapsed {fmt_duration(elapsed)}  eta {fmt_duration(eta)}   ",
                        end="", file=sys.stderr, flush=True,
                    )
    except KeyboardInterrupt:
        print("", file=sys.stderr)
        raise
    if not quiet:
        print("", file=sys.stderr)

    # aggregate per (height, crf)
    points: List[Point] = []
    for height in heights:
        if height > source_info.height:
            continue
        for crf in crfs:
            seg_metrics: List[MetricResult] = []
            bytes_total = 0
            seconds_total = 0.0
            for si, sample in enumerate(samples):
                key = (height, float(crf), si)
                if key not in results:
                    continue
                metrics, size, dur = results[key]
                seg_metrics.extend(metrics)
                bytes_total += size
                seconds_total += dur
            if not seg_metrics or seconds_total <= 0:
                continue
            frames = sum(m.frames for m in seg_metrics)
            if metric == "vmaf":
                q = sum(m.mean * m.frames for m in seg_metrics) / max(1, frames)
                p5 = min(m.p5 for m in seg_metrics)
            else:
                q = sum(m.mean for m in seg_metrics) / len(seg_metrics)
                p5 = min(m.p5 for m in seg_metrics)
            bitrate = (bytes_total * 8.0 / seconds_total) / 1000.0
            points.append(
                Point(
                    height=height,
                    crf=float(crf),
                    bitrate_kbps=round(bitrate, 2),
                    quality=round(q, 3),
                    p5=round(p5, 3),
                    frames=frames,
                    encoded_bytes=bytes_total,
                    segment_seconds=round(seconds_total, 3),
                )
            )

    points.sort(key=lambda p: (p.height, p.crf))
    return {"points": points}


# ---------------------------------------------------------------------------
# doctor
# ---------------------------------------------------------------------------

def doctor(engine: Optional[str], probe_bin: Optional[str],
           measure_engine: Optional[str] = None) -> Dict[str, Any]:
    report: Dict[str, Any] = {
        "product": PRODUCT,
        "version": VERSION,
        "python": sys.version.split()[0],
        "ffmpeg": None,
        "ffprobe": None,
        "checks": [],
    }

    def add(name: str, ok: bool, detail: str) -> None:
        report["checks"].append({"name": name, "ok": bool(ok), "detail": detail})

    try:
        eng = find_engine(engine)
        report["ffmpeg"] = eng
        proc = run([eng, "-hide_banner", "-version"], timeout=20)
        text = (proc.stdout or b"").decode("utf-8", "replace")
        first = text.splitlines()[0] if text else "unknown"
        add("engine", proc.returncode == 0, first)
        cfg = next((ln for ln in text.splitlines() if ln.startswith("configuration:")), "")
        report["engine_config"] = cfg
        caps = engine_capabilities(eng)
        report["capabilities"] = {
            "encoders": sorted(x for x in caps["encoders"] if x in ("libx264", "libx265", "libvpx-vp9", "libaom-av1", "mpeg4", "ffv1")),
            "filters": sorted(x for x in caps["filters"] if x in ("libvmaf", "ssim", "psnr")),
        }
        add("libvmaf", "libvmaf" in caps["filters"], "VMAF quality model")
        if "libvmaf" not in caps["filters"]:
            # analyze() transparently falls back to another engine for VMAF;
            # report that so "ready: no" doesn't contradict a working analyze.
            try:
                alt = resolve_measure_engine(eng, "vmaf", measure_engine)
                report["measure_engine"] = alt
                report["checks"] = [c for c in report["checks"] if c["name"] != "libvmaf"]
                add("libvmaf", True, f"via fallback engine {alt}")
            except LensError:
                pass
        add("ssim", "ssim" in caps["filters"], "SSIM quality metric")
        add("psnr", "psnr" in caps["filters"], "PSNR quality metric")
        add("libx264", "libx264" in caps["encoders"], "H.264 encoder")
        add("libx265", "libx265" in caps["encoders"], "H.265 encoder")
    except LensError as exc:
        add("engine", False, str(exc))

    try:
        pb = find_probe(eng if report.get("ffmpeg") else "ffmpeg", probe_bin)
        report["ffprobe"] = pb
        proc = run([pb, "-hide_banner", "-version"], timeout=20)
        out = (proc.stdout or b"").decode("utf-8", "replace").strip()
        err = (proc.stderr or b"").decode("utf-8", "replace").strip()
        line = (out or err).splitlines()[0] if (out or err) else ""
        detail = line or f"exit {proc.returncode} with no output"
        add("probe", proc.returncode == 0 and bool(out), detail)
    except (LensError, UnboundLocalError) as exc:
        add("probe", False, str(exc))

    add("cpu", True, f"{os.cpu_count() or '?'} logical cores")
    add("disk", True, f"{fmt_bytes(shutil.disk_usage(os.getcwd()).free)} free in cwd")
    report["ready"] = all(c["ok"] for c in report["checks"])
    return report


# ---------------------------------------------------------------------------
# rendering
# ---------------------------------------------------------------------------

def render_analysis(report: Dict[str, Any], show_points: bool = True) -> str:
    src = report["source"]
    out: List[str] = []
    out.append("")
    out.append(bold(cyan(f"  {PRODUCT} {VERSION}")) + dim(f"  ·  {TAGLINE}"))
    out.append("")
    out.append(f"  {bold('Source')}   {src['path']}")
    out.append(
        f"           {src['width']}x{src['height']}  {src['fps']:.3g} fps  "
        f"{src['codec']}  {fmt_duration(src['duration'])}  "
        f"{fmt_bytes(src['size_bytes'])}  {fmt_kbps(src['bitrate_kbps'])}"
    )
    settings = report["settings"]
    out.append(
        f"  {bold('Method')}   {settings['metric'].upper()} on {settings['samples']}x"
        f"{settings['sample_seconds']:g}s segments, measured at "
        f"{settings['measure_height']}p, trial preset {settings['trial_preset']}"
    )
    out.append("")

    if show_points:
        out.append(f"  {bold('Measured R-D points')}")
        out.append(dim("    height   CRF   bitrate      quality   p5"))
        for p in report["points"]:
            out.append(
                f"    {p['height']:>5}p  {p['crf']:>5g}  {fmt_kbps(p['bitrate_kbps']):>10}  "
                f"{p['quality']:>8.2f}  {p['p5']:>5.1f}"
            )
        out.append("")

    rec = report.get("recommendation")
    if rec:
        out.append(f"  {bold(green('Recommended'))}")
        if rec.get("meets_target", True):
            crf_s = f"{rec['crf']:g}"
            target_s = f"{settings['target_vmaf']:g}"
            out.append(
                f"    {green(str(rec['height']) + 'p')}  CRF {green(crf_s)}  "
                f"~{fmt_kbps(rec['estimated_bitrate_kbps'])}  "
                f"VMAF {rec['estimated_quality']:.1f}  (target {target_s})"
            )
        else:
            out.append(
                f"    {yellow('best effort')}  {rec['height']}p  CRF {rec['crf']:g}  "
                f"~{fmt_kbps(rec['estimated_bitrate_kbps'])}  quality {rec['estimated_quality']:.1f}"
            )
            if rec.get("note"):
                out.append(f"    {yellow(rec['note'])}")
        est_mb = rec["estimated_bitrate_kbps"] * src["duration"] / 8.0 / 1000.0
        out.append(dim(f"    estimated output: {est_mb:.1f} MB for {fmt_duration(src['duration'])}"))
        out.append("")
        out.append(f"  {bold('Run it')}")
        out.append(f"    {cyan(rec['command'])}")
        if report.get("native_alternative"):
            n = report["native_alternative"]
            out.append("")
            out.append(
                f"  {bold('Native alternative')}  {n['height']}p  CRF {n['crf']:g}  "
                f"~{fmt_kbps(n['estimated_bitrate_kbps'])}  VMAF {n['estimated_quality']:.1f}"
            )
            out.append(f"    {dim(n['command'])}")
        out.append("")

    ladder = report.get("ladder") or []
    if ladder:
        out.append(f"  {bold('ABR ladder')}")
        out.append(dim("    rung   resolution   target   CRF   bitrate      quality"))
        for i, rung in enumerate(ladder, 1):
            out.append(
                f"    {i:<5}  {rung['height']:>5}p      {rung.get('target', 0):>5g}  {rung['crf']:>4g}  "
                f"{fmt_kbps(rung['bitrate_kbps']):>10}  {rung['quality']:.1f}"
            )
        out.append("")
    return "\n".join(out)


def render_compare(report: Dict[str, Any]) -> str:
    a, b = report["reference"], report["distorted"]
    out = ["", bold(cyan(f"  {PRODUCT} {VERSION}")) + dim("  ·  compare"), ""]
    out.append(f"  {'':14}{'reference':>28}  {'distorted':>28}")
    for label, key in (
        ("file", "path"), ("resolution", "resolution"), ("bitrate", "bitrate"),
        ("size", "size"),
    ):
        av = a.get(key)
        bv = b.get(key)
        out.append(f"  {label:<14}{str(av):>28}  {str(bv):>28}")
    out.append("")
    out.append(f"  {bold('Quality')}")
    for name, val in report["metrics"].items():
        out.append(f"    {name.upper():<8} {val['mean']:>10.2f}   p5 {val['p5']:.2f}   frames {val['frames']}")
    bd = report.get("bitrate_delta_pct")
    if bd is not None:
        color = green if bd < 0 else yellow
        out.append(f"    bitrate delta: {color(f'{bd:+.1f}%')} vs reference")
    out.append("")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# commands
# ---------------------------------------------------------------------------

def cmd_probe(args: argparse.Namespace) -> int:
    engine = find_engine(args.engine)
    probe_bin = find_probe(engine, args.ffprobe)
    info = probe(probe_bin, args.input)
    if args.format == "json":
        print(json.dumps(info.to_dict(), indent=2))
    else:
        d = info.to_dict()
        print(f"{bold(cyan(info.path))}")
        print(f"  {d['width']}x{d['height']} @ {d['fps']:.3g} fps, {d['codec']} ({d['pix_fmt']})")
        print(f"  duration {d['duration_hms']}  size {d['filesize_human']}  bitrate {fmt_kbps(info.bitrate_kbps)}")
        if info.audio_codec:
            print(f"  audio {info.audio_codec} {info.audio_channels}ch {info.audio_rate} Hz")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    report = doctor(args.engine, args.ffprobe, args.measure_engine)
    if args.format == "json":
        print(json.dumps(report, indent=2))
        return 0 if report.get("ready") else 1
    print(bold(cyan(f"  {PRODUCT} {VERSION} doctor")))
    for check in report["checks"]:
        mark = green("OK  ") if check["ok"] else red("FAIL")
        print(f"  [{mark}] {check['name']:<9} {check['detail']}")
    print("")
    print(f"  ready: {green('yes') if report.get('ready') else red('no')}")
    return 0 if report.get("ready") else 1


def _auto_heights(source_h: int, requested: Optional[Sequence[int]]) -> List[int]:
    if requested:
        heights = [even_height(h, source_h) for h in requested]
    else:
        heights = [even_height(source_h, source_h)]
        if source_h > 720:
            heights.append(720)
        elif source_h > 480:
            heights.append(even_height(480, source_h))
    # unique, descending
    return sorted({h for h in heights if 144 <= h <= source_h}, reverse=True)


def cmd_analyze(args: argparse.Namespace) -> int:
    t0 = time.time()
    engine = find_engine(args.engine)
    probe_bin = find_probe(engine, args.ffprobe)
    info = probe(probe_bin, args.input)
    if info.duration <= 0:
        raise LensError("input duration is zero; cannot sample")
    if not info.height:
        raise LensError("could not determine input height")

    caps = engine_capabilities(engine)
    if args.encoder not in caps["encoders"]:
        good = [x for x in ("libx264", "libx265") if x in caps["encoders"]]
        hint = f"Available here: {', '.join(good)}. " if good else (
            "This engine has no H.264/H.265 encoder; point --engine at a "
            "codec-complete build. "
        )
        raise LensError(f"engine has no '{args.encoder}' encoder. {hint}")
    metric_filter = {"vmaf": "libvmaf", "ssim": "ssim", "psnr": "psnr"}[args.metric]
    if metric_filter not in caps["filters"]:
        measure_engine = resolve_measure_engine(engine, args.metric, args.measure_engine)
    else:
        measure_engine = engine

    heights = _auto_heights(info.height, args.resolutions)
    if not heights:
        raise LensError("no valid trial resolutions")
    crfs = sorted(set(args.crfs))
    if len(crfs) < 2:
        raise LensError("need at least two CRF values for a curve")
    samples = pick_samples(info.duration, args.samples, args.sample_duration)
    measure_h = min(args.measure_height or info.height, info.height)
    measure_h = max(144, measure_h // 2 * 2)

    workdir = args.workdir or tempfile.mkdtemp(prefix="aurora-lens-")
    os.makedirs(workdir, exist_ok=True)
    log(bold(f"\n  {PRODUCT} {VERSION}") + dim(f"  ·  {TAGLINE}"))
    log(f"  engine   {engine}")
    if measure_engine != engine:
        log(f"  measure  {measure_engine} (metric engine)")
    log(f"  source   {info.width}x{info.height}, {fmt_duration(info.duration)}")
    log(f"  samples  {', '.join(f'{s.start:g}s+{s.duration:g}s' for s in samples)}")
    log(f"  grid     {', '.join(str(h) + 'p' for h in heights)} x CRF {', '.join(f'{c:g}' for c in crfs)}")

    result = build_analysis(
        engine=engine,
        probe_bin=probe_bin,
        source=args.input,
        source_info=info,
        heights=heights,
        crfs=crfs,
        samples=samples,
        metric=args.metric,
        trial_preset=args.trial_preset,
        measure_height=measure_h,
        jobs=max(1, args.jobs),
        workdir=workdir,
        quiet=args.quiet,
        encoder=args.encoder,
        measure_engine=measure_engine,
    )
    points: List[Point] = result["points"]
    if not points:
        raise LensError("no successful trial encodes")

    target = args.target
    rec_points = points
    if args.no_downscale:
        rec_points = [p for p in points if p.height == info.height]
    rec = refine_recommendation(rec_points, target)
    if rec is None:
        raise LensError("could not derive a recommendation")
    rec["command"] = recommendation_command(
        args.input, rec["height"], info.height, rec["crf"], args.final_preset,
        info.audio_codec, args.encoder,
    )

    native_alt = None
    if rec["height"] < info.height:
        native_alt = refine_at_height(points, info.height, target)
        if native_alt:
            native_alt["command"] = recommendation_command(
                args.input, native_alt["height"], info.height, native_alt["crf"],
                args.final_preset, info.audio_codec, args.encoder,
            )

    ladder: List[Dict[str, Any]] = []
    if args.ladder:
        for r in build_ladder(rec_points, heights, args.ladder):
            ladder.append({
                "height": r["height"],
                "crf": r["crf"],
                "bitrate_kbps": r["estimated_bitrate_kbps"],
                "quality": r["estimated_quality"],
                "target": r["target"],
                "meets_target": r.get("meets_target", True),
            })

    report = {
        "tool": "aurora-lens",
        "version": VERSION,
        "product": PRODUCT,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "engine": {"path": engine, "probe": probe_bin, "measure": measure_engine},
        "source": info.to_dict(),
        "settings": {
            "target_vmaf": target,
            "metric": args.metric,
            "samples": len(samples),
            "sample_seconds": samples[0].duration,
            "measure_height": measure_h,
            "trial_preset": args.trial_preset,
            "final_preset": args.final_preset,
            "encoder": args.encoder,
            "no_downscale": args.no_downscale,
            "resolutions": heights,
            "crfs": crfs,
            "jobs": args.jobs,
        },
        "points": [p.to_dict() for p in points],
        "recommendation": rec,
        "native_alternative": native_alt,
        "ladder": ladder,
        "elapsed_seconds": round(time.time() - t0, 1),
        "workdir": workdir,
        "attribution": "Encoding and VMAF provided by FFmpeg (https://ffmpeg.org). "
                       "Aurora Lens is an independent front-end.",
    }

    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2)
            fh.write("\n")
        log(dim(f"  report written to {args.json}"))

    if args.format == "json":
        print(json.dumps(report, indent=2))
    else:
        print(render_analysis(report, show_points=not args.quiet))
        print(dim(f"  {len(points)} points in {fmt_duration(time.time() - t0)} · workdir {workdir}"))
        print("")
    if not args.keep:
        shutil.rmtree(workdir, ignore_errors=True)
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    engine = find_engine(args.engine)
    probe_bin = find_probe(engine, args.ffprobe)
    a = probe(probe_bin, args.reference)
    b = probe(probe_bin, args.distorted)
    duration = min(a.duration, b.duration)
    if args.max_duration:
        duration = min(duration, args.max_duration)
    if duration <= 0:
        raise LensError("inputs have no usable duration")
    measure_h = min(args.measure_height or min(a.height, b.height), min(a.height, b.height))
    measure_h = max(144, measure_h // 2 * 2)
    workdir = tempfile.mkdtemp(prefix="aurora-lens-compare-")
    measure_engine = resolve_measure_engine(engine, args.metric, getattr(args, "measure_engine", None))
    log(f"  measuring {args.metric.upper()} over {fmt_duration(duration)} at {measure_h}p ...")
    m = measure(
        measure_engine, a.path, b.path, 0.0, duration, args.metric, measure_h,
        workdir, "compare", threads=max(1, args.jobs),
    )
    report = {
        "tool": "aurora-lens",
        "version": VERSION,
        "mode": "compare",
        "reference": {
            "path": a.path,
            "resolution": f"{a.width}x{a.height}",
            "bitrate": fmt_kbps(a.bitrate_kbps),
            "size": fmt_bytes(a.size_bytes),
        },
        "distorted": {
            "path": b.path,
            "resolution": f"{b.width}x{b.height}",
            "bitrate": fmt_kbps(b.bitrate_kbps),
            "size": fmt_bytes(b.size_bytes),
        },
        "metrics": {args.metric: m.to_dict()},
        "measure_height": measure_h,
        "duration": duration,
    }
    if a.bitrate_kbps and b.bitrate_kbps:
        report["bitrate_delta_pct"] = round(
            (b.bitrate_kbps - a.bitrate_kbps) / a.bitrate_kbps * 100.0, 2
        )
    shutil.rmtree(workdir, ignore_errors=True)
    if args.format == "json":
        print(json.dumps(report, indent=2))
    else:
        print(render_compare(report))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="aurora-lens",
        description=f"{PRODUCT} {VERSION} — {TAGLINE}. "
                    "Per-title encode optimization powered by FFmpeg.",
    )
    p.add_argument("--version", action="version", version=f"{PRODUCT} {VERSION}")
    sub = p.add_subparsers(dest="command", required=True)

    def engine_args(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--engine", help="path to raw FFmpeg-compatible engine (aurora-core/ffmpeg)")
        sp.add_argument("--ffprobe", help="path to ffprobe-compatible binary")
        sp.add_argument("--format", choices=["text", "json"], default="text")
        sp.add_argument("--json", metavar="PATH", help="write machine-readable report to PATH")

    sp = sub.add_parser("probe", help="inspect a media file")
    sp.add_argument("input")
    engine_args(sp)
    sp.set_defaults(func=cmd_probe)

    sp = sub.add_parser("doctor", help="check engine, codecs and VMAF support")
    engine_args(sp)
    sp.add_argument("--measure-engine", help="engine used for quality measurement")
    sp.set_defaults(func=cmd_doctor)

    sp = sub.add_parser("analyze", help="find the best resolution + CRF for a title")
    sp.add_argument("input")
    engine_args(sp)
    sp.add_argument("--target", type=float, default=93.0,
                    help="target quality (VMAF, default 93; SSIM 0.98; PSNR dB)")
    sp.add_argument("--metric", choices=["vmaf", "ssim", "psnr"], default="vmaf")
    sp.add_argument("--encoder", default="libx264",
                    help="trial encoder: libx264 (default), libx265, ...")
    sp.add_argument("--measure-engine",
                    help="engine used for quality measurement (default: same as --engine)")
    sp.add_argument("--crfs", type=parse_csv_floats, default=[18, 21, 24, 27, 30, 33],
                    help="CRF values to sample (comma separated)")
    sp.add_argument("--resolutions", type=parse_csv_ints, default=None,
                    help="trial heights (comma separated); default auto")
    sp.add_argument("--samples", type=int, default=3, help="number of sample segments")
    sp.add_argument("--sample-duration", type=float, default=2.0, help="seconds per sample")
    sp.add_argument("--measure-height", type=int, default=640,
                    help="height at which quality is measured (default 640)")
    sp.add_argument("--trial-preset", default="veryfast", help="x264 preset for trials")
    sp.add_argument("--final-preset", default="slow", help="x264 preset in emitted command")
    sp.add_argument("--jobs", type=int, default=1, help="parallel trial encodes (default 1)")
    sp.add_argument("--ladder", type=parse_csv_floats, default=None,
                    help="also build an ABR ladder for these quality targets")
    sp.add_argument("--no-downscale", action="store_true",
                    help="recommend only at the source resolution (never downscale)")
    sp.add_argument("--workdir", help="keep trial files in this directory")
    sp.add_argument("--keep", action="store_true", help="keep temporary trial files")
    sp.add_argument("--quiet", action="store_true", help="less progress output")
    sp.set_defaults(func=cmd_analyze)

    sp = sub.add_parser("compare", help="measure quality and bitrate delta between two files")
    sp.add_argument("reference")
    sp.add_argument("distorted")
    engine_args(sp)
    sp.add_argument("--metric", choices=["vmaf", "ssim", "psnr"], default="vmaf")
    sp.add_argument("--measure-height", type=int, default=0, help="0 = smaller input height")
    sp.add_argument("--max-duration", type=float, default=0.0, help="limit comparison seconds")
    sp.add_argument("--jobs", type=int, default=2)
    sp.add_argument("--measure-engine", help="engine used for quality measurement")
    sp.set_defaults(func=cmd_compare)

    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        # defaults used by render_analysis
        if not hasattr(args, "target_vmaf"):
            args.target_vmaf = getattr(args, "target", 0.0)
        return int(args.func(args) or 0)
    except LensError as exc:
        print(red(f"aurora-lens: {exc}"), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())

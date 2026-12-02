#!/usr/bin/env python3
"""Aurora conformance self-test.

Zero dependencies. Runs a matrix of real media operations against an
FFmpeg-compatible engine and (optionally) an `aurora` front-end, then emits a
machine-readable report.

Usage:
    python3 aurora_selftest.py --engine bin/aurora-core [--probe bin/aurora-probe]
                               [--wrapper bin/aurora] [--json report.json]
                               [--keep] [--timeout 120]

Exit code: 0 if every non-skipped check passed, 1 otherwise.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback

RESULTS: list[dict] = []


def run(cmd: list[str], timeout: int = 120, stdin: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        input=stdin.encode() if stdin is not None else None,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
    )


class Ctx:
    def __init__(self, engine: str, probe: str | None, wrapper: str | None, tmp: str,
                 timeout: int, skip_branding: bool = False):
        self.engine = engine
        self.probe = probe
        self.wrapper = wrapper
        self.tmp = tmp
        self.timeout = timeout
        self.skip_branding = skip_branding

    def path(self, name: str) -> str:
        return os.path.join(self.tmp, name)

    def encoders(self) -> set[str]:
        if not hasattr(self, "_encoders"):
            p = run([self.engine, "-hide_banner", "-encoders"], timeout=30)
            names = set()
            for line in p.stdout.decode(errors="replace").splitlines():
                parts = line.split()
                if len(parts) >= 2 and parts[0].startswith("V") or parts and parts[0].startswith("A"):
                    names.add(parts[1])
            self._encoders = names
        return self._encoders

    def has_encoder(self, name: str) -> bool:
        return name in self.encoders()

    def ff(self, *args: str, timeout: int | None = None) -> subprocess.CompletedProcess:
        return run([self.engine, "-hide_banner", "-nostdin", "-y", *args],
                   timeout=timeout or self.timeout)

    def fp(self, *args: str) -> subprocess.CompletedProcess:
        if not self.probe:
            raise RuntimeError("no probe binary supplied")
        return run([self.probe, "-hide_banner", "-v", "error", *args], timeout=self.timeout)

    def probe_json(self, path: str) -> dict:
        p = self.fp("-of", "json", "-show_format", "-show_streams", path)
        if p.returncode != 0:
            raise AssertionError("probe failed: " + p.stderr.decode(errors="replace")[-800:])
        return json.loads(p.stdout.decode())


def check(name: str, fn, ctx: Ctx, requires: str = "engine") -> None:
    if requires == "wrapper" and not ctx.wrapper:
        RESULTS.append({"name": name, "status": "skip", "detail": "no wrapper supplied"})
        return
    t0 = time.time()
    try:
        detail = fn(ctx) or "ok"
        RESULTS.append({"name": name, "status": "pass", "detail": detail,
                        "seconds": round(time.time() - t0, 2)})
    except Exception as e:  # noqa: BLE001 - report everything
        tb = traceback.format_exc(limit=4)
        RESULTS.append({"name": name, "status": "fail", "detail": f"{e}",
                        "trace": tb, "seconds": round(time.time() - t0, 2)})


# ---------------------------------------------------------------------------
# engine tests
# ---------------------------------------------------------------------------

def t_branding(c: Ctx) -> str:
    p = run([c.engine, "-hide_banner", "-version"], timeout=30)
    out = (p.stdout + p.stderr).decode(errors="replace")
    assert p.returncode == 0, "version command failed"
    assert "ffmpeg" in out.lower(), "missing FFmpeg attribution in version output"
    assert "license" in out.lower() or "gpl" in out.lower(), "missing license/attribution line"
    if c.skip_branding:
        return "FFmpeg attribution ok (stock engine allowed)"
    assert "aurora" in out.lower(), "binary is not rebranded (no 'aurora' in version output)"
    return out.splitlines()[0]


def t_help(c: Ctx) -> str:
    p = run([c.engine, "-hide_banner", "-h"], timeout=30)
    out = (p.stdout + p.stderr).decode(errors="replace")
    assert p.returncode == 0, "help failed"
    assert "Usage:" in out or "usage:" in out, "help has no usage section"
    return f"{len(out)} bytes of help"


def t_video_roundtrip(c: Ctx) -> str:
    src = c.path("src_video.mp4")
    dec = c.path("dec_video.mkv")
    p = c.ff("-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25:duration=2",
             "-c:v", "mpeg4", "-q:v", "5", "-pix_fmt", "yuv420p", src)
    assert p.returncode == 0, "encode failed: " + p.stderr.decode(errors="replace")[-500:]
    info = c.probe_json(src)
    vs = [s for s in info["streams"] if s["codec_type"] == "video"]
    assert vs and vs[0]["width"] == 320 and vs[0]["height"] == 240, "bad video stream"
    p = c.ff("-i", src, "-c", "copy", dec)
    assert p.returncode == 0, "remux failed"
    info = c.probe_json(dec)
    assert info["format"]["duration"], "no duration after remux"
    return f"mpeg4 320x240, {float(info['format']['duration']):.2f}s"


def t_audio_roundtrip(c: Ctx) -> str:
    src = c.path("src_audio.m4a")
    wav = c.path("dec_audio.wav")
    p = c.ff("-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=2",
             "-c:a", "aac", "-b:a", "96k", src)
    assert p.returncode == 0, "aac encode failed: " + p.stderr.decode(errors="replace")[-500:]
    info = c.probe_json(src)
    a = [s for s in info["streams"] if s["codec_type"] == "audio"]
    assert a and a[0]["sample_rate"] == "48000", "bad audio stream"
    p = c.ff("-i", src, "-c:a", "pcm_s16le", wav)
    assert p.returncode == 0, "audio decode failed"
    return f"aac {a[0]['sample_rate']}Hz -> pcm"


def t_filters(c: Ctx) -> str:
    src = c.path("src_filter.mp4")
    out = c.path("filtered.mp4")
    p = c.ff("-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30:duration=1",
             "-vf", "scale=320:-2,fps=15,hflip,eq=contrast=1.1",
             "-c:v", "mpeg4", "-q:v", "6", out)
    assert p.returncode == 0, "filter chain failed: " + p.stderr.decode(errors="replace")[-500:]
    info = c.probe_json(out)
    v = [s for s in info["streams"] if s["codec_type"] == "video"][0]
    assert (v["width"], v["height"]) == (320, 180), f"scale wrong: {v['width']}x{v['height']}"
    assert v["r_frame_rate"].startswith("15/"), f"fps wrong: {v['r_frame_rate']}"
    return "scale+fps+hflip+eq -> 320x180@15"


def t_image_pipeline(c: Ctx) -> str:
    still = c.path("still.bmp")
    p = c.ff("-f", "lavfi", "-i", "testsrc2=size=200x120:duration=1", "-frames:v", "1", still)
    assert p.returncode == 0, "still encode failed: " + p.stderr.decode(errors="replace")[-400:]
    if c.has_encoder("mjpeg"):
        out, codec = c.path("still.jpg"), ["-c:v", "mjpeg", "-q:v", "3"]
    elif c.has_encoder("png"):
        out, codec = c.path("still.png"), ["-c:v", "png"]
    else:
        out, codec = c.path("still_small.bmp"), ["-c:v", "bmp"]
    p = c.ff("-i", still, "-vf", "scale=100:-2", *codec, out)
    assert p.returncode == 0, "image transcode failed: " + p.stderr.decode(errors="replace")[-400:]
    info = c.probe_json(out)
    v = [s for s in info["streams"] if s["codec_type"] == "video"][0]
    assert (v["width"], v["height"]) == (100, 60), "image scale wrong"
    return f"bmp -> scaled {v.get('codec_name', 'image')}"


def t_gif(c: Ctx) -> str:
    gif = c.path("anim.gif")
    p = c.ff("-f", "lavfi", "-i", "testsrc2=size=160x120:rate=10:duration=1",
             "-vf", "split[a][b];[a]palettegen[p];[b][p]paletteuse", gif)
    assert p.returncode == 0, "gif encode failed: " + p.stderr.decode(errors="replace")[-500:]
    info = c.probe_json(gif)
    assert info["format"]["format_name"] == "gif", "not a gif"
    return "palettegen/paletteuse gif"


def t_subtitles_and_metadata(c: Ctx) -> str:
    srt = c.path("subs.srt")
    with open(srt, "w", encoding="utf-8") as f:
        f.write("1\n00:00:00,000 --> 00:00:01,500\nHello Aurora\n\n")
    src = c.path("sub_src.mkv")
    out = c.path("sub_out.mkv")
    p = c.ff("-f", "lavfi", "-i", "testsrc2=size=160x120:rate=10:duration=2",
             "-c:v", "mpeg4", "-q:v", "7", src)
    assert p.returncode == 0, "base encode failed"
    p = c.ff("-i", src, "-i", srt, "-map", "0", "-map", "1", "-c", "copy",
             "-metadata", "title=Aurora Selftest", "-metadata", "artist=Aurora",
             out)
    assert p.returncode == 0, "subtitle mux failed: " + p.stderr.decode(errors="replace")[-500:]
    info = c.probe_json(out)
    kinds = [s["codec_type"] for s in info["streams"]]
    assert "subtitle" in kinds, "subtitle stream missing"
    assert info["format"]["tags"].get("title") == "Aurora Selftest", "metadata missing"
    return "srt mux + title/artist metadata"


def t_concat(c: Ctx) -> str:
    parts = []
    for i in range(2):
        pth = c.path(f"part{i}.mp4")
        p = c.ff("-f", "lavfi", "-i", f"testsrc2=size=160x120:rate=10:duration=1",
                 "-c:v", "mpeg4", "-q:v", "7", pth)
        assert p.returncode == 0, "part encode failed"
        parts.append(pth)
    lst = c.path("concat.txt")
    with open(lst, "w", encoding="utf-8") as f:
        for pth in parts:
            f.write(f"file '{pth}'\n")
    out = c.path("joined.mp4")
    p = c.ff("-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", out)
    assert p.returncode == 0, "concat failed: " + p.stderr.decode(errors="replace")[-500:]
    info = c.probe_json(out)
    assert 1.8 <= float(info["format"]["duration"]) <= 2.4, "concat duration wrong"
    return f"2 clips joined, {float(info['format']['duration']):.2f}s"


def t_error_handling(c: Ctx) -> str:
    p = c.ff("-i", c.path("does-not-exist.mp4"), c.path("out.mp4"))
    assert p.returncode != 0, "missing input should fail"
    err = p.stderr.decode(errors="replace")
    assert "No such file" in err or "Error" in err or "error" in err, "no useful error message"
    return "missing input -> non-zero + message"


def t_unicode_paths(c: Ctx) -> str:
    out = c.path("unicodé-テスト.mp4")
    p = c.ff("-f", "lavfi", "-i", "testsrc2=size=128x96:rate=10:duration=1",
             "-c:v", "mpeg4", "-q:v", "8", out)
    assert p.returncode == 0, "unicode path encode failed"
    assert os.path.exists(out), "unicode output not created"
    return "utf-8 filename handled"


# ---------------------------------------------------------------------------
# wrapper tests (interface is intentionally tolerant)
# ---------------------------------------------------------------------------

def w(c: Ctx, *args: str, timeout: int | None = None) -> subprocess.CompletedProcess:
    return run([c.wrapper, *args], timeout=timeout or c.timeout)


def t_wrapper_version(c: Ctx) -> str:
    p = w(c, "--version")
    assert p.returncode == 0, "wrapper --version failed"
    out = (p.stdout + p.stderr).decode(errors="replace").lower()
    assert "aurora" in out, "wrapper not branded"
    return out.strip().splitlines()[0]


def t_wrapper_help(c: Ctx) -> str:
    p = w(c, "--help")
    assert p.returncode == 0, "wrapper --help failed"
    out = (p.stdout + p.stderr).decode(errors="replace")
    assert len(out) > 200, "help is too thin"
    return f"{len(out)} bytes of help"


def t_wrapper_doctor(c: Ctx) -> str:
    p = w(c, "doctor", "--json")
    assert p.returncode == 0, "doctor failed"
    data = json.loads(p.stdout.decode())
    assert isinstance(data, dict) and data, "doctor json empty"
    return "doctor --json parsed"


def t_wrapper_probe(c: Ctx) -> str:
    src = c.path("probe_src.mp4")
    p = c.ff("-f", "lavfi", "-i", "testsrc2=size=176x144:rate=12:duration=1",
             "-c:v", "mpeg4", "-q:v", "7", src)
    assert p.returncode == 0, "fixture encode failed"
    p = w(c, "probe", src, "--json")
    assert p.returncode == 0, f"probe failed: {p.stderr.decode(errors='replace')[-400:]}"
    data = json.loads(p.stdout.decode())
    assert isinstance(data, dict), "probe output not json"
    return "probe --json parsed"


def t_wrapper_convert(c: Ctx) -> str:
    src = c.path("conv_src.mp4")
    out = c.path("conv_out.mp4")
    p = c.ff("-f", "lavfi", "-i", "testsrc2=size=256x144:rate=15:duration=1",
             "-c:v", "mpeg4", "-q:v", "7", src)
    assert p.returncode == 0
    p = w(c, "convert", src, out, "--width", "128", "--json")
    assert p.returncode == 0, f"convert failed: {p.stderr.decode(errors='replace')[-500:]}"
    info = c.probe_json(out)
    v = [s for s in info["streams"] if s["codec_type"] == "video"][0]
    assert v["width"] == 128, "convert ignored --width"
    return "convert --width 128 ok"


def t_wrapper_batch(c: Ctx) -> str:
    outdir = c.path("batch_out")
    os.makedirs(outdir, exist_ok=True)
    files = []
    for i in range(2):
        pth = c.path(f"batch{i}.mp4")
        p = c.ff("-f", "lavfi", "-i", "testsrc2=size=128x96:rate=10:duration=1",
                 "-c:v", "mpeg4", "-q:v", "8", pth)
        assert p.returncode == 0
        files.append(pth)
    p = w(c, "batch", *files, "-o", outdir, "--json")
    assert p.returncode == 0, f"batch failed: {p.stderr.decode(errors='replace')[-500:]}"
    produced = [f for f in os.listdir(outdir) if os.path.getsize(os.path.join(outdir, f))]
    assert len(produced) >= 1, "batch produced no files"
    return f"batch produced {len(produced)} file(s)"


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", required=True)
    ap.add_argument("--probe")
    ap.add_argument("--wrapper")
    ap.add_argument("--json", dest="json_path")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--skip-branding", action="store_true",
                    help="accept a stock FFmpeg engine (wrapper-only package)")
    ap.add_argument("--timeout", type=int, default=120)
    args = ap.parse_args()

    engine = os.path.abspath(args.engine)
    probe = os.path.abspath(args.probe) if args.probe else None
    wrapper = os.path.abspath(args.wrapper) if args.wrapper else None
    for label, path in (("engine", engine), ("probe", probe), ("wrapper", wrapper)):
        if path and not os.path.exists(path):
            sys.exit(f"{label} not found: {path}")

    tmp = tempfile.mkdtemp(prefix="aurora-selftest-")
    ctx = Ctx(engine, probe, wrapper, tmp, args.timeout, args.skip_branding)
    print(f"Aurora self-test\n  engine : {engine}\n  probe  : {probe}\n  wrapper: {wrapper}\n  workdir: {tmp}\n")

    checks = [
        ("engine.branding", t_branding, "engine"),
        ("engine.help", t_help, "engine"),
        ("engine.video_roundtrip", t_video_roundtrip, "engine"),
        ("engine.audio_roundtrip", t_audio_roundtrip, "engine"),
        ("engine.filters", t_filters, "engine"),
        ("engine.images", t_image_pipeline, "engine"),
        ("engine.gif", t_gif, "engine"),
        ("engine.subtitles_metadata", t_subtitles_and_metadata, "engine"),
        ("engine.concat", t_concat, "engine"),
        ("engine.error_handling", t_error_handling, "engine"),
        ("engine.unicode_paths", t_unicode_paths, "engine"),
        ("wrapper.version", t_wrapper_version, "wrapper"),
        ("wrapper.help", t_wrapper_help, "wrapper"),
        ("wrapper.doctor_json", t_wrapper_doctor, "wrapper"),
        ("wrapper.probe_json", t_wrapper_probe, "wrapper"),
        ("wrapper.convert", t_wrapper_convert, "wrapper"),
        ("wrapper.batch", t_wrapper_batch, "wrapper"),
    ]
    for name, fn, req in checks:
        if req == "engine" and not probe and fn in (t_video_roundtrip, t_audio_roundtrip,
                                                    t_filters, t_image_pipeline, t_gif,
                                                    t_subtitles_and_metadata, t_concat):
            RESULTS.append({"name": name, "status": "skip", "detail": "no probe binary"})
            continue
        check(name, fn, ctx, req)

    passed = sum(r["status"] == "pass" for r in RESULTS)
    failed = sum(r["status"] == "fail" for r in RESULTS)
    skipped = sum(r["status"] == "skip" for r in RESULTS)
    for r in RESULTS:
        icon = {"pass": "PASS", "fail": "FAIL", "skip": "SKIP"}[r["status"]]
        print(f"[{icon}] {r['name']:<28} {r['detail']}")
    print(f"\n{passed} passed, {failed} failed, {skipped} skipped")

    report = {
        "product": "Aurora Media Engine",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "engine": engine,
        "probe": probe,
        "wrapper": wrapper,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "results": RESULTS,
    }
    if args.json_path:
        with open(args.json_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
        print(f"report: {args.json_path}")
    if args.keep:
        print(f"kept: {tmp}")
    else:
        shutil.rmtree(tmp, ignore_errors=True)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

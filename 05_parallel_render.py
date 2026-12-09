"""
Parallel version of 01_pillow_ffmpeg.py.

Pattern (same idea as Remotion Lambda / ffmpeg-render-pro / GitHub Actions matrix):
  1. Split the frame range into N contiguous chunks.
  2. Each worker renders its chunk to its own MP4 segment (own FFmpeg process).
  3. Join segments with the concat demuxer + stream copy (no re-encode).

Usage:
  python3 05_parallel_render.py --workers 4 --frames 180
  python3 05_parallel_render.py --benchmark          # serial vs parallel timings
  python3 05_parallel_render.py --encoder qsv        # Intel Quick Sync encode
                                                     # (Iris Xe laptops; falls
                                                     # back with a clear error
                                                     # if QSV is unavailable)

Single-chunk mode (what each GitHub Actions matrix job runs):
  python3 05_parallel_render.py --chunk-start 0 --chunk-end 44 --segment seg_0.mp4

Cross-platform note: workers receive total_frames / encoder settings as
explicit arguments, never via module globals. That matters because Windows
and macOS start multiprocessing workers with "spawn" (fresh interpreter),
so globals patched in the parent process do not reach the workers.
"""
import argparse
import importlib.util
import subprocess
import sys
import tempfile
import time
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).parent

# Reuse make_frame() from the serial demo (filename starts with a digit).
# Load it under its real filename stem with this folder on sys.path, so
# multiprocessing workers can import it by name under "spawn"
# (Windows/macOS) as well as "fork" (Linux) — see 06_benchmark_my_machine.py.
sys.path.insert(0, str(HERE))
_spec = importlib.util.spec_from_file_location(
    "01_pillow_ffmpeg", HERE / "01_pillow_ffmpeg.py")
_demo = importlib.util.module_from_spec(_spec)
sys.modules["01_pillow_ffmpeg"] = _demo
_spec.loader.exec_module(_demo)
make_frame = _demo.make_frame
W, H, FPS = _demo.W, _demo.H, _demo.FPS


def _encoder_args(encoder, encoder_threads):
    """FFmpeg output args for one segment, per encoder choice."""
    # Align GOPs so stream-copy concat is clean at segment boundaries.
    gop = ["-g", str(FPS), "-keyint_min", str(FPS), "-sc_threshold", "0"]
    if encoder == "qsv":
        # Intel Quick Sync: upload frames to the GPU, encode on fixed-function
        # hardware. -global_quality 18 ~ visually lossless, like x264 CRF 18.
        return (["-init_hw_device", "qsv=hw"],
                ["-vf", "format=nv12,hwupload=extra_hw_frames=64",
                 "-c:v", "h264_qsv", "-global_quality", "18",
                 "-preset", "medium"] + gop)
    return ([], ["-c:v", "libx264", "-pix_fmt", "yuv420p",
                 "-crf", "18", "-preset", "medium",
                 "-threads", str(encoder_threads)] + gop)


def check_qsv():
    """True if h264_qsv actually encodes on this machine (not just listed).

    Uses the same encoder settings as a real segment (global_quality,
    preset, GOP alignment), so a passing test means segment encodes will
    work too — not just that the encoder exists.
    """
    _, enc = _encoder_args("qsv", 0)
    r = subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-init_hw_device", "qsv=hw",
         "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30:duration=1"]
        + enc + ["-f", "null", "-"],
        capture_output=True, text=True)
    return r.returncode == 0


def render_segment(job):
    # Everything a worker needs arrives in `job` — no reliance on globals,
    # so this works identically under fork (Linux) and spawn (Windows/macOS).
    start, end, seg_path, total_frames, encoder_threads, encoder = job
    pre, enc = _encoder_args(encoder, encoder_threads)
    cmd = (["ffmpeg", "-y", "-loglevel", "error"] + pre + [
        "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-an"] + enc + [str(seg_path)])
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for i in range(start, end):
            proc.stdin.write(make_frame(i, total_frames).tobytes())
        proc.stdin.close()
    except BrokenPipeError:
        pass  # ffmpeg died; its stderr below explains why
    err = proc.stderr.read().decode(errors="ignore")
    proc.wait()
    if proc.returncode != 0:
        hint = (" Quick Sync is unavailable here — rerun with --encoder x264."
                if encoder == "qsv" else "")
        raise RuntimeError(
            f"ffmpeg failed for segment {start}-{end}.{hint}\n{err[-1500:]}")
    return str(seg_path)


def concat_segments(segments, out):
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        for s in segments:
            # Forward slashes + escaped quotes: the concat demuxer treats
            # backslashes as escapes, which breaks Windows paths.
            p = str(Path(s).resolve()).replace("\\", "/").replace("'", "'\\''")
            f.write(f"file '{p}'\n")
        listfile = f.name
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
         "-i", listfile, "-c", "copy", "-movflags", "+faststart", str(out)],
        check=True,
    )


def render(total_frames, workers, out, encoder_threads=0, encoder="x264"):
    if encoder == "qsv" and not check_qsv():
        raise RuntimeError(
            "h264_qsv did not pass a test encode on this machine "
            "(no Intel GPU/driver?). Use --encoder x264 instead.")
    # contiguous, near-equal chunks
    bounds = [round(i * total_frames / workers) for i in range(workers + 1)]
    chunks = [(bounds[i], bounds[i + 1]) for i in range(workers) if bounds[i + 1] > bounds[i]]
    with tempfile.TemporaryDirectory() as td:
        jobs = [(s, e, str(Path(td) / f"seg_{k}.mp4"), total_frames,
                 encoder_threads, encoder)
                for k, (s, e) in enumerate(chunks)]
        t0 = time.perf_counter()
        if workers == 1:
            segments = [render_segment(jobs[0])]
        else:
            with Pool(processes=len(jobs)) as pool:
                segments = pool.map(render_segment, jobs)
        t_render = time.perf_counter() - t0
        concat_segments(segments, out)
        total = time.perf_counter() - t0
    return t_render, total


def probe(path):
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration,size",
         "-show_entries", "stream=width,height,nb_frames,codec_name",
         "-of", "default=noprint_wrappers=1", str(path)],
        capture_output=True, text=True)
    return r.stdout.strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--frames", type=int, default=180)
    ap.add_argument("--out", default=str(HERE / "demo_parallel.mp4"))
    ap.add_argument("--benchmark", action="store_true")
    ap.add_argument("--encoder-threads", type=int, default=0,
                    help="x264 threads per segment encoder (try 1 with many workers)")
    ap.add_argument("--encoder", choices=["x264", "qsv"], default="x264",
                    help="qsv = Intel Quick Sync hardware encode (Iris Xe)")
    ap.add_argument("--chunk-start", type=int)
    ap.add_argument("--chunk-end", type=int)
    ap.add_argument("--segment")
    a = ap.parse_args()

    try:
        _run(a)
    except RuntimeError as e:
        print(f"Error: {e}", file=sys.stderr)
        raise SystemExit(1)


def _run(a):
    if a.chunk_start is not None:  # single-chunk mode for CI matrix jobs
        render_segment((a.chunk_start, a.chunk_end, a.segment, a.frames,
                        a.encoder_threads, a.encoder))
        print(f"segment {a.chunk_start}-{a.chunk_end} -> {a.segment}")
        return

    if a.benchmark:
        results = {}
        for w in (1, 2, 4):
            out = HERE / f"bench_w{w}.mp4"
            tr, tot = render(a.frames, w, out, a.encoder_threads, a.encoder)
            results[w] = tot
            print(f"workers={w}: render={tr:.1f}s total={tot:.1f}s  {probe(out).splitlines()}")
        base = results[1]
        for w, tot in results.items():
            print(f"  speedup workers={w}: {base / tot:.2f}x")
        # keep the 4-worker output as the demo
        (HERE / "bench_w4.mp4").replace(a.out)
        for w in (1, 2):
            (HERE / f"bench_w{w}.mp4").unlink(missing_ok=True)
    else:
        tr, tot = render(a.frames, a.workers, a.out, a.encoder_threads, a.encoder)
        print(f"workers={a.workers}: render={tr:.1f}s total={tot:.1f}s")
    print(probe(a.out))
    print(f"Done -> {a.out}")


if __name__ == "__main__":
    main()

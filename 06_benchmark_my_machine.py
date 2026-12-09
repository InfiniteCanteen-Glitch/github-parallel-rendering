"""
Benchmark YOUR machine against GitHub parallel rendering.

Run on your laptop (needs ffmpeg + pillow):
  pip install pillow
  python3 06_benchmark_my_machine.py

It renders the same 180-frame demo used throughout this folder, measures your
serial + parallel speed, checks for hardware encoders (Quick Sync etc.), then
estimates GitHub Actions matrix times using a model calibrated from:
  - GitHub standard runners: 4 vCPU/16GB public repos, 2 vCPU/8GB private
  - Remotion-Matrix-Renderer benchmark: 9,000 frames in 31m22s (1 worker),
    6m17s (10 workers), 5m7s (20 workers), 6m42s (50 workers)
  - Laptop (i5-1335U class, 10 cores/12 threads) ≈ 2.2x one public runner
    for multi-threaded rendering (estimate; your measured fps replaces it)

Estimates are labeled as such — run the GitHub workflow once with your real
video to get exact numbers.
"""
import importlib.util
import os
import platform
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent
# Load 05 under its real filename stem and put this folder on sys.path.
# Multiprocessing workers unpickle render_segment by importing its module
# by name; under "spawn" (Windows/macOS default) a made-up name like
# "par05" is not importable in the fresh worker, which dies with
# ModuleNotFoundError and leaves Pool.map hanging forever. Registering in
# sys.modules alone only helps under "fork" (Linux).
sys.path.insert(0, str(HERE))
_spec = importlib.util.spec_from_file_location(
    "05_parallel_render", HERE / "05_parallel_render.py")
par = importlib.util.module_from_spec(_spec)
sys.modules["05_parallel_render"] = par
_spec.loader.exec_module(par)

FRAMES = 180
# Effective speedup of N GitHub matrix workers vs 1 runner (measured points
# from Remotion-Matrix-Renderer; 5 workers interpolated).
MATRIX_SPEEDUP = {1: 1.0, 5: 3.4, 10: 5.0, 20: 6.13, 50: 4.68}
LAPTOP_VS_PUBLIC_RUNNER = 2.2   # multi-threaded rendering, estimate
LAPTOP_VS_PRIVATE_RUNNER = 4.4  # private runners have half the vCPUs
GITHUB_OVERHEAD_S = 150         # queue + setup + stitch + artifact download


def sh(cmd):
    return subprocess.run(cmd, capture_output=True, text=True).stdout


def require_ffmpeg():
    """Fail with install instructions instead of a traceback."""
    import shutil
    if shutil.which("ffmpeg") and shutil.which("ffprobe"):
        return
    print("ffmpeg/ffprobe not found on PATH. Install it, then rerun:\n"
          "  Windows:  winget install Gyan.FFmpeg   (then open a new terminal)\n"
          "  macOS:    brew install ffmpeg\n"
          "  Linux:    sudo apt install ffmpeg     (or your distro's package)\n"
          "Also needed:  pip install pillow")
    raise SystemExit(1)


def system_info():
    print("=== Your machine ===")
    print(f"OS: {platform.platform()}")
    print(f"CPU: {platform.processor() or 'unknown'}  threads={os.cpu_count()}")
    try:
        import psutil
        print(f"RAM: {psutil.virtual_memory().total / 1e9:.1f} GB")
    except ImportError:
        pass
    version = sh(["ffmpeg", "-version"]).splitlines()
    print(version[0] if version else "ffmpeg: (version unknown)")
    enc = sh(["ffmpeg", "-hide_banner", "-encoders"])
    for name in ("h264_qsv", "hevc_qsv", "av1_qsv", "h264_nvenc", "h264_vaapi"):
        print(f"  encoder {name}: {'available' if name in enc else 'not listed'}")
    return "h264_qsv" in enc


def qsv_test():
    """Time a 3s 1080p Quick Sync encode. Returns True if it actually works."""
    import time
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-init_hw_device", "qsv=hw",
           "-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=30:duration=3",
           "-vf", "format=nv12,hwupload=extra_hw_frames=64",
           "-c:v", "h264_qsv", "-preset", "medium", "-f", "null", "-"]
    t0 = time.perf_counter()
    r = subprocess.run(cmd, capture_output=True, text=True)
    dt = time.perf_counter() - t0
    if r.returncode == 0:
        print(f"Quick Sync H.264 1080p: 90 frames in {dt:.1f}s = {90/dt:.0f} fps "
              f"({90/dt/30:.1f}x realtime) — encoding is nearly free on your GPU")
        return True
    print("Quick Sync encoder listed but test failed (driver/device issue); "
          "software x264 will be used instead.")
    return False


def estimate_github(frames, laptop_cpu_fps, workers, private=False):
    # Derive runner speed from the laptop's *CPU* (x264) fps: standard
    # GitHub runners have no GPU, so a Quick Sync-boosted laptop fps must
    # not be divided down into a runner estimate.
    ratio = LAPTOP_VS_PRIVATE_RUNNER if private else LAPTOP_VS_PUBLIC_RUNNER
    runner_fps = laptop_cpu_fps / ratio
    return GITHUB_OVERHEAD_S + frames / (runner_fps * MATRIX_SPEEDUP[workers])


def break_even_laptop_time(laptop_best_fps, laptop_cpu_fps, private=False):
    """Laptop render time beyond which GitHub (20 workers) finishes sooner.

    Returns None when the laptop wins at every length (possible when
    Quick Sync makes local rendering faster than 20 CPU-only runners).
    """
    ratio = LAPTOP_VS_PRIVATE_RUNNER if private else LAPTOP_VS_PUBLIC_RUNNER
    coeff = 1 / laptop_best_fps - ratio / (laptop_cpu_fps * MATRIX_SPEEDUP[20])
    if coeff <= 0:
        return None
    frames = GITHUB_OVERHEAD_S / coeff
    return frames / laptop_best_fps


def fmt(s):
    return f"{s/60:.1f} min" if s >= 90 else f"{s:.0f}s"


def main():
    global FRAMES
    if "--quick" in sys.argv:  # 60 frames: a ~20s smoke test before the full run
        FRAMES = 60
    require_ffmpeg()
    has_qsv = system_info()
    qsv_ok = qsv_test() if has_qsv else False

    print(f"\n=== Rendering {FRAMES} frames (1280x720, 30fps) ===")
    _, t_serial = par.render(FRAMES, 1, HERE / "bench_serial.mp4")
    fps_serial = FRAMES / t_serial
    print(f"Serial (1 worker): {t_serial:.1f}s  ({fps_serial:.1f} fps)")

    workers = min(8, os.cpu_count() or 4)
    # encoder_threads=1 per segment: with many workers, letting every x264
    # instance grab all cores just makes them fight. Passed explicitly so
    # spawn-based workers (Windows/macOS) receive it too.
    _, t_par = par.render(FRAMES, workers, HERE / "bench_parallel.mp4",
                          encoder_threads=1)
    fps_par = FRAMES / t_par
    print(f"Parallel ({workers} workers): {t_par:.1f}s  ({fps_par:.1f} fps, "
          f"{t_serial/t_par:.2f}x vs serial)")

    # Your fastest CPU mode is the honest "laptop speed": with cheap frame
    # generation, one multithreaded x264 can beat several single-threaded
    # segment encoders, so don't assume parallel wins.
    fps_cpu_best = max(fps_serial, fps_par)
    fps_best = fps_cpu_best
    best_mode = ("x264, 1 worker (serial)" if fps_serial >= fps_par
                 else f"x264, {workers} workers")

    # If Quick Sync works, time a real QSV render too — the encode-only
    # test above doesn't tell us your end-to-end fps with the GPU encoding.
    if qsv_ok:
        try:
            _, t_qsv = par.render(FRAMES, workers, HERE / "bench_qsv.mp4",
                                  encoder_threads=1, encoder="qsv")
            fps_qsv = FRAMES / t_qsv
            print(f"Parallel + Quick Sync ({workers} workers): {t_qsv:.1f}s  "
                  f"({fps_qsv:.1f} fps, {t_serial/t_qsv:.2f}x vs serial)")
            if fps_qsv > fps_best:
                fps_best = fps_qsv
                best_mode = f"Quick Sync, {workers} workers"
        except RuntimeError as e:
            print(f"Quick Sync render failed ({e}); using x264 numbers.")

    # Laptop column uses your best measured mode; GitHub estimates derive
    # from your CPU (x264) fps, since standard runners have no GPU.
    print(f"\n=== Estimated wall-clock: your laptop ({best_mode}) vs GitHub matrix (public repo) ===")
    print(f"{'video':<22}{'your laptop':<16}{'GH 10 workers':<16}{'GH 20 workers':<16}winner")
    for label, frames in [("6s demo (180f)", 180), ("60s Short (1800f)", 1800),
                          ("5 min (9000f)", 9000), ("15 min (27000f)", 27000)]:
        t_lap = frames / fps_best
        t10 = estimate_github(frames, fps_cpu_best, 10)
        t20 = estimate_github(frames, fps_cpu_best, 20)
        winner = "laptop" if t_lap <= min(t10, t20) else "GitHub"
        print(f"{label:<22}{fmt(t_lap):<16}{fmt(t10):<16}{fmt(t20):<16}{winner}")

    # Break-even: laptop render time where GitHub (20w) starts winning
    be = break_even_laptop_time(fps_best, fps_cpu_best)
    if be is None:
        print("\nBreak-even (public repo, 20 workers): none — at your measured "
              "speeds your laptop beats 20 CPU-only runners at every length "
              "for this kind of video.")
    else:
        print(f"\nBreak-even (public repo, 20 workers): renders longer than ~{fmt(be)} "
              f"on your laptop finish sooner on GitHub.")
    be_priv = break_even_laptop_time(fps_best, fps_cpu_best, private=True)
    if be_priv is None:
        print("Break-even (private repo, 20 workers): none — your laptop wins "
              "at every length (private runners are 2 vCPU, and minutes are billed).")
    else:
        print(f"Break-even (private repo, 20 workers): ~{fmt(be_priv)} "
              f"(private runners are 2 vCPU, and minutes are billed).")
    print("\nNote: GitHub estimates include ~2.5 min fixed overhead (queue, setup, "
          "stitch, download). GPU/Quick Sync work favors your laptop — standard "
          "GitHub runners have no GPU.")


if __name__ == "__main__":
    main()

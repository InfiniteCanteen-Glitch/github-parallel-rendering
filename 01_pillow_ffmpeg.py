"""
Render a video frame-by-frame from Python code.
No heavy framework: draw each frame with Pillow, pipe raw frames to FFmpeg.

Run:  python3 01_pillow_ffmpeg.py
Out:  demo_pillow_ffmpeg.mp4  (1280x720, 30 fps, 4 seconds)

Requirements: pip install pillow   +   ffmpeg on PATH
"""
import math
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1280, 720
FPS = 30
DURATION = 4.0
FRAMES = int(FPS * DURATION)
OUT = Path(__file__).with_name("demo_pillow_ffmpeg.mp4")

# Font candidates per OS (first existing file wins). The original version of
# this script hardcoded the Linux DejaVu path, which crashes on Windows/macOS.
_FONT_CANDIDATES = {
    True: [  # bold
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",      # Linux
        "C:/Windows/Fonts/arialbd.ttf",                              # Windows
        "C:/Windows/Fonts/segoeuib.ttf",                             # Windows
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",         # macOS
        "/System/Library/Fonts/Helvetica.ttc",                       # macOS
    ],
    False: [  # regular
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",           # Linux
        "C:/Windows/Fonts/arial.ttf",                                # Windows
        "C:/Windows/Fonts/segoeui.ttf",                              # Windows
        "/System/Library/Fonts/Supplemental/Arial.ttf",              # macOS
        "/System/Library/Fonts/Helvetica.ttc",                       # macOS
    ],
}

_font_cache = {}


def load_font(size: int, bold: bool = False):
    """Load a TrueType font at `size`, cross-platform, with a safe fallback."""
    key = (size, bold)
    if key not in _font_cache:
        font = None
        for path in _FONT_CANDIDATES[bold]:
            try:
                font = ImageFont.truetype(path, size)
                break
            except OSError:
                continue
        if font is None:  # no candidate found: Pillow's bundled default
            try:
                font = ImageFont.load_default(size=size)
            except TypeError:  # very old Pillow
                font = ImageFont.load_default()
        _font_cache[key] = font
    return _font_cache[key]


def lerp(a, b, t):
    return a + (b - a) * t


def ease_out(t):
    return 1 - (1 - t) ** 3


def make_frame(i: int, total_frames: int = None) -> Image.Image:
    # total_frames is explicit (not just the module global) so parallel
    # workers started with the "spawn" method (Windows/macOS default) get
    # the right progress/motion even though they re-import this module.
    total = FRAMES if total_frames is None else total_frames
    t = i / FPS  # seconds
    p = min(i / max(total - 1, 1), 1.0)  # 0..1 progress

    # Animated vertical gradient background (dark navy -> teal shift).
    # Build a 1-pixel-wide gradient column and stretch it horizontally:
    # pixel-identical to filling every pixel in Python, but ~30x faster
    # (the per-pixel loop was ~190ms of the ~195ms frame time, dwarfing
    # the actual drawing and encoding).
    top = (10, 16, 38)
    bottom = (int(lerp(8, 0, p)), int(lerp(40, 90, p)), int(lerp(70, 110, p)))
    column = Image.new("RGB", (1, H))
    column.putdata([
        (int(lerp(top[0], bottom[0], y / H)),
         int(lerp(top[1], bottom[1], y / H)),
         int(lerp(top[2], bottom[2], y / H)))
        for y in range(H)
    ])
    img = column.resize((W, H))

    draw = ImageDraw.Draw(img, "RGBA")
    title_font = load_font(64, bold=True)
    sub_font = load_font(30)
    small_font = load_font(22)

    # Bouncing ball with squash on bounce
    bounce = abs(math.sin(t * math.pi * 1.6))
    ball_x = int(lerp(180, W - 180, p))
    ball_y = int(lerp(500, 220, bounce))
    r = 46
    squash = 1 - 0.25 * (1 - bounce) ** 8 if bounce < 0.25 else 1
    draw.ellipse(
        [ball_x - r / squash, ball_y - r * squash, ball_x + r / squash, ball_y + r * squash],
        fill=(255, 190, 60, 255),
        outline=(255, 255, 255, 255),
        width=4,
    )
    # floor line + shadow
    draw.line([(80, 560), (W - 80, 560)], fill=(255, 255, 255, 120), width=3)
    shadow_w = int(lerp(90, 40, bounce))
    draw.ellipse([ball_x - shadow_w, 548, ball_x + shadow_w, 568], fill=(0, 0, 0, 90))

    # Title fades/slides in during first second
    intro = ease_out(min(t / 1.0, 1.0))
    alpha = int(255 * intro)
    y_off = int(lerp(30, 0, intro))
    title = "Rendered from code"
    tw = draw.textlength(title, font=title_font)
    draw.text(((W - tw) / 2, 90 + y_off), title, font=title_font, fill=(255, 255, 255, alpha))

    sub = "Python (Pillow) draws every frame  ->  FFmpeg encodes MP4"
    sw = draw.textlength(sub, font=sub_font)
    draw.text(((W - sw) / 2, 175 + y_off), sub, font=sub_font, fill=(190, 225, 255, alpha))

    # Progress bar
    bar_x, bar_y, bar_w, bar_h = 140, 620, W - 280, 14
    draw.rounded_rectangle([bar_x, bar_y, bar_x + bar_w, bar_y + bar_h], radius=7, fill=(255, 255, 255, 50))
    draw.rounded_rectangle([bar_x, bar_y, bar_x + int(bar_w * p), bar_y + bar_h], radius=7, fill=(80, 220, 180, 255))
    label = f"frame {i + 1}/{total}  •  {t:.1f}s"
    draw.text((bar_x, bar_y + 24), label, font=small_font, fill=(220, 235, 255, 255))

    return img


def main():
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "-",  # frames from stdin
        "-an",
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-crf", "18", "-preset", "medium",
        "-movflags", "+faststart",
        str(OUT),
    ]
    print("Running:", " ".join(cmd))
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for i in range(FRAMES):
            frame = make_frame(i)
            proc.stdin.write(frame.tobytes())
            if i % 30 == 0:
                print(f"  frame {i}/{FRAMES}")
        proc.stdin.close()
        err = proc.stderr.read().decode(errors="ignore")
        proc.wait()
        if proc.returncode != 0:
            print(err[-3000:], file=sys.stderr)
            raise SystemExit(proc.returncode)
    except BrokenPipeError:
        raise SystemExit("FFmpeg pipe broke — check ffmpeg is installed")
    print(f"Done -> {OUT} ({OUT.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()

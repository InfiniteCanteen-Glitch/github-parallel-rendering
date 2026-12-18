"""Chunk/still renderer for the nuclear cargo submarine scene.

This wrapper is an added working-copy file; the supplied scene code is
unchanged. It builds the scene through main.py, then renders PNG frames so
frame ranges can run in parallel and be stitched with the voiceover later.

Examples:
  blender -b -P render_chunk.py -- --frames 1 90 --out out
  blender -b -P render_chunk.py -- --stills 40,180,420 --out stills
"""

import argparse
import os
import runpy
import sys
import time

import bpy


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--frames", nargs=2, type=int, metavar=("START", "END"))
    parser.add_argument("--stills", type=str, default="")
    parser.add_argument("--out", required=True)
    return parser.parse_args(argv)


def main():
    args = parse_args()
    here = os.path.dirname(os.path.abspath(__file__))
    out_dir = os.path.abspath(args.out)
    os.makedirs(out_dir, exist_ok=True)

    started = time.time()
    runpy.run_path(os.path.join(here, "main.py"), run_name="__main__")
    print("SCENE_BUILD_SECONDS %.2f" % (time.time() - started), flush=True)

    scene = bpy.context.scene
    scene.render.use_sequencer = False
    scene.render.use_compositing = False
    try:
        scene.render.image_settings.media_type = "IMAGE"
    except Exception:
        pass
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.use_file_extension = True
    scene.render.use_overwrite = True
    scene.render.use_placeholder = False

    if args.stills:
        frames = [int(x) for x in args.stills.split(",") if x.strip()]
        for frame in frames:
            scene.frame_set(frame)
            scene.render.filepath = os.path.join(out_dir, "still_%04d.png" % frame)
            t0 = time.time()
            bpy.ops.render.render(write_still=True)
            print(
                "STILL frame=%d seconds=%.2f path=%s"
                % (frame, time.time() - t0, scene.render.filepath),
                flush=True,
            )
        return

    if not args.frames:
        raise SystemExit("Pass --frames START END or --stills f1,f2,...")

    start, end = args.frames
    scene.frame_start = start
    scene.frame_end = end
    scene.render.filepath = os.path.join(out_dir, "frame_")
    t0 = time.time()
    bpy.ops.render.render(animation=True)
    elapsed = time.time() - t0
    count = end - start + 1
    print(
        "CHUNK frames=%d-%d count=%d seconds=%.2f sec_per_frame=%.2f"
        % (start, end, count, elapsed, elapsed / max(1, count)),
        flush=True,
    )


if __name__ == "__main__":
    main()

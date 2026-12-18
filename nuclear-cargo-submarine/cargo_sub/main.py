"""NUCLEAR CARGO SUBMARINE - procedural Blender 4.0.2 explainer (vertical 9:16, 1080x1920, 30 fps, ~59.7 s).
Run:  blender --background --python main.py          (builds + saves project.blend next to this file)
  or: Blender > Scripting tab > Open main.py > Run Script.   Then render the animation (see README.txt)."""
import bpy, os, sys

# ------------------------------------------------------------------ user-adjustable settings
RES_X, RES_Y, FPS = 1080, 1920, 30
FRAME_END = 1790                       # 59.67 s; voiceover is 59.4 s
SAMPLES = 32                           # Eevee render samples (raise for cleaner edges)
AUDIO_FILE = os.path.join("audio", "voiceover.mp3")
OUTPUT = "//renders/nuclear_cargo_sub.mp4"
SAVE_BLEND = True                      # write project.blend next to main.py
# ------------------------------------------------------------------------------------------


def here():
    try:
        return os.path.dirname(os.path.abspath(__file__))
    except NameError:
        for t in bpy.data.texts:
            if t.filepath and os.path.basename(t.filepath) == "main.py":
                return os.path.dirname(bpy.path.abspath(t.filepath))
        raise RuntimeError("Open main.py from disk (Text Editor > Open) so relative paths resolve.")


HERE = here()
if HERE not in sys.path:
    sys.path.insert(0, HERE)
for m in ("lib_common", "build_world", "build_sub", "story", "shots"):
    sys.modules.pop(m, None)          # fresh import on every run

from lib_common import *
from build_world import build_world, build_ship, build_patrol_boat, build_port, build_blockade
from build_sub import build_sub
from story import build_story
from shots import build_camera


def setup_render(scene):
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = RES_X, RES_Y, 100
    scene.render.fps, scene.render.fps_base = FPS, 1.0
    scene.frame_start, scene.frame_end = 1, FRAME_END
    assert scene.frame_end > scene.frame_start, "invalid frame range"
    for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):       # 4.0.x name first, 4.2+ name second
        try:
            scene.render.engine = eng
            break
        except TypeError:
            continue
    for attr, val in (("taa_render_samples", SAMPLES), ("use_gtao", False), ("use_soft_shadows", True)):
        try:
            setattr(scene.eevee, attr, val)
        except Exception:
            pass
    try:
        scene.view_settings.view_transform = 'Standard'; scene.view_settings.look = 'None'
    except Exception:
        pass
    scene.render.filepath = OUTPUT
    try:
        scene.render.image_settings.media_type = 'VIDEO'           # Blender 5.x only
    except Exception:
        pass
    scene.render.image_settings.file_format = 'FFMPEG'
    ff = scene.render.ffmpeg
    ff.format, ff.codec, ff.constant_rate_factor = 'MPEG4', 'H264', 'HIGH'
    ff.audio_codec, ff.audio_bitrate = 'AAC', 192


def add_audio(scene):
    path = os.path.join(HERE, AUDIO_FILE)
    if not os.path.isfile(path):
        print("WARNING: voiceover not found at %s - the render will be silent." % path)
        return
    se = scene.sequence_editor_create()
    strips = se.strips if hasattr(se, "strips") else se.sequences   # 5.x renamed sequences -> strips
    for s in list(strips):
        if s.name == "Voiceover":
            strips.remove(s)
    strips.new_sound("Voiceover", path, 1, 1)


def main():
    scene = bpy.context.scene
    reset_scene(); setup_render(scene)
    c_env, c_ship, c_sub, c_fx, c_lab, c_cam = (coll(n) for n in ("Environment", "Ship", "Submarine", "FX", "Labels", "Camera"))
    cam_data = bpy.data.cameras.new(PREFIX + "Camera"); cam_data.clip_start, cam_data.clip_end = 0.5, 2500
    cam_data.sensor_fit, cam_data.sensor_width = 'HORIZONTAL', 36.0   # lens values in shots.py are horizontal-FOV based (portrait-safe)
    rig = empty("Cam_Rig", c_cam); tgt = empty("Cam_Target", c_cam, parent=rig)
    cam = add("Camera", cam_data, c_cam, parent=rig)
    con = cam.constraints.new('TRACK_TO'); con.target = tgt; con.track_axis = 'TRACK_NEGATIVE_Z'; con.up_axis = 'UP_Y'
    scene.camera = cam

    surface = build_world(c_env, cam)
    ship = build_ship(c_ship)
    P0 = build_patrol_boat("PatrolBoat_Gunboat", c_ship); P1 = build_patrol_boat("PatrolBoat_Sonar", c_ship, (50, 3, 0))
    port_gear = build_port(c_env); build_blockade(c_env)
    S = build_sub(c_sub)
    build_story(c_fx, c_lab, cam, S, ship, P0, P1, port_gear, surface)
    build_camera(c_cam, rig, cam, tgt)
    add_audio(scene)
    scene.frame_set(1)
    if SAVE_BLEND:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "project.blend"))
        print("Saved", os.path.join(HERE, "project.blend"))
    print("Built: %d objects, frames 1-%d" % (len([o for o in bpy.data.objects if o.users_collection and o.users_collection[0].name.startswith(PREFIX)]), FRAME_END))


main()

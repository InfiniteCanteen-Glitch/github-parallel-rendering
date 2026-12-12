"""
A CAR IS A BOAT. A BAD ONE.  --  iterative mechanical comedy Short (Blender / bpy)

Run (nothing renders unless asked; default = build scene + save .blend):
  blender --background --python car_boat_short.py -- --out ./out
  blender --background --python car_boat_short.py -- --out ./out --beats          # one still per beat
  blender --background --python car_boat_short.py -- --out ./out --still 6.5      # one still at 6.5 s
  blender --background --python car_boat_short.py -- --out ./out --render         # full MP4/PNG frames
Optional: --scale 50  --samples 24  --voice narration.wav
Chunk render (parallel workers): --frames START END --out DIR   # PNG sequence frame_####.png, final settings
FIXED COPY (2026-12-12, cro approved): underwater water-alpha fade + tighter underwater camera,
captions moved close to camera with ray-visibility off (no terrain occlusion / ghost reflection),
duck enlarged and lands ON the slid-back roof, bounds check un-zeroes hidden groups, --frames CLI.

NARRATION (about 26 s, timed to the beats below):
  "If you tape the doors shut on your car, you've got a boat. A bad one.
   And it sinks like a rock. Because a car is mostly heavy iron.
   So out goes the engine block, the seats, the glass -- even the frame."

BEATS (30 fps, frame index i = frame - 1):
  0   - 60   car on the shore, tape goes on the doors (amber flash)
  60  - 150  "a boat. A bad one."  car rolls down the ramp into the lake
  150 - 245  "sinks like a rock"   floats a moment, nose-heavy, sinks to the bed
  235 - 290  "mostly heavy iron"   engine + frame flash amber
  292 - 440  hood opens, roof slides off, engine / seats / glass / frame go overboard
  440 - 600  shell bobs up to the surface; a rubber duck lands on it (the mundane catch)
  600 - 712  payoff hold
  700 - 780  poof reset to the shore + camera glides home, last frame == first frame (loop)

Foley cue frames are marked FOLEY: in comments.
"""
import bpy, bmesh, math, sys, os, time, random, argparse
from mathutils import Vector

# =============================================================================
# CONFIG
# =============================================================================
TOPIC = "A car is a boat. A bad one."
FPS = 30
N_FRAMES = 780                 # 26 s
RES_X, RES_Y = 1080, 1920
RENDER_PREVIEW = True          # True: 540x960, 24 samples. --render with --scale 100 for final.
PREVIEW_SCALE, FINAL_SCALE = 50, 100
PREVIEW_SAMPLES, FINAL_SAMPLES = 24, 64
SEED = 42
AMBER = "#F5B041"

# beat timing (frame index)
T_TAPE0, T_DRIVE0 = 6, 60
T_FLOAT_END, T_SINK0, T_SINK1 = 165, 165, 245
T_IRON0, T_IRON1 = 235, 290
T_HOOD0, T_HOOD1 = 292, 310
T_ROOF0, T_ROOF1 = 336, 352
T_RISE0, T_RISE1 = 440, 540
T_DUCK0, T_DUCK1 = 545, 575
T_POOF0, T_RESET, T_POPIN0, T_POPIN1 = 700, 712, 735, 752

START_X, START_Z = -6.0, 0.4
SLOPE = 0.28                   # ramp / lake-bed slope; water line is z = 0
BED_FLAT_X = 14.0
Z_FLOAT_LOADED = -0.55         # root z when floating with everything still aboard
Z_FLOAT_LIGHT = -0.25          # root z when stripped (floats higher)

rng = random.Random(SEED)

# =============================================================================
# SMALL PURE-PYTHON MATH (no bpy needed -> testable offline)
# =============================================================================
def clamp(v, a=0.0, b=1.0): return max(a, min(b, v))
def lerp(a, b, t): return a + (b - a) * t
def smooth(t):
    t = clamp(t); return t * t * (3 - 2 * t)
def ease_out_back(t, s=1.7):
    t = clamp(t) - 1
    return 1 + t * t * ((s + 1) * t + s)
def vadd(a, b): return (a[0]+b[0], a[1]+b[1], a[2]+b[2])
def vscale(a, s): return (a[0]*s, a[1]*s, a[2]*s)
def vlerp(a, b, t): return tuple(lerp(a[k], b[k], t) for k in range(3))

def rot_apply(euler, v):
    """Blender XYZ euler (R = Rz*Ry*Rx) applied to vector v."""
    rx, ry, rz = euler
    x, y, z = v
    cy, sy = math.cos(rx), math.sin(rx)       # about X
    y, z = y*cy - z*sy, y*sy + z*cy
    cy, sy = math.cos(ry), math.sin(ry)       # about Y
    x, z = x*cy + z*sy, -x*sy + z*cy
    cy, sy = math.cos(rz), math.sin(rz)       # about Z
    x, y = x*cy - y*sy, x*sy + y*cy
    return (x, y, z)

def terrain_z(x):
    """Land is flat at START_Z, then a ramp/lake bed slopes down, then flat."""
    if x <= 0: return START_Z
    if x >= BED_FLAT_X: return START_Z - SLOPE * BED_FLAT_X
    return START_Z - SLOPE * x

SLOPE_ANGLE = math.atan(SLOPE)  # positive pitch = nose DOWN (car faces +X)

# =============================================================================
# SIMULATION: car root state per frame index
# =============================================================================
def car_state(i):
    """-> dict(pos=(x,y,z), rot=(roll,pitch,0)) for the car root at frame index i."""
    if i >= T_RESET:                      # world reset: car is back on the shore
        return dict(pos=(START_X, 0.0, START_Z), rot=(0.0, 0.0, 0.0))
    # --- x(i)
    if i < T_DRIVE0:
        x = START_X
    elif i < T_FLOAT_END:
        x = START_X + 10.0 * ((i - T_DRIVE0) / 100.0) ** 1.5
    else:
        x_a = START_X + 10.0 * ((T_FLOAT_END - T_DRIVE0) / 100.0) ** 1.5
        x = x_a + 5.5 * (1 - math.exp(-(i - T_FLOAT_END) / 55.0))
    # --- floating / sinking blend u: 0 afloat -> 1 on the bed
    u = smooth((i - T_SINK0) / (T_SINK1 - T_SINK0))
    z_bed = terrain_z(x)
    z_loaded = lerp(Z_FLOAT_LOADED, z_bed, u)
    z = max(z_bed, z_loaded)
    # --- shell rises once the frame is gone
    if i >= T_RISE0:
        r = clamp((i - T_RISE0) / (T_RISE1 - T_RISE0))
        z_up = lerp(z_bed, Z_FLOAT_LIGHT, ease_out_back(r, 1.2))
        z = z_up
        if r >= 1.0:
            k = (i - T_RISE1) / FPS
            z = Z_FLOAT_LIGHT + 0.06 * math.sin(k * 3.2) * math.exp(-k * 0.45)
    # --- pitch: follow terrain slope, nose-heavy dip while sinking
    slope_blend = smooth(x / 1.5)
    pitch = SLOPE_ANGLE * slope_blend
    in_water = z_bed < 0 and i >= T_DRIVE0
    if in_water and i < T_RISE0:
        pitch += 0.20 * math.sin(math.pi * u) * (i >= T_SINK0)
    roll = 0.0
    if i >= 150 and i < T_RISE0:
        roll = 0.05 * math.sin(i * 0.33) * (1 - u)
    if i >= T_RISE0:
        r = clamp((i - T_RISE0) / (T_RISE1 - T_RISE0))
        k = max(0.0, (i - T_RISE1) / FPS)
        pitch = lerp(pitch, 0.02, smooth(r)) + 0.05 * math.sin(k * 2.6) * math.exp(-k * 0.5)
        roll = 0.07 * math.sin(i * 0.21) * math.exp(-max(0, i - T_RISE1) / 80.0) * smooth(r)
    return dict(pos=(x, 0.0, z), rot=(roll, pitch, 0.0))

def travel_distance(i):
    """Distance rolled along X (for wheel spin); stops counting once on the bed."""
    return car_state(min(i, T_RISE0))['pos'][0] - START_X

# =============================================================================
# SIMULATION: ejected parts (underwater ballistic with drag), world-space
# =============================================================================
# name: dict(local offset in car, eject frame, world launch velocity, spin, gravity, drag, rest height)
PARTS = {
    "Engine":    dict(local=(1.45, 0.0, 0.56), eject=312, v=(0.6, -1.2, 4.2),  spin=(1.2, 2.0, 0.8),  g=-7.0, drag=2.0, rest=0.0),
    "SeatL":     dict(local=(-0.10, 0.40, 0.56), eject=348, v=(-0.4, 1.4, 3.4), spin=(2.0, 1.0, 1.5), g=-4.0, drag=2.2, rest=0.0),
    "SeatR":     dict(local=(-0.10, -0.40, 0.56), eject=358, v=(-0.2, -1.5, 3.4), spin=(-1.8, 1.2, -1.2), g=-4.0, drag=2.2, rest=0.0),
    "SeatBench": dict(local=(-0.78, 0.0, 0.56), eject=368, v=(-1.4, 0.2, 3.8), spin=(0.8, -1.6, 1.0), g=-4.0, drag=2.2, rest=0.0),
    "GlassWS":   dict(local=(0.58, 0.0, 1.30), eject=384, v=(1.2, 0.0, 2.6),  spin=(1.6, 0.9, 0.5),  g=-1.4, drag=1.5, rest=0.03),
    "GlassRear": dict(local=(-1.00, 0.0, 1.30), eject=392, v=(-1.2, 0.0, 2.6), spin=(-1.2, 1.1, 0.7), g=-1.4, drag=1.5, rest=0.03),
    "GlassFL":   dict(local=(0.275, -0.95, 1.30), eject=398, v=(0.3, -2.0, 2.0), spin=(1.0, 0.4, 1.4), g=-1.4, drag=1.5, rest=0.03),
    "GlassRL":   dict(local=(-0.575, -0.95, 1.30), eject=404, v=(-0.3, -2.0, 2.0), spin=(-1.0, 0.7, 1.1), g=-1.4, drag=1.5, rest=0.03),
    "GlassFR":   dict(local=(0.275, 0.95, 1.30), eject=410, v=(0.3, 2.0, 2.0), spin=(1.2, -0.5, 1.0), g=-1.4, drag=1.5, rest=0.03),
    "GlassRR":   dict(local=(-0.575, 0.95, 1.30), eject=416, v=(-0.3, 2.0, 2.0), spin=(-1.3, 0.6, -1.0), g=-1.4, drag=1.5, rest=0.03),
    "Frame":     dict(local=(0.0, 0.0, 0.0), eject=432, v=(-3.0, 0.0, -0.6), spin=(0.0, 0.5, 0.0), g=-9.0, drag=1.2, rest=0.0),
}

def _integrate_part(name):
    """Pre-integrate a part from its eject frame to N_FRAMES; returns {i: (pos, euler)}."""
    p = PARTS[name]
    out = {}
    i0 = p["eject"]
    cs = car_state(i0)
    pos = vadd(cs['pos'], rot_apply(cs['rot'], p["local"]))
    ang = tuple(cs['rot'])
    vel = tuple(p["v"]); w = tuple(p["spin"])
    dt = 1.0 / FPS
    landed_at = None
    for i in range(i0, N_FRAMES):
        out[i] = (pos, ang)
        under = pos[2] < 0.0
        g = p["g"] if under else -9.8
        drag = p["drag"] if under else 0.05
        vel = (vel[0] * math.exp(-drag * dt), vel[1] * math.exp(-drag * dt),
               (vel[2] + g * dt) * math.exp(-drag * dt))
        pos = vadd(pos, vscale(vel, dt))
        floor = terrain_z(pos[0]) + p["rest"]
        if landed_at is None:
            ang = vadd(ang, vscale(w, dt))
            if pos[2] <= floor:
                pos = (pos[0], pos[1], floor); landed_at = i
                vel = (0.0, 0.0, 0.0)
        else:
            pos = (pos[0], pos[1], floor)
            k = smooth((i - landed_at) / 14.0)
            tgt = (0.0, SLOPE_ANGLE * smooth(pos[0] / 1.5), ang[2])
            ang = tuple(lerp(ang[a], tgt[a], 0.2) for a in range(3))
    return out

_EJECT_CACHE = {}
def part_state(name, i):
    """-> (pos, euler) in world space for a part at frame index i."""
    p = PARTS[name]
    if i < p["eject"] or i >= T_RESET:
        cs = car_state(i)
        return vadd(cs['pos'], rot_apply(cs['rot'], p["local"])), tuple(cs['rot'])
    if name not in _EJECT_CACHE:
        _EJECT_CACHE[name] = _integrate_part(name)
    return _EJECT_CACHE[name][i]

def pop_scale(i):
    """Uniform scale for everything that resets (1 -> 0 poof -> 0 -> pop-in)."""
    if i < T_POOF0: return 1.0
    if i < T_RESET: return 1.0 - smooth((i - T_POOF0) / (T_RESET - T_POOF0))
    if i < T_POPIN0: return 0.0
    if i < T_POPIN1: return clamp(ease_out_back((i - T_POPIN0) / (T_POPIN1 - T_POPIN0), 1.9), 0.0, 1.3)
    return 1.0

# =============================================================================
# SIMULATION: camera (damped follow + look-ahead + angle variety)
# =============================================================================
# (frame, azimuth deg, elevation deg, distance). az 0 = camera on -Y side; +az swings toward the front (+X).
CAM_KEYS = [
    (0,   38, 20,  8.6), (60,  32, 24,  9.4), (110, 58, 28, 11.0), (150, 62, 34, 11.5),
    (200, 20, 44, 11.5), (260, -22, 42,  9.2), (300, -38, 30, 7.4), (420, -58, 26, 8.4),
    (500,  -5, 30, 10.5), (560, 30, 24,  9.0), (640, 42, 22,  8.6), (700, 38, 20, 8.6),
    (780,  38, 20,  8.6),
]
CAM_TARGET_DROP = 1.7      # aim below the subject so it sits in the upper-middle of the frame

def cam_drop(i):
    """Less drop while underwater (frames ~245-440): subject centres, no huge empty blue below."""
    u = smooth((i - 230) / 60.0) * (1.0 - smooth((i - 440) / 60.0))
    return lerp(CAM_TARGET_DROP, 0.8, u)

def cam_params(i):
    for a, b in zip(CAM_KEYS, CAM_KEYS[1:]):
        if a[0] <= i <= b[0]:
            t = smooth((i - a[0]) / max(1, b[0] - a[0]))
            return tuple(lerp(a[k], b[k], t) for k in (1, 2, 3))
    return CAM_KEYS[-1][1:]

def subject_point(i):
    """What the camera follows: the car root (shell), pushed ahead along travel."""
    cs = car_state(i)
    return cs['pos']

def simulate_camera():
    tgt, cam = [], []
    cur = None
    for i in range(N_FRAMES + 1):
        s = subject_point(i)
        nxt = subject_point(min(i + 1, N_FRAMES))
        ahead = (s[0] + (nxt[0] - s[0]) * 12.0, s[1], s[2] + (nxt[2] - s[2]) * 6.0)
        want = (ahead[0], ahead[1], ahead[2] + 0.6 - cam_drop(i))
        if cur is None: cur = want
        cur = vlerp(cur, want, 0.10)
        tgt.append(cur)
        az, el, d = cam_params(i)
        a, e = math.radians(az), math.radians(el)
        off = (d * math.cos(e) * math.sin(a), -d * math.cos(e) * math.cos(a), d * math.sin(e))
        cam.append(vadd(cur, off))
    # glide home so the last frame equals the first (seamless loop)
    for i in range(N_FRAMES + 1):
        b = smooth((i - (T_RESET + 4)) / (N_FRAMES - (T_RESET + 4)))
        if b > 0:
            tgt[i] = vlerp(tgt[i], tgt[0], b)
            cam[i] = vlerp(cam[i], cam[0], b)
    return tgt, cam

# =============================================================================
# BLENDER HELPERS
# =============================================================================
def hexc(h, a=1.0):
    h = h.lstrip('#'); rgb = [int(h[k:k+2], 16) / 255.0 for k in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return (lin[0], lin[1], lin[2], a)

def _set_input(bsdf, names, value):
    for n in names:
        if n in bsdf.inputs:
            bsdf.inputs[n].default_value = value
            return n
    return None

def make_mat(name, hexcolor, rough=0.55, metal=0.0, alpha=1.0, unique=True):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get('Principled BSDF')
    b.inputs['Base Color'].default_value = hexc(hexcolor)
    b.inputs['Roughness'].default_value = rough
    _set_input(b, ['Metallic'], metal)
    if alpha < 1.0:
        b.inputs['Alpha'].default_value = alpha
        if hasattr(m, 'surface_render_method'):
            try: m.surface_render_method = 'BLENDED'
            except Exception: pass
        if hasattr(m, 'blend_method'):
            try: m.blend_method = 'BLEND'
            except Exception: pass
        if hasattr(m, 'use_backface_culling'): m.use_backface_culling = False
        if hasattr(m, 'show_transparent_back'):
            try: m.show_transparent_back = False
            except Exception: pass
    m.diffuse_color = hexc(hexcolor)
    return m

def emission_mat(name, hexcolor, strength=1.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    em = nt.nodes.new('ShaderNodeEmission'); out = nt.nodes.new('ShaderNodeOutputMaterial')
    em.inputs['Color'].default_value = hexc(hexcolor); em.inputs['Strength'].default_value = strength
    nt.links.new(em.outputs['Emission'], out.inputs['Surface'])
    return m

def link(obj, parent=None):
    bpy.context.scene.collection.objects.link(obj)
    if parent is not None: obj.parent = parent
    return obj

def add_empty(name, loc=(0, 0, 0), parent=None):
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = 'PLAIN_AXES'; e.empty_display_size = 0.2
    e.location = loc
    return link(e, parent)

def _finish_mesh(bm, mesh):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh); bm.free(); mesh.update()

def add_box(name, size, loc, mat, parent=None, rot=(0, 0, 0), bevel=0.02):
    mesh = bpy.data.meshes.new(name); bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    _finish_mesh(bm, mesh)
    o = bpy.data.objects.new(name, mesh); o.location = loc; o.rotation_euler = rot
    o.data.materials.append(mat)
    if bevel > 0:
        md = o.modifiers.new('Bevel', 'BEVEL'); md.width = min(bevel, min(size) * 0.45); md.segments = 2
    return link(o, parent)

def add_cyl(name, radius, depth, loc, mat, parent=None, rot=(0, 0, 0), verts=20, bevel=0.0):
    mesh = bpy.data.meshes.new(name); bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=verts, radius1=radius, radius2=radius, depth=depth)
    _finish_mesh(bm, mesh)
    o = bpy.data.objects.new(name, mesh); o.location = loc; o.rotation_euler = rot
    o.data.materials.append(mat)
    for p in o.data.polygons: p.use_smooth = verts > 8
    return link(o, parent)

def add_sphere(name, radius, loc, mat, parent=None, scale=(1, 1, 1), seg=16):
    mesh = bpy.data.meshes.new(name); bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=max(6, seg // 2), radius=radius)
    _finish_mesh(bm, mesh)
    o = bpy.data.objects.new(name, mesh); o.location = loc; o.scale = scale
    o.data.materials.append(mat)
    for p in o.data.polygons: p.use_smooth = True
    return link(o, parent)

def add_cone(name, r1, r2, depth, loc, mat, parent=None, seg=8):
    mesh = bpy.data.meshes.new(name); bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r1, radius2=r2, depth=depth)
    _finish_mesh(bm, mesh)
    o = bpy.data.objects.new(name, mesh); o.location = loc
    o.data.materials.append(mat)
    return link(o, parent)

def world_bbox(o):
    pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return mn, mx

def key(obj, prop, frame, value=None, index=-1):
    if value is not None: setattr(obj, prop, value)
    obj.keyframe_insert(data_path=prop, frame=frame, index=index)

def bf(i): return i + 1          # frame index -> Blender frame number

# =============================================================================
# BUILDERS
# =============================================================================
MATS = {}
def build_materials():
    MATS['grass'] = make_mat('Grass', '#6FAE4B', 0.95)
    MATS['dirt'] = make_mat('Dirt', '#A67C52', 0.95)
    MATS['concrete'] = make_mat('Concrete', '#B9B6AE', 0.9)
    MATS['sand'] = make_mat('LakeBed', '#8C7A5B', 0.95)
    MATS['water'] = make_mat('Water', '#2E9BD6', 0.08, alpha=0.5)
    MATS['wood'] = make_mat('Wood', '#8B5E3C', 0.85)
    MATS['trunk'] = make_mat('Trunk', '#6B4A2F', 0.9)
    MATS['leaf'] = make_mat('Leaf', '#3F8F46', 0.9)
    MATS['leaf2'] = make_mat('Leaf2', '#5BA650', 0.9)
    MATS['hill'] = make_mat('Hill', '#7DBB5A', 0.95)
    MATS['body'] = make_mat('CarBody', '#D9473B', 0.35, 0.1)
    MATS['trim'] = make_mat('Trim', '#2B2F36', 0.5, 0.2)
    MATS['glass'] = make_mat('Glass', '#9FD8F2', 0.05, alpha=0.45)
    MATS['rubber'] = make_mat('Rubber', '#1E1E22', 0.9)
    MATS['rim'] = make_mat('Rim', '#C9CED6', 0.3, 0.8)
    MATS['light'] = make_mat('Headlight', '#FFF1B0', 0.2)
    MATS['tape'] = make_mat('Tape', '#B8C0C8', 0.35, 0.4)
    MATS['floor'] = make_mat('Floor', '#4A4F57', 0.8)

def terrain_ribbon(name, x0, x1, y0, y1, mat, lift=0.0, nx=14):
    mesh = bpy.data.meshes.new(name); bm = bmesh.new()
    xs = [lerp(x0, x1, k / nx) for k in range(nx + 1)]
    for pts in (xs,):
        pass
    verts = [[bm.verts.new((x, y, terrain_z(x) + lift)) for y in (y0, y1)] for x in xs]
    for a, b in zip(verts, verts[1:]):
        bm.faces.new((a[0], b[0], b[1], a[1]))
    _finish_mesh(bm, mesh)
    o = bpy.data.objects.new(name, mesh); o.data.materials.append(mat)
    return link(o)

def build_environment():
    # land (flat) and ramp / lake bed (sloped, then flat)
    terrain_ribbon('Land', -60, 0, -40, 40, MATS['grass'], nx=2)
    ramp_xs = [0, 2, 4, 6, 8, 10, 12, BED_FLAT_X, 70]
    mesh = bpy.data.meshes.new('LakeBed'); bm = bmesh.new()
    rows = [[bm.verts.new((x, y, terrain_z(x))) for y in (-40, 40)] for x in ramp_xs]
    for a, b in zip(rows, rows[1:]): bm.faces.new((a[0], b[0], b[1], a[1]))
    _finish_mesh(bm, mesh)
    bed = bpy.data.objects.new('LakeBed', mesh); bed.data.materials.append(MATS['sand']); link(bed)
    # dirt road + concrete boat ramp (slightly lifted so they sit on the ground)
    terrain_ribbon('DirtRoad', -60, 0, -2.4, 2.4, MATS['dirt'], lift=0.01, nx=2)
    ramp = terrain_ribbon('ConcreteRamp', 0, BED_FLAT_X, -2.4, 2.4, MATS['concrete'], lift=0.015, nx=14)
    # water plane (land covers it where terrain > 0)
    mesh = bpy.data.meshes.new('Water'); bm = bmesh.new()
    v = [bm.verts.new(c) for c in ((-6, -40, 0), (80, -40, 0), (80, 40, 0), (-6, 40, 0))]
    bm.faces.new(v); _finish_mesh(bm, mesh)
    w = bpy.data.objects.new('Water', mesh); w.data.materials.append(MATS['water']); link(w)
    w.visible_shadow = False   # transparent surface must not shadow the bed/car below it
    if hasattr(MATS['water'], 'shadow_method'): MATS['water'].shadow_method = 'NONE'  # EEVEE: else it casts an opaque shadow
    # fence posts + rails along the road
    for side in (-1, 1):
        for k in range(10):
            x = -34 + k * 3.2
            add_box(f'Post_{side}_{k}', (0.15, 0.15, 1.0), (x, side * 4.2, START_Z + 0.5), MATS['wood'], bevel=0.02)
        add_box(f'Rail_{side}', (32.0, 0.08, 0.1), (-18.4, side * 4.2, START_Z + 0.85), MATS['wood'], bevel=0.01)
    # rolling low-poly hills (backdrop) and trees (seeded)
    for k in range(9):
        r = rng.uniform(5, 10)
        add_sphere(f'Hill_{k}', 1.0, (rng.uniform(-40, 30), rng.choice((-1, 1)) * rng.uniform(22, 34), START_Z - 1.5),
                   MATS['hill'], scale=(r * 1.6, r, r * 0.55), seg=12)
    for k in range(26):
        x = rng.uniform(-48, -9); y = rng.choice((-1, 1)) * rng.uniform(7, 20)
        h = rng.uniform(1.6, 2.8)
        add_cyl(f'Trunk_{k}', 0.12, h * 0.4, (x, y, START_Z + h * 0.2), MATS['trunk'], verts=6)
        add_cone(f'Leaf_{k}', h * 0.38, 0.02, h, (x, y, START_Z + h * 0.4 + h * 0.5), MATS['leaf' if k % 2 else 'leaf2'])

def build_car():
    root = add_empty('Rig_Root', (START_X, 0, START_Z))
    base = add_empty('Assembly_Base', parent=root)
    body, trim, glass = MATS['body'], MATS['trim'], MATS['glass']
    solids = []
    # floor + bulkhead + bumpers + trunk deck
    add_box('Floor', (4.2, 1.8, 0.06), (0, 0, 0.53), MATS['floor'], base)
    add_box('Firewall', (0.06, 1.8, 0.5), (0.70, 0, 0.81), body, base)
    add_box('BumperF', (0.25, 1.9, 0.3), (2.2, 0, 0.72), trim, base)
    add_box('BumperR', (0.25, 1.9, 0.3), (-2.2, 0, 0.72), trim, base)
    add_box('TrunkDeck', (1.2, 1.8, 0.06), (-1.5, 0, 1.05), body, base)
    add_box('TrunkWallF', (0.06, 1.8, 0.5), (-0.9, 0, 0.81), body, base)
    # side panels: fenders, two doors per side, rear quarters; B-pillar between doors
    for sy in (-1, 1):
        y = sy * 0.95
        add_box(f'FenderF_{sy}', (1.15, 0.08, 0.5), (1.55, y, 0.80), body, base)
        add_box(f'QuarterR_{sy}', (1.15, 0.08, 0.5), (-1.55, y, 0.80), body, base)
        add_box(f'DoorF_{sy}', (0.86, 0.08, 0.5), (0.275, y, 0.80), body, base)
        add_box(f'DoorR_{sy}', (0.86, 0.08, 0.5), (-0.575, y, 0.80), body, base)
        add_box(f'BPillar_{sy}', (0.1, 0.1, 0.5), (-0.15, y, 1.3), trim, base)
        add_cyl(f'Headlight_{sy}', 0.12, 0.08, (2.30, sy * 0.62, 0.78), MATS['light'], base, rot=(0, math.pi / 2, 0), verts=12)
    # A/C pillars and roof
    for sy in (-1, 1):
        add_box(f'APillar_{sy}', (0.08, 0.08, 0.58), (0.62, sy * 0.92, 1.30), trim, base, rot=(0, -0.35, 0))
        add_box(f'CPillar_{sy}', (0.08, 0.08, 0.58), (-1.0, sy * 0.92, 1.30), trim, base, rot=(0, 0.30, 0))
    roof = add_box('Roof', (1.5, 2.0, 0.07), (-0.2, 0, 1.58), body, base)
    # hood on a hinge
    hinge = add_empty('Hood_Hinge', (0.75, 0, 1.05), base)
    add_box('Hood', (1.45, 1.86, 0.07), (0.725, 0, 0.0), body, hinge)
    # steering wheel (small, real object so it shows when the roof is gone)
    add_cyl('SteeringWheel', 0.17, 0.03, (0.40, -0.40, 1.05), trim, base, rot=(0, 1.0, 0), verts=16)
    # tape strips on every door seam (scale 0 until applied)
    tape = []
    for sy in (-1, 1):
        y = sy * 1.01
        for nm, x in (('F', 0.70), ('M', -0.15), ('R', -1.0)):
            tape.append(add_box(f'Tape_{nm}_{sy}', (0.07, 0.015, 0.56), (x, y, 0.80), MATS['tape'], base, bevel=0.0))
        tape.append(add_box(f'Tape_Top_{sy}', (1.95, 0.015, 0.07), (-0.15, y, 1.0), MATS['tape'], base, bevel=0.0))
        tape.append(add_box(f'Tape_Bot_{sy}', (1.95, 0.015, 0.07), (-0.15, y, 0.58), MATS['tape'], base, bevel=0.0))
    return root, base, hinge, roof, tape

def build_part_groups():
    """Each ejectable is a top-level Empty (origin at its bottom) whose pose is keyed in world space."""
    groups = {}
    # ---- engine block (heavy iron)
    g = add_empty('Part_Engine'); groups['Engine'] = g
    iron = make_mat('Iron', '#4C4F57', 0.45, 0.85)
    add_box('EngineBlock', (0.80, 0.62, 0.42), (0, 0, 0.21), iron, g, bevel=0.03)
    add_box('EngineHead', (0.70, 0.55, 0.10), (0, 0, 0.47), make_mat('IronHead', '#6A6E78', 0.4, 0.8), g, bevel=0.02)
    for k, x in enumerate((-0.25, 0.0, 0.25)):
        add_cyl(f'Exhaust_{k}', 0.05, 0.35, (x, 0.34, 0.30), make_mat(f'Pipe_{k}', '#7A5A44', 0.5, 0.6), g, verts=10)
    add_cyl('Pulley', 0.12, 0.06, (0.43, 0, 0.25), make_mat('PulleyMat', '#2B2F36', 0.5, 0.6), g, rot=(0, math.pi / 2, 0), verts=14)
    # ---- seats
    seat_fab = '#8C3B2A'
    for nm, w in (('SeatL', 0.5), ('SeatR', 0.5), ('SeatBench', 1.2)):
        g = add_empty('Part_' + nm); groups[nm] = g
        m = make_mat(nm + 'Fab', seat_fab, 0.85)
        add_box(nm + '_Base', (0.5, w, 0.2), (0, 0, 0.10), m, g, bevel=0.04)
        add_box(nm + '_Back', (0.12, w, 0.55), (-0.2, 0, 0.45), m, g, bevel=0.04)
        if nm != 'SeatBench':
            add_box(nm + '_Head', (0.1, 0.22, 0.14), (-0.2, 0, 0.78), m, g, bevel=0.03)
    # ---- glass (origin at pane centre)
    def pane(nm, size, rot=(0, 0, 0)):
        g = add_empty('Part_' + nm); groups[nm] = g
        add_box(nm + '_Pane', size, (0, 0, 0), make_mat(nm + 'Glass', '#9FD8F2', 0.05, alpha=0.45), g, rot=rot, bevel=0.0)
    pane('GlassWS', (0.04, 1.72, 0.5), (0, -0.35, 0))
    pane('GlassRear', (0.04, 1.72, 0.5), (0, 0.30, 0))
    for nm in ('GlassFL', 'GlassFR'): pane(nm, (0.72, 0.03, 0.46))
    for nm in ('GlassRL', 'GlassRR'): pane(nm, (0.72, 0.03, 0.46))
    # ---- frame + axles + wheels (origin at ground under the car centre)
    g = add_empty('Part_Frame'); groups['Frame'] = g
    iron2 = make_mat('FrameIron', '#3A3D44', 0.5, 0.8)
    for sy in (-1, 1):
        add_box(f'Rail_{sy}', (4.0, 0.14, 0.14), (0, sy * 0.62, 0.40), iron2, g, bevel=0.02)
    for k, x in enumerate((-1.4, 0.0, 1.4)):
        add_box(f'Cross_{k}', (0.12, 1.4, 0.10), (x, 0, 0.40), iron2, g, bevel=0.015)
    wheels = []
    for ax in (1.4, -1.4):
        add_cyl(f'Axle_{ax}', 0.05, 2.34, (ax, 0, 0.42), iron2, g, rot=(math.pi / 2, 0, 0), verts=10)
        for sy in (-1, 1):
            w = add_empty(f'Wheel_{ax}_{sy}', (ax, sy * 1.16, 0.42), g)
            add_cyl(f'Tire_{ax}_{sy}', 0.42, 0.30, (0, 0, 0), MATS['rubber'], w, rot=(math.pi / 2, 0, 0), verts=18)
            add_cyl(f'Rim_{ax}_{sy}', 0.24, 0.32, (0, 0, 0), MATS['rim'], w, rot=(math.pi / 2, 0, 0), verts=12)
            wheels.append(w)
    # ---- rubber duck: the mundane catch (hidden until it lands)
    d = add_empty('Part_Duck'); groups['Duck'] = d
    ym = make_mat('DuckYellow', '#FFD23F', 0.5); om = make_mat('DuckBeak', '#FF8C1A', 0.5)
    add_sphere('DuckBody', 0.22, (0, 0, 0.18), ym, d, scale=(1.2, 0.9, 0.85))
    add_sphere('DuckHead', 0.13, (0.18, 0, 0.40), ym, d)
    add_cone('DuckBeak', 0.05, 0.01, 0.12, (0.32, 0, 0.40), om, d, seg=8).rotation_euler = (0, math.pi / 2, 0)
    add_sphere('DuckEye', 0.025, (0.26, 0.085, 0.44), MATS['trim'], d, seg=8)
    add_sphere('DuckEye2', 0.025, (0.26, -0.085, 0.44), MATS['trim'], d, seg=8)
    return groups, wheels

def tint_mats(objs):
    """Give each mesh a unique material copy so amber highlights don't leak onto shared materials."""
    out = []
    for o in objs:
        if o.type == 'MESH' and o.data.materials:
            m = o.data.materials[0]
            if not m.get('tinted'):                      # copy once; later highlights reuse the copy
                m = m.copy(); m['tinted'] = True; o.data.materials[0] = m
            out.append(m)
    return out

def meshes_under(obj):
    res = []
    for c in obj.children_recursive:
        if c.type == 'MESH': res.append(c)
    if obj.type == 'MESH': res.append(obj)
    return res

def highlight(objs, f0, hold=18, fade=15):
    """Amber tint (and a little emission) on f0, held, then eased back over `fade` frames (~0.5 s)."""
    amber = hexc(AMBER)
    for m in tint_mats([o for ob in objs for o in meshes_under(ob)]):
        b = m.node_tree.nodes.get('Principled BSDF')
        base = tuple(b.inputs['Base Color'].default_value)
        ecol = 'Emission Color' if 'Emission Color' in b.inputs else ('Emission' if 'Emission' in b.inputs else None)
        estr = 'Emission Strength' if 'Emission Strength' in b.inputs else None
        def set_state(frame, t):
            b.inputs['Base Color'].default_value = tuple(lerp(base[k], amber[k], t) for k in range(4))
            b.inputs['Base Color'].keyframe_insert('default_value', frame=bf(frame))
            if ecol and estr:
                b.inputs[ecol].default_value = amber
                b.inputs[estr].default_value = 0.9 * t
                b.inputs[estr].keyframe_insert('default_value', frame=bf(frame))
        set_state(f0 - 1, 0.0); set_state(f0, 1.0); set_state(f0 + hold, 1.0); set_state(f0 + hold + fade, 0.0)

def setup_lighting_and_camera():
    scene = bpy.context.scene
    sun = bpy.data.lights.new('Sun', 'SUN'); sun.energy = 3.6; sun.color = (1.0, 0.95, 0.85)
    if hasattr(sun, 'angle'): sun.angle = math.radians(3)
    so = bpy.data.objects.new('Sun', sun); so.rotation_euler = (math.radians(48), math.radians(8), math.radians(30))
    link(so)
    world = bpy.data.worlds.new('World'); world.use_nodes = True
    bg = world.node_tree.nodes.get('Background')
    bg.inputs['Color'].default_value = hexc('#8EC5EE'); bg.inputs['Strength'].default_value = 1.1
    scene.world = world
    cam_data = bpy.data.cameras.new('Cam')
    cam_data.lens = 35; cam_data.sensor_fit = 'HORIZONTAL'; cam_data.sensor_width = 36
    cam_data.clip_start = 0.1; cam_data.clip_end = 300
    cam = bpy.data.objects.new('Camera', cam_data); link(cam)
    target = add_empty('Cam_Target')
    c = cam.constraints.new('TRACK_TO'); c.target = target
    c.track_axis = 'TRACK_NEGATIVE_Z'; c.up_axis = 'UP_Y'
    scene.camera = cam
    return cam, target

def build_captions(cam):
    """Lower-third captions parented to the camera: white text, dark outline, key words amber."""
    holder = add_empty('Captions', (0, 0, 0), cam)
    white = emission_mat('CapWhite', '#FFFFFF', 1.0); amber = emission_mat('CapAmber', AMBER, 1.0)
    black = emission_mat('CapBlack', '#050505', 1.0)
    for m in (white, amber, black):
        if hasattr(m, 'shadow_method'): m.shadow_method = 'NONE'   # no ghost text shadow on terrain/water
    CAPS = [  # (start i, end i, text, amber words)
        (4,   64,  "TAPE THE DOORS SHUT", ["TAPE"]),
        (64,  118, "YOU'VE GOT A BOAT", ["BOAT"]),
        (118, 168, "A BAD ONE.", ["BAD"]),
        (168, 238, "IT SINKS LIKE A ROCK", ["ROCK"]),
        (238, 296, "A CAR IS MOSTLY HEAVY IRON", ["IRON"]),
        (300, 338, "OUT GOES THE ENGINE BLOCK", ["ENGINE"]),
        (338, 380, "THE SEATS", ["SEATS"]),
        (380, 424, "THE GLASS", ["GLASS"]),
        (424, 540, "EVEN THE FRAME", ["FRAME"]),
        (545, 640, "NOW IT FLOATS. SORT OF.", ["FLOATS"]),
    ]
    def mk(name, text, mats, outline, amber_words):
        cu = bpy.data.curves.new(name, 'FONT'); cu.body = text
        fit = min(1.0, 19.0 / max(1, len(text)))   # long lines shrink so they never clip the frame edges
        cu.align_x = 'CENTER'; cu.size = 0.09 * fit; cu.extrude = 0.0   # 0.3x size at 0.3x distance = same on-screen size
        if outline: cu.bevel_depth = 0.0084 * fit
        for m in mats: cu.materials.append(m)
        if amber_words:
            idx = 0
            for w in text.split(' '):
                if any(a in w for a in amber_words):
                    for k in range(idx, idx + len(w)):
                        cu.body_format[k].material_index = 1
                idx += len(w) + 1
        o = bpy.data.objects.new(name, cu); link(o, holder)
        return o
    for n, (a, b, text, words) in enumerate(CAPS):
        front = mk(f'Cap_{n}', text, [white, amber], False, words)
        back = mk(f'CapOutline_{n}', text, [black], True, None)
        front.location = (0, -0.615, -1.2); back.location = (0, -0.615, -1.209)  # 1.2 m from camera: terrain/water can never cut through
        for o in (front, back):
            for vis in ('visible_shadow', 'visible_glossy', 'visible_diffuse',
                        'visible_transmission', 'visible_volume_scatter'):
                if hasattr(o, vis): setattr(o, vis, False)   # no ghost reflection/shadow of the text
            for f, hide in ((a - 1, True), (a, False), (b, False), (b + 1, True)):
                o.hide_render = hide; o.keyframe_insert('hide_render', frame=bf(f))
                o.hide_viewport = hide; o.keyframe_insert('hide_viewport', frame=bf(f))
    # FOLEY cue list is kept as comments throughout animate_beats().

# =============================================================================
# ANIMATION
# =============================================================================
def apply_pose(obj, pos, euler, scale, i):
    obj.location = pos; obj.rotation_euler = euler; obj.scale = (scale, scale, scale)
    obj.keyframe_insert('location', frame=bf(i))
    obj.keyframe_insert('rotation_euler', frame=bf(i))
    obj.keyframe_insert('scale', frame=bf(i))

def animate_beats(root, base, hinge, roof, tape, groups, wheels, cam, target):
    tgt, camp = simulate_camera()
    spin = {}                                    # wheel spin angle accumulates from distance rolled
    duck_land = (-1.8, 0.0, 1.62)   # ON TOP of the slid-back roof panel (roof centre x=-1.8, top z~1.62)
    print(f"[beats] keyframing {N_FRAMES} frames ...")
    t0 = time.time()
    for i in range(N_FRAMES):
        s = pop_scale(i)
        cs = car_state(i)
        # --- car root + camera
        apply_pose(root, cs['pos'], cs['rot'], s, i)
        target.location = tgt[i]; target.keyframe_insert('location', frame=bf(i))
        cam.location = camp[i]; cam.keyframe_insert('location', frame=bf(i))
        # --- ejectables (world-space poses; attached ones follow the car exactly)
        for name, g in groups.items():
            if name == 'Duck':
                continue
            pos, ang = part_state(name, i)
            apply_pose(g, pos, ang, s, i)
        # --- duck: drops in from above (car-local), then rides the shell
        if i < T_DUCK0 or i >= T_RESET:
            dpos = vadd(cs['pos'], rot_apply(cs['rot'], (duck_land[0], duck_land[1], 6.0))); dscale = 0.0
            if i >= T_RESET: dscale = 0.0
        else:
            k = clamp((i - T_DUCK0) / (T_DUCK1 - T_DUCK0))
            loc = (duck_land[0], 0.0, lerp(duck_land[2] + 5.0, duck_land[2], ease_out_back(k, 1.1) if k < 1 else 1.0))
            dpos = vadd(cs['pos'], rot_apply(cs['rot'], loc)); dscale = pop_scale(i) * 1.7   # payoff-sized duck
        apply_pose(groups['Duck'], dpos, cs['rot'], dscale, i)
        # --- wheels: spin from distance rolled
        for w in wheels:
            w.rotation_euler = (0, travel_distance(i) / 0.42, 0)
            w.keyframe_insert('rotation_euler', frame=bf(i))
        # --- hood hinge: closed -> open (overshoot) -> stays open until reset
        if i < T_HOOD0 or i >= T_RESET: ha = 0.0
        else: ha = -1.15 * ease_out_back((i - T_HOOD0) / (T_HOOD1 - T_HOOD0), 1.4)
        hinge.rotation_euler = (0, ha, 0); hinge.keyframe_insert('rotation_euler', frame=bf(i))
        # --- roof slides back over the trunk, stays off (FOLEY: slide scrape 336-352)
        rx = -0.2 if (i < T_ROOF0 or i >= T_RESET) else lerp(-0.2, -1.8, smooth((i - T_ROOF0) / (T_ROOF1 - T_ROOF0)))
        roof.location = (rx, 0, 1.58); roof.keyframe_insert('location', frame=bf(i))
        # --- tape strips pop on (FOLEY: tape rip 6-54), scale 0 -> 1 with a stagger
        for n, t in enumerate(tape):
            if i >= T_RESET: ts = 0.0
            else: ts = clamp(ease_out_back((i - (T_TAPE0 + n * 4)) / 8.0, 1.5), 0.0, 1.2)
            t.scale = (ts, ts, ts); t.keyframe_insert('scale', frame=bf(i))
    print(f"[beats] done in {time.time()-t0:.1f}s")

    # ---- water clarity: fade the blue wash out while the car is underwater (parts must read),
    #      restore it for the surface/payoff beats so the lake still reads as water.
    wbsdf = MATS['water'].node_tree.nodes.get('Principled BSDF')
    spec = next((wbsdf.inputs[n] for n in ('Specular IOR Level', 'Specular') if n in wbsdf.inputs), None)
    for f, a, rough, sp in ((0, 0.5, 0.08, 0.5), (200, 0.5, 0.08, 0.5), (260, 0.10, 0.7, 0.0),
                            (440, 0.10, 0.7, 0.0), (510, 0.5, 0.08, 0.5), (N_FRAMES - 1, 0.5, 0.08, 0.5)):
        wbsdf.inputs['Alpha'].default_value = a
        wbsdf.inputs['Alpha'].keyframe_insert('default_value', frame=bf(f))
        wbsdf.inputs['Roughness'].default_value = rough
        wbsdf.inputs['Roughness'].keyframe_insert('default_value', frame=bf(f))
        if spec is not None:
            spec.default_value = sp
            spec.keyframe_insert('default_value', frame=bf(f))

    # ---- amber highlights (tint only while a part's role is being shown)
    highlight(tape, T_TAPE0 + 8, hold=40, fade=15)
    highlight([groups['Engine']], T_IRON0 + 3, hold=40, fade=15)
    highlight([groups['Frame']], T_IRON0 + 18, hold=30, fade=15)
    for name, f in (("Engine", PARTS["Engine"]["eject"]), ("SeatL", 348), ("SeatR", 358), ("SeatBench", 368)):
        highlight([groups[name]], f - 2, hold=6, fade=12)

    # ---- bubbles and splash (small spheres, seeded) --------------------------------------
    # FOLEY: splash at i=142 (nose hits water), gurgling 165-245 while sinking, glug bubbles 305-440,
    #        clank/thud each time an iron part lands (engine ~340, frame ~470), pop-in whoosh at 735.
    bub = MATS['water']
    bubm = make_mat('Bubble', '#E8F6FF', 0.1, alpha=0.55)
    brng = random.Random(SEED + 1)
    for n in range(16):
        fb = int(brng.uniform(160, 440)); life = int(brng.uniform(50, 80))
        ox, oy = brng.uniform(-1.5, 1.5), brng.uniform(-0.9, 0.9)
        r = brng.uniform(0.05, 0.12)
        o = add_sphere(f'Bubble_{n}', r, (0, 0, 0), bubm, seg=8)
        for i in range(max(0, fb - 1), min(N_FRAMES, fb + life + 1)):
            k = clamp((i - fb) / life)
            cs = car_state(min(fb, T_RESET - 1))
            p = (cs['pos'][0] + ox, cs['pos'][1] + oy, cs['pos'][2] + 0.8 + k * (abs(cs['pos'][2]) + 0.8))
            sc = 0.0 if (i < fb or i >= fb + life) else smooth(k * 6) * (1 - smooth((k - 0.9) * 10))
            o.location = p; o.scale = (sc, sc, sc)
            o.keyframe_insert('location', frame=bf(i)); o.keyframe_insert('scale', frame=bf(i))
    for n in range(10):
        o = add_sphere(f'Splash_{n}', 0.10, (0, 0, 0), make_mat(f'SplashM{n}', '#F2FAFF', 0.1, alpha=0.8), seg=8)
        ang = n / 10 * math.tau; vx = math.cos(ang) * 1.6; vy = math.sin(ang) * 1.6
        for i in range(138, 175):
            k = (i - 142) / FPS
            if k < 0: sc = 0.0
            else:
                sc = 1.0 - smooth((k - 0.45) / 0.35)
            px = 1.8 + vx * max(k, 0); py = vy * max(k, 0); pz = 0.0 + 3.2 * max(k, 0) - 4.9 * max(k, 0) ** 2
            o.location = (px, py, max(pz, 0.0)); o.scale = (sc, sc, sc)
            o.keyframe_insert('location', frame=bf(i)); o.keyframe_insert('scale', frame=bf(i))
        o.scale = (0, 0, 0); o.keyframe_insert('scale', frame=bf(175))
        o.scale = (0, 0, 0); o.keyframe_insert('scale', frame=bf(137))

# =============================================================================
# RENDER SETUP, CHECKS, CLI
# =============================================================================
def configure_render(scale_pct, samples, out_dir):
    sc = bpy.context.scene
    for name in ('BLENDER_EEVEE_NEXT', 'BLENDER_EEVEE'):      # 4.2+ vs 4.0-4.1 / 5.x naming
        try: sc.render.engine = name; break
        except TypeError: continue
    if hasattr(sc, 'eevee'):
        for attr in ('taa_render_samples',):
            if hasattr(sc.eevee, attr): setattr(sc.eevee, attr, samples)
        for attr, val in (('use_soft_shadows', True), ('use_gtao', True), ('use_raytracing', False)):
            if hasattr(sc.eevee, attr):
                try: setattr(sc.eevee, attr, val)
                except Exception: pass
    sc.render.resolution_x = RES_X; sc.render.resolution_y = RES_Y
    sc.render.resolution_percentage = scale_pct
    sc.render.fps = FPS; sc.frame_start = 1; sc.frame_end = N_FRAMES
    try: sc.view_settings.view_transform = 'Standard'
    except Exception: pass
    sc.render.image_settings.file_format = 'PNG'
    sc.render.filepath = os.path.join(out_dir, 'frame_')

def bounds_report(base, groups):
    """Spatial sanity: nothing must hide fully inside another solid, and every part has real size."""
    solids = [o for o in base.children_recursive if o.type == 'MESH' and o.name in
              ('Floor', 'BumperF', 'BumperR', 'Roof', 'Hood', 'TrunkDeck')]
    bpy.context.view_layer.update()
    ok = True
    for name, g in groups.items():
        if max(g.scale) < 1e-6:      # hidden until its beat (e.g. duck): measure at unit scale
            g.scale = (1.0, 1.0, 1.0); bpy.context.view_layer.update()
        meshes = meshes_under(g)
        if not meshes: print(f"[check] WARN {name}: no meshes"); ok = False; continue
        mins = Vector((1e9,) * 3); maxs = Vector((-1e9,) * 3)
        for m in meshes:
            a, b = world_bbox(m)
            mins = Vector((min(mins[k], a[k]) for k in range(3))); maxs = Vector((max(maxs[k], b[k]) for k in range(3)))
        if min(maxs - mins) <= 1e-4: print(f"[check] WARN {name}: zero-thickness bounds"); ok = False
        for s in solids:
            a, b = world_bbox(s)
            if all(a[k] <= mins[k] and maxs[k] <= b[k] for k in range(3)):
                print(f"[check] WARN {name} lies inside solid {s.name}"); ok = False
    print("[check] bounds OK" if ok else "[check] bounds need attention")

def render_still(sec, out_dir, tag):
    sc = bpy.context.scene
    sc.frame_set(bf(int(round(sec * FPS))))
    sc.render.filepath = os.path.join(out_dir, f'still_{tag}.png')
    bpy.ops.render.render(write_still=True)
    print(f"[still] {sc.render.filepath}")

def main():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument('--still', type=float); ap.add_argument('--beats', action='store_true')
    ap.add_argument('--render', action='store_true'); ap.add_argument('--scale', type=int)
    ap.add_argument('--samples', type=int); ap.add_argument('--out', default='./out')
    ap.add_argument('--voice', default=None)
    ap.add_argument('--frames', nargs=2, type=int, metavar=('START', 'END'),
                    help='render Blender frames START..END as frame_####.png into --out (final settings)')
    a, _ = ap.parse_known_args(argv)
    os.makedirs(a.out, exist_ok=True)
    scale = a.scale or (PREVIEW_SCALE if RENDER_PREVIEW else FINAL_SCALE)
    samples = a.samples or (PREVIEW_SAMPLES if RENDER_PREVIEW else FINAL_SAMPLES)
    if a.frames:                       # chunk workers always render final quality unless told otherwise
        if a.scale is None: scale = FINAL_SCALE
        if a.samples is None: samples = FINAL_SAMPLES
        if not (1 <= a.frames[0] <= a.frames[1] <= N_FRAMES):
            ap.error(f'--frames must satisfy 1 <= START <= END <= {N_FRAMES}')

    bpy.ops.wm.read_factory_settings(use_empty=True)
    try: bpy.context.preferences.edit.keyframe_new_interpolation_type = 'LINEAR'
    except Exception: pass
    build_materials()
    build_environment()
    root, base, hinge, roof, tape = build_car()
    groups, wheels = build_part_groups()
    cam, target = setup_lighting_and_camera()
    build_captions(cam)
    animate_beats(root, base, hinge, roof, tape, groups, wheels, cam, target)
    configure_render(scale, samples, a.out)
    bounds_report(base, groups)

    if a.voice and os.path.exists(a.voice):                    # retime hint only; sync is done in the edit
        print(f"[voice] {a.voice} supplied - beats are at 30 fps; stretch T_* constants to its length if needed")
    if not a.frames:                   # chunk workers don't need (or want) a .blend in the frames dir
        blend = os.path.join(a.out, 'car_boat_short.blend')
        bpy.ops.wm.save_as_mainfile(filepath=blend); print(f"[save] {blend}")

    t = time.time()
    if a.still is not None:
        render_still(a.still, a.out, f"{a.still:05.2f}s")
    if a.beats:                                                # one still per beat
        for sec in (1.0, 2.8, 4.5, 6.5, 8.5, 10.4, 12.5, 14.2, 16.5, 19.5, 22.0, 25.8):
            render_still(sec, a.out, f"beat_{sec:05.2f}s")
    if a.render:
        bpy.ops.render.render(animation=True)
    if a.frames:
        for f in range(a.frames[0], a.frames[1] + 1):
            sc = bpy.context.scene
            sc.frame_set(f)
            sc.render.filepath = os.path.join(a.out, f'frame_{f:04d}.png')
            bpy.ops.render.render(write_still=True)
            print(f"[frame] {sc.render.filepath}")
    if a.still is not None or a.beats or a.render or a.frames:
        print(f"[time] render {time.time()-t:.1f}s")

if __name__ == '__main__':
    main()

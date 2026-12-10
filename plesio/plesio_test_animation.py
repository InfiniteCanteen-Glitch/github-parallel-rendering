"""
PLESIO'S BAY - Blender test animation (12 s, 288 frames @ 24 fps, vertical 1080x1920)
=====================================================================================
Same look as the still frames: flat two-tone toon shading, black ink outlines (inverted hull),
dawn palette, teal sea, volcano island with ash plume, spotted plesiosaur with a cream belly,
leaping ichthyosaurs and gliding pterosaurs.

HOW TO RUN (Blender 3.6 / 4.x / 5.x, written against the stable bpy API, not run inside Blender by the author):
  A) In Blender: Scripting tab -> Open this file -> Run Script (Alt+P).
     The 3 camera shots switch automatically (cameras are bound to timeline markers).
     Render > Render Animation (Ctrl+F12).
  B) Headless:  blender -b -P plesio_test_animation.py -a
     (renders the animation to the OUTPUT_PATH below)

TUNING: see the CONFIG block right under this docstring.
Shots:  frames   1- 96  low-angle close-up of the head (hook)
        frames  97-192  wide from the beach: volcano, leaping ichthyosaurs, pterosaurs
        frames 193-288  descending aerial view of the swimming plesiosaur and its wake
"""
import bpy
import bmesh
import math
import os
import random
import tempfile
from mathutils import Vector, Quaternion

# ----------------------------------------------------------------------------- CONFIG
FPS = 24
SECONDS = 12
END = FPS * SECONDS            # 288
RES_X, RES_Y = 1080, 1920
RES_PERCENT = 50               # 50 = quick test (540x960). Set 100 for full 1080x1920.
SAMPLES = 24                   # EEVEE render samples
INK = True                     # black outlines on/off
SAVE_BLEND = True              # also save plesio_test.blend next to this script
S = 1.5                        # plesiosaur scale

try:
    HERE = os.path.dirname(os.path.abspath(__file__))
except NameError:              # run from Blender's text editor
    HERE = bpy.path.abspath("//") if bpy.data.filepath else tempfile.gettempdir()
OUTPUT_PATH = os.path.join(HERE, "plesio_test.mp4")

random.seed(7)

# ----------------------------------------------------------------------------- small helpers
def lin(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hexcol(h, a=1.0):
    h = h.lstrip("#")
    r, g, b = [int(h[i:i + 2], 16) for i in (0, 2, 4)]
    return (lin(r), lin(g), lin(b), a)


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def smooth(t):
    t = clamp(t)
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


def lerp3(a, b, t):
    return (lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t))


def reset_scene():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.armatures, bpy.data.lights, bpy.data.cameras):
        for b in list(coll):
            coll.remove(b)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)


def link(obj):
    bpy.context.collection.objects.link(obj)
    return obj


# ----------------------------------------------------------------------------- materials (toon + ink)
def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    return m, nt.nodes, nt.links


def toon_mat(name, color=(1, 1, 1, 1), builder=None, shade=(0.52, 0.6, 0.78, 1.0), split=0.42):
    """Diffuse -> Shader to RGB -> 2-step constant ramp -> x base colour -> Emission (the flat storybook look)."""
    m, N, L = new_mat(name)
    out = N.new("ShaderNodeOutputMaterial")
    emi = N.new("ShaderNodeEmission")
    dif = N.new("ShaderNodeBsdfDiffuse")
    s2r = N.new("ShaderNodeShaderToRGB")
    ramp = N.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = shade
    ramp.color_ramp.elements[1].position = split
    ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
    mix = N.new("ShaderNodeMixRGB")
    mix.blend_type = "MULTIPLY"
    mix.inputs[0].default_value = 1.0
    L.new(dif.outputs["BSDF"], s2r.inputs["Shader"])
    L.new(s2r.outputs["Color"], ramp.inputs["Fac"])
    L.new(ramp.outputs["Color"], mix.inputs[1])
    if builder is None:
        mix.inputs[2].default_value = color
    else:
        builder(N, L, mix.inputs[2])
    L.new(mix.outputs["Color"], emi.inputs["Color"])
    L.new(emi.outputs["Emission"], out.inputs["Surface"])
    return m


def flat_emit_mat(name, color=None, builder=None, strength=1.0):
    m, N, L = new_mat(name)
    out = N.new("ShaderNodeOutputMaterial")
    emi = N.new("ShaderNodeEmission")
    emi.inputs["Strength"].default_value = strength
    if builder is None:
        emi.inputs["Color"].default_value = color
    else:
        builder(N, L, emi.inputs["Color"])
    L.new(emi.outputs["Emission"], out.inputs["Surface"])
    return m


def ink_mat():
    m = flat_emit_mat("Ink", color=(0.015, 0.012, 0.025, 1.0))
    m.use_backface_culling = True      # inverted hull: only the far side of the shell shows
    return m


INK_MAT = None


def ramp_builder(stops, value_fn, interp="CONSTANT"):
    """colour ramp driven by value_fn(N, L) -> a float output socket in 0..1"""
    def build(N, L, sock):
        ramp = N.new("ShaderNodeValToRGB")
        ramp.color_ramp.interpolation = interp
        cr = ramp.color_ramp
        cr.elements[0].position, cr.elements[0].color = stops[0]
        cr.elements[1].position, cr.elements[1].color = stops[-1]
        for pos, col in stops[1:-1]:
            e = cr.elements.new(pos)
            e.color = col
        L.new(value_fn(N, L), ramp.inputs["Fac"])
        L.new(ramp.outputs["Color"], sock)
    return build


def pos_axis_value(axis, mul, add=0.0):
    def fn(N, L):
        geo = N.new("ShaderNodeNewGeometry")
        sep = N.new("ShaderNodeSeparateXYZ")
        L.new(geo.outputs["Position"], sep.inputs["Vector"])
        m = N.new("ShaderNodeMath")
        m.operation = "MULTIPLY_ADD"
        m.inputs[1].default_value = mul
        m.inputs[2].default_value = add
        L.new(sep.outputs[axis], m.inputs[0])
        return m.outputs["Value"]
    return fn


def skin_builder(back, belly, spot, spots=True, uv_scale=(3.0, 9.0, 1.0)):
    """back colour on top, hard cream belly where the world normal points down, optional voronoi spots on the UVs"""
    def build(N, L, sock):
        geo = N.new("ShaderNodeNewGeometry")
        sep = N.new("ShaderNodeSeparateXYZ")
        L.new(geo.outputs["Normal"], sep.inputs["Vector"])
        isb = N.new("ShaderNodeMath")
        isb.operation = "LESS_THAN"
        isb.inputs[1].default_value = -0.06
        L.new(sep.outputs["Z"], isb.inputs[0])
        base = N.new("ShaderNodeMixRGB")
        base.inputs[1].default_value = back
        base.inputs[2].default_value = belly
        L.new(isb.outputs["Value"], base.inputs[0])
        if not spots:
            L.new(base.outputs["Color"], sock)
            return
        uvn = N.new("ShaderNodeUVMap")
        mp = N.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = uv_scale
        L.new(uvn.outputs["UV"], mp.inputs["Vector"])
        vor = N.new("ShaderNodeTexVoronoi")
        vor.voronoi_dimensions = "2D"
        L.new(mp.outputs["Vector"], vor.inputs["Vector"])
        lt = N.new("ShaderNodeMath")
        lt.operation = "LESS_THAN"
        lt.inputs[1].default_value = 0.3
        L.new(vor.outputs["Distance"], lt.inputs[0])
        noi = N.new("ShaderNodeTexNoise")
        noi.inputs["Scale"].default_value = 2.5
        L.new(mp.outputs["Vector"], noi.inputs["Vector"])
        gt = N.new("ShaderNodeMath")
        gt.operation = "GREATER_THAN"
        gt.inputs[1].default_value = 0.48
        L.new(noi.outputs["Fac"], gt.inputs[0])
        both = N.new("ShaderNodeMath")
        both.operation = "MULTIPLY"
        L.new(lt.outputs["Value"], both.inputs[0])
        L.new(gt.outputs["Value"], both.inputs[1])
        notb = N.new("ShaderNodeMath")
        notb.operation = "SUBTRACT"
        notb.inputs[0].default_value = 1.0
        L.new(isb.outputs["Value"], notb.inputs[1])
        mask = N.new("ShaderNodeMath")
        mask.operation = "MULTIPLY"
        L.new(both.outputs["Value"], mask.inputs[0])
        L.new(notb.outputs["Value"], mask.inputs[1])
        sp = N.new("ShaderNodeMixRGB")
        sp.inputs[2].default_value = spot
        L.new(mask.outputs["Value"], sp.inputs[0])
        L.new(base.outputs["Color"], sp.inputs[1])
        L.new(sp.outputs["Color"], sock)
    return build


# ----------------------------------------------------------------------------- mesh building
def catmull(pts, n=240):
    P = [Vector(p) for p in pts]
    if len(P) == 2:
        return [P[0].lerp(P[1], i / n) for i in range(n + 1)]
    ext = [P[0] * 2 - P[1]] + P + [P[-1] * 2 - P[-2]]
    m = len(P) - 1
    per = max(2, n // m)
    out = []
    for i in range(m):
        p0, p1, p2, p3 = ext[i], ext[i + 1], ext[i + 2], ext[i + 3]
        for s in range(per):
            u = s / per
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u + (-p0 + 3 * p1 - 3 * p2 + p3) * u ** 3))
    out.append(P[-1])
    return out


def resample(poly, count):
    cum = [0.0]
    for i in range(1, len(poly)):
        cum.append(cum[-1] + (poly[i] - poly[i - 1]).length)
    total = cum[-1]
    out, j = [], 0
    for k in range(count):
        d = total * k / (count - 1)
        while j < len(cum) - 2 and cum[j + 1] < d:
            j += 1
        seg = cum[j + 1] - cum[j]
        u = 0.0 if seg == 0 else (d - cum[j]) / seg
        out.append(poly[j].lerp(poly[j + 1], clamp(u)))
    return out


def tube(pts, radius, rings=40, radial=16, ref=(0, 1, 0), k=(1.0, 1.0), caps=True):
    """Tapered tube along a Catmull-Rom path. radius(t) with t in 0..1 along the path.
    Returns dict(verts, faces, uv, tv (path t per vertex), samples, frames, radii)."""
    samples = resample(catmull(pts), rings)
    verts, tv, frames, radii = [], [], [], []
    for i, p in enumerate(samples):
        T = (samples[min(i + 1, rings - 1)] - samples[max(i - 1, 0)]).normalized()
        rv = Vector(ref)
        if abs(T.dot(rv)) > 0.97:
            rv = Vector((0, 0, 1)) if abs(rv.z) < 0.9 else Vector((1, 0, 0))
        n1 = T.cross(rv).normalized()
        n2 = T.cross(n1)
        r = max(radius(i / (rings - 1)), 0.004)
        frames.append((p, T, n1, n2))
        radii.append(r)
        for j in range(radial):
            a = 2 * math.pi * j / radial
            verts.append(p + (n1 * math.cos(a) * k[0] + n2 * math.sin(a) * k[1]) * r)
            tv.append(i / (rings - 1))
    faces, uv = [], []
    for i in range(rings - 1):
        for j in range(radial):
            j2 = (j + 1) % radial
            a, b = i * radial + j, i * radial + j2
            c, d = (i + 1) * radial + j2, (i + 1) * radial + j
            faces.append((a, b, c, d))
            v0, v1 = i / (rings - 1), (i + 1) / (rings - 1)
            uv.append(((j / radial, v0), ((j + 1) / radial, v0), ((j + 1) / radial, v1), (j / radial, v1)))
    if caps:
        c0 = len(verts)
        verts.append(samples[0]); tv.append(0.0)
        for j in range(radial):
            faces.append((c0, (j + 1) % radial, j)); uv.append(((0.5, 0), (0.5, 0), (0.5, 0)))
        c1 = len(verts)
        verts.append(samples[-1]); tv.append(1.0)
        base = (rings - 1) * radial
        for j in range(radial):
            faces.append((c1, base + j, base + (j + 1) % radial)); uv.append(((0.5, 1), (0.5, 1), (0.5, 1)))
    return dict(verts=verts, faces=faces, uv=uv, tv=tv, samples=samples, frames=frames, radii=radii)


def ellipsoid(a, b, c, rings=22, radial=24):
    """a along x, b lateral (y), c vertical (z)"""
    return tube([(-a, 0, 0), (a, 0, 0)], lambda t: b * math.sqrt(max(1 - (2 * t - 1) ** 2, 0.0008)),
                rings=rings, radial=radial, k=(c / b, 1.0))


def sphere(r, rings=14, radial=16):
    return ellipsoid(r, r, r, rings, radial)


def moved(m, off):
    off = Vector(off)
    m = dict(m)
    m["verts"] = [v + off for v in m["verts"]]
    return m


def build_obj(name, m, mat, ink=0.0, weights=None, bones=None, smooth_shade=True, parent=None, loc=None):
    """Create an object from a tube/slab dict. ink > 0 appends an inverted-hull outline shell (material slot 2)."""
    verts, faces, uv = m["verts"], m["faces"], m.get("uv")
    bm = bmesh.new()
    bv = [bm.verts.new(v) for v in verts]
    bm.verts.ensure_lookup_table()
    uvl = bm.loops.layers.uv.new("UVMap") if uv else None
    for fi, f in enumerate(faces):
        face = bm.faces.new([bv[i] for i in f])
        if uvl:
            for li, loop in enumerate(face.loops):
                loop[uvl].uv = uv[fi][li]
    bm.normal_update()
    n = len(bv)
    if ink > 0 and INK:
        hv = [bm.verts.new(bv[i].co + bv[i].normal * ink) for i in range(n)]
        bm.verts.ensure_lookup_table()
        for f in faces:
            face = bm.faces.new([hv[i] for i in reversed(f)])
            face.material_index = 1
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if smooth_shade:
        for p in me.polygons:
            p.use_smooth = True
    me.materials.append(mat)
    if ink > 0 and INK:
        me.materials.append(INK_MAT)
    obj = link(bpy.data.objects.new(name, me))
    if weights is not None and bones:
        groups = {b: obj.vertex_groups.new(name=b) for b in bones}
        total = n * (2 if (ink > 0 and INK) else 1)
        for vi in range(total):
            for b, w in weights[vi % n].items():
                groups[bones[b]].add([vi], w, "REPLACE")
    if parent is not None:
        obj.parent = parent
    if loc is not None:
        obj.location = loc
    return obj


def slab(points, thickness=0.05):
    """closed thin prism from a planar polygon (list of Vector, counter-clockwise seen from +Z, convex-ish fan)"""
    n = len(points)
    h = thickness / 2
    verts = [p + Vector((0, 0, h)) for p in points] + [p - Vector((0, 0, h)) for p in points]
    faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, n + i, n + j, j))
    return dict(verts=verts, faces=faces, uv=None)


def tent_weights(t, nb):
    s = clamp(t) * nb
    k = min(int(s), nb - 1)
    u = s - k
    w = {}
    if u < 0.5:
        w[k] = 0.5 + u
        if k > 0:
            w[k - 1] = 0.5 - u
        else:
            w[k] = 1.0
    else:
        w[k] = 1.5 - u
        if k < nb - 1:
            w[k + 1] = u - 0.5
        else:
            w[k] = 1.0
    return w


# ----------------------------------------------------------------------------- rig helpers
def make_rig(name, chains, parent):
    data = bpy.data.armatures.new(name)
    arm = link(bpy.data.objects.new(name, data))
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    for prefix, joints in chains:
        prev = None
        for k in range(len(joints) - 1):
            eb = data.edit_bones.new(f"{prefix}{k}")
            eb.head = joints[k]
            eb.tail = joints[k + 1]
            if prev is not None:
                eb.parent = prev
                eb.use_connect = True
            prev = eb
    bpy.ops.object.mode_set(mode="OBJECT")
    arm.parent = parent
    return arm


def local_axis(arm, bone_name, axis):
    m = arm.data.bones[bone_name].matrix_local.to_3x3()
    return (m.inverted() @ Vector(axis)).normalized()


# ----------------------------------------------------------------------------- scene pieces
def build_sky_and_light(scene):
    # horizon-to-zenith dome (emission, no lighting)
    dome = build_obj("SkyDome", sphere(2600, 24, 48), flat_emit_mat("Sky", builder=ramp_builder(
        [(0.0, hexcol("#ffd6a6")), (0.05, hexcol("#f7bf94")), (0.3, hexcol("#7aaadc")), (1.0, hexcol("#3d7bc0"))],
        pos_axis_value("Z", 1 / 2600.0), "LINEAR")), smooth_shade=True)
    dome.visible_shadow = False
    # sun disc near the volcano
    sun_pos = Vector((-95, 2300, 330))
    disc = build_obj("SunDisc", sphere(70, 10, 14), flat_emit_mat("SunDisc", color=hexcol("#fff2c0"), strength=1.0), loc=sun_pos)
    disc.visible_shadow = False
    # key light: from the left, low and warm
    ld = bpy.data.lights.new("Sun", "SUN")
    ld.energy = 2.3
    ld.color = (1.0, 0.86, 0.68)
    ld.angle = math.radians(2)
    sun = link(bpy.data.objects.new("Sun", ld))
    d = Vector((0.75, 0.45, -0.5)).normalized()           # direction the light travels
    sun.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    # a little ambient so the shadow side keeps the blue shade colour
    w = scene.world or bpy.data.worlds.new("World")
    scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = hexcol("#9fc0e8")
        bg.inputs[1].default_value = 0.22
    # cartoon clouds
    cm = toon_mat("Cloud", hexcol("#fff7ee"), shade=(0.85, 0.8, 0.9, 1.0))
    for i, (x, y, z, s) in enumerate([(-260, 900, 330, 90), (200, 1100, 420, 120), (-40, 1500, 520, 150), (420, 800, 260, 80)]):
        for k in range(5):
            blob = ellipsoid(s * (0.7 + 0.3 * random.random()), s * 0.6, s * 0.4, 10, 14)
            cl = build_obj(f"Cloud{i}_{k}", blob, cm, loc=(x + (k - 2) * s * 0.8, y + random.uniform(-20, 20), z + (1 - abs(k - 2) / 2) * s * 0.35))
            cl.visible_shadow = False


def build_sea():
    sea_stops = [(0.0, hexcol("#1f8fb0")), (0.4, hexcol("#2fb7c4")), (0.62, hexcol("#7fe3d6")), (0.82, hexcol("#d9fff6"))]
    # world Z -0.3..0.4 -> 0..1
    mat = flat_emit_mat("Sea", builder=ramp_builder(sea_stops, pos_axis_value("Z", 1 / 0.7, 0.3 / 0.7)))
    far_mat = flat_emit_mat("SeaFar", color=hexcol("#2fb7c4"))
    far = build_obj("SeaFar", dict(verts=[Vector(v) for v in [(-6000, -2000, 0), (6000, -2000, 0), (6000, 6000, 0), (-6000, 6000, 0)]], faces=[(0, 1, 2, 3)], uv=None), far_mat, smooth_shade=False)
    far.location.z = -0.4
    # fine, animated sea around the action
    nx, ny, sx, sy = 260, 260, 520.0, 520.0
    verts = [Vector((-sx / 2 + sx * i / nx, -20 + sy * j / ny, 0)) for j in range(ny + 1) for i in range(nx + 1)]
    faces = [(j * (nx + 1) + i, j * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i) for j in range(ny) for i in range(nx)]
    sea = build_obj("Sea", dict(verts=verts, faces=faces, uv=None), mat, smooth_shade=True)
    for (h, wd, sp, sxp, syp) in [(0.17, 7.0, 0.35, 0, -3000), (0.1, 11.0, -0.22, 2500, -1500)]:
        m = sea.modifiers.new("Wave", "WAVE")
        m.height, m.width, m.narrowness, m.speed = h, wd, 1.6, sp
        m.start_position_x, m.start_position_y = sxp, syp
        m.use_normal = False
        m.lifetime = 0.0
        m.damping_time = 100000.0 if hasattr(m, "damping_time") else 0
    return sea


def beach_h(x, y):
    n = math.sin(x * 0.07 + 1.3) * 0.25 + math.sin(y * 0.11 + x * 0.03) * 0.2
    if y > -2:
        return -(y + 2) * 0.12 - 0.1
    return min(4.5, (-y - 2) * 0.055 + n * min(1.0, (-y - 2) / 10.0))


def build_beach():
    stops = [(0.0, hexcol("#dcc88f")), (0.07, hexcol("#f2e2ac")), (0.26, hexcol("#86b24c")), (0.55, hexcol("#4f8c3e")), (0.85, hexcol("#3c7040"))]
    mat = toon_mat("Beach", builder=ramp_builder(stops, pos_axis_value("Y", -0.0105, -0.012)), split=0.3)
    nx, ny = 120, 60
    X0, X1, Y0, Y1 = -300.0, 300.0, -170.0, 12.0
    verts = [Vector((X0 + (X1 - X0) * i / nx, Y0 + (Y1 - Y0) * j / ny, beach_h(X0 + (X1 - X0) * i / nx, Y0 + (Y1 - Y0) * j / ny))) for j in range(ny + 1) for i in range(nx + 1)]
    faces = [(j * (nx + 1) + i, j * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i) for j in range(ny) for i in range(nx)]
    return build_obj("Beach", dict(verts=verts, faces=faces, uv=None), mat)


def build_volcano():
    VC = Vector((60, 830, 0))
    RIM, HR, R0 = 26.0, 215.0, 190.0

    def vh(x, y):
        r = math.hypot(x, y)
        if r < RIM:
            h = HR - 42 * (1 - (r / RIM) ** 2)
        elif r < R0:
            h = HR * (1 - (r - RIM) / (R0 - RIM)) ** 1.5
        else:
            h = -(r - R0) * 0.35
        k = smooth((r - RIM) / 50) * (1 - smooth((r - R0 + 30) / 30))
        h += (math.sin(x * 0.045 + y * 0.03) * 0.5 + math.sin(y * 0.071 - x * 0.02) * 0.5) * 16 * k + math.sin(math.atan2(y, x) * 9) * 5 * k
        return h

    nr, na = 46, 80
    verts, faces = [], []
    for i in range(nr + 1):
        r = 280.0 * (i / nr) ** 1.0 if i else 0.0
        for j in range(na):
            a = 2 * math.pi * j / na
            x, y = r * math.cos(a), r * math.sin(a)
            verts.append(Vector((VC.x + x, VC.y + y, vh(x, y))))
    for i in range(nr):
        for j in range(na):
            j2 = (j + 1) % na
            faces.append((i * na + j, (i + 1) * na + j, (i + 1) * na + j2, i * na + j2) if i else (j, (i + 1) * na + j, (i + 1) * na + j2, j2))
    # fix degenerate centre quads into triangles
    faces = [tuple(dict.fromkeys(f)) for f in faces]
    stops = [(0.0, hexcol("#4f8c3e")), (0.12, hexcol("#8a7358")), (0.5, hexcol("#6e5d58")), (0.8, hexcol("#4a4044")), (0.93, hexcol("#b4562e"))]
    mat = toon_mat("Volcano", builder=ramp_builder(stops, pos_axis_value("Z", 1 / HR)), split=0.3)
    volc = build_obj("Volcano", dict(verts=verts, faces=faces, uv=None), mat)
    volc.visible_shadow = False
    # lava lake + flows
    lava = flat_emit_mat("Lava", color=hexcol("#ff7a22"), strength=3.0)
    lake = [Vector((VC.x + RIM * 0.8 * math.cos(2 * math.pi * i / 24), VC.y + RIM * 0.8 * math.sin(2 * math.pi * i / 24), HR - 36)) for i in range(24)]
    build_obj("LavaLake", dict(verts=lake, faces=[tuple(range(24))], uv=None), lava, smooth_shade=False)
    for f in range(6):
        a0 = 0.3 + f * 1.05 + random.random() * 0.4
        L_ = 80 + random.random() * 70
        left, right = [], []
        for i in range(21):
            t = i / 20
            r = RIM + 3 + t * L_
            a = a0 + math.sin(t * 9 + f) * 3 / r
            w = 3.2 * (1 - 0.55 * t)
            cx, cy = r * math.cos(a), r * math.sin(a)
            nx_, ny_ = -math.sin(a), math.cos(a)
            for sgn, lst in ((-1, left), (1, right)):
                x, y = cx + nx_ * sgn * w, cy + ny_ * sgn * w
                lst.append(Vector((VC.x + x, VC.y + y, vh(x, y) + 0.9)))
        v = left + right
        fs = [(i, i + 1, 21 + i + 1, 21 + i) for i in range(20)]
        build_obj(f"Lava{f}", dict(verts=v, faces=fs, uv=None), lava, smooth_shade=False)
    # ash plume
    ash = [toon_mat(f"Ash{i}", hexcol(c), shade=(0.7, 0.62, 0.7, 1)) for i, c in enumerate(["#7a6a6e", "#9a8a8c", "#c2b2b0", "#e6d6d0"])]
    n = 20
    for i in range(n):
        h = i / (n - 1)
        s = 15 + h * 36 + random.random() * 9
        anvil = h > 0.78
        blob = ellipsoid(s * (1.9 if anvil else 1.0), s * (1.4 if anvil else 1.0), s * (0.5 if anvil else 0.9), 10, 14)
        pl = build_obj(f"Plume{i}", blob, ash[min(3, int(h * 4.2))],
                       loc=(VC.x + h * h * 110 + random.uniform(-11, 11), VC.y + random.uniform(-15, 15), HR - 10 + h * 250))
        pl.visible_shadow = False
    return volc


# ----------------------------------------------------------------------------- flora & props
def build_flora():
    fernA = toon_mat("Fern", hexcol("#5f9a3e"))
    fernB = toon_mat("Fern2", hexcol("#86b84a"))
    bark = toon_mat("Bark", hexcol("#8a7a68"))
    horse = toon_mat("Horsetail", hexcol("#94b95a"))
    rockm = toon_mat("Rock", hexcol("#b8aea4"))
    amm = toon_mat("Ammonite", hexcol("#eeb06a"))

    def tree_fern(x, y, h):
        z0 = beach_h(x, y)
        trunk = tube([(x, y, z0 - 0.2), (x + random.uniform(-.3, .3), y + random.uniform(-.3, .3), z0 + h * 0.5), (x, y, z0 + h)],
                     lambda t: 0.26 - 0.1 * t, rings=14, radial=8)
        build_obj("FernTrunk", trunk, bark, ink=0.04)
        top = Vector((x, y, z0 + h))
        for i in range(11):
            a = i / 11 * 2 * math.pi + random.random() * 0.3
            d = Vector((math.cos(a), math.sin(a), 0))
            pts = [top + d * (3.4 * s) + Vector((0, 0, 2.4 * s - 3.9 * s * s)) for s in (0.0, 0.3, 0.65, 1.0)]
            fr = tube(pts, lambda t: 0.55 * math.sin(math.pi * min(1, t * 1.05)) ** 0.7 + 0.03, rings=14, radial=6, ref=(0, 0, 1), k=(1.0, 0.1))
            build_obj("Frond", fr, fernA if i % 2 else fernB, ink=0.035)

    for (x, y, h) in [(-3.0, -9.5, 3.0), (3.8, -12.5, 4.2), (-9, -16, 3.6), (11, -19, 3.4), (-16, -24, 4.6), (18, -28, 4.0)]:
        tree_fern(x, y, h)
    for (x, y) in [(-0.2, -7.2), (-2.4, -6.8), (0.9, -6.3), (5.2, -9.5), (-6.5, -10)]:
        for i in range(7):
            ax, ay = x + random.uniform(-.6, .6), y + random.uniform(-.6, .6)
            hh = random.uniform(1.2, 3.0)
            z0 = beach_h(ax, ay)
            st = tube([(ax, ay, z0), (ax + .05, ay, z0 + hh * .5), (ax, ay, z0 + hh)], lambda t: 0.06 * (1 - 0.5 * t), rings=8, radial=6)
            build_obj("Horsetail", st, horse, ink=0.02)
            for kk in range(4):
                wh = tube([(ax, ay, z0 + hh * (0.25 + 0.17 * kk)), (ax, ay, z0 + hh * (0.25 + 0.17 * kk) + 0.3)], lambda t: 0.42 * (1 - t) + 0.03, rings=4, radial=8)
                build_obj("Whorl", wh, horse, ink=0.02)
    for (x, y, s) in [(0.2, -4.6, 0.7), (-2.6, -5.5, 0.9), (6, -6, 1.2), (-8, -7, 1.4), (13, -10, 1.6)]:
        z0 = beach_h(x, y)
        rk = ellipsoid(s * random.uniform(0.9, 1.4), s, s * 0.6, 10, 12)
        build_obj("Rock", rk, rockm, ink=0.05, loc=(x, y, z0 + s * 0.2))
    # ammonite shells (log spiral tube)
    for (x, y, s, rz) in [(-0.55, -5.6, 0.32, 0.25), (-4.4, -9.0, 0.7, -0.6), (7.0, -7.0, 0.9, 2.2)]:
        R = lambda th: 0.04 * math.exp(0.23 * th)
        pts = [(R(th) * math.cos(th), 0, R(th) * math.sin(th)) for th in [i / 40 * math.pi * 5 for i in range(41)]]
        sh = tube(pts, lambda t: 0.7 * 0.04 * math.exp(0.23 * t * math.pi * 5) + 0.004, rings=120, radial=12)
        sh["verts"] = [v * s for v in sh["verts"]]
        ob = build_obj("Ammonite", sh, amm, ink=0.025 * max(s, .5), loc=(x, y, beach_h(x, y) + 0.5 * s))
        ob.rotation_euler = (0.0, 0.0, rz)


# ----------------------------------------------------------------------------- creatures
NECK = [(1.6, 0.0, 0.35), (2.4, 0.0, 1.3), (2.5, 0.0, 2.8), (2.9, 0.0, 4.2), (3.9, 0.0, 4.8), (5.0, 0.0, 4.6)]  # x, lateral, up (before *S)
HEADTAB = [(0.0, 1.05), (0.06, 0.64), (0.14, 0.44), (0.5, 0.34), (0.8, 0.27), (0.86, 0.35), (0.91, 0.38), (0.95, 0.28), (0.985, 0.17), (1.0, 0.07)]


def prof(tab, t):
    if t <= tab[0][0]:
        return tab[0][1]
    for i in range(len(tab) - 1):
        if t <= tab[i + 1][0]:
            u = (t - tab[i][0]) / (tab[i + 1][0] - tab[i][0])
            return tab[i][1] + (tab[i + 1][1] - tab[i][1]) * smooth(u)
    return tab[-1][1]


def build_plesio():
    root = link(bpy.data.objects.new("PlesioRoot", None))
    skin = toon_mat("PlesioSkin", builder=skin_builder(hexcol("#3a9a97"), hexcol("#f4e4b4"), hexcol("#256f78"), True, (3.0, 8.0, 1.0)))
    skin_ns = toon_mat("PlesioSkinFlat", builder=skin_builder(hexcol("#2f8a8f"), hexcol("#f4e4b4"), hexcol("#256f78"), False))
    white = toon_mat("EyeWhite", (1, 1, 1, 1), shade=(0.8, 0.85, 0.95, 1))
    dark = flat_emit_mat("EyeDark", color=hexcol("#141b26"))

    # body (static), flippers, tail and neck rig
    build_obj("PlesioBody", ellipsoid(2.5 * S, 1.4 * S, 1.05 * S, 26, 30), skin, ink=0.06, parent=root)

    neck_pts = [(x * S, y * S, z * S) for (x, y, z) in NECK]
    neck = tube(neck_pts, lambda t: prof(HEADTAB, t) * S * 0.85, rings=61, radial=18, ref=(0, 1, 0))
    tail_pts = [(-1.9 * S, 0, 0), (-3.2 * S, 0.25 * S, -0.05 * S), (-4.6 * S, -0.15 * S, 0.1 * S), (-6.0 * S, 0, 0.5 * S)]
    tail = tube(tail_pts, lambda t: S * (0.78 * (1 - t) ** 0.95 + 0.05) * 0.8, rings=41, radial=14)
    nb_n, nb_t = 6, 4
    nj = [neck["samples"][10 * k] for k in range(nb_n + 1)]
    tj = [tail["samples"][10 * k] for k in range(nb_t + 1)]
    arm = make_rig("PlesioRig", [("N", nj), ("T", tj)], root)
    bones = [f"N{k}" for k in range(nb_n)] + [f"T{k}" for k in range(nb_t)]
    wN = [{k: w for k, w in tent_weights(t, nb_n).items()} for t in neck["tv"]]
    wT = [{nb_n + k: w for k, w in tent_weights(t, nb_t).items()} for t in tail["tv"]]

    def rig_mod(obj):
        md = obj.modifiers.new("Rig", "ARMATURE")
        md.object = arm
        return obj

    rig_mod(build_obj("PlesioNeck", neck, skin, ink=0.05, weights=wN, bones=bones, parent=root))
    rig_mod(build_obj("PlesioTail", tail, skin, ink=0.05, weights=wT, bones=bones, parent=root))

    # face: eyes, pupils, mouth line (all skinned to the head bone N5)
    head_w = lambda m: [{5: 1.0} for _ in m["verts"]]
    ie = int(0.915 * 60)
    p, T, n1, n2 = neck["frames"][ie]
    r = neck["radii"][ie]
    for side in (-1, 1):
        ep = p + n1 * 0.5 * r + n2 * side * 0.8 * r
        eye = moved(sphere(0.14 * S, 10, 12), ep)
        rig_mod(build_obj("Eye", eye, white, ink=0.02, weights=head_w(eye), bones=bones, parent=root))
        pp = ep + T * 0.09 + n2 * side * 0.02
        pu = moved(sphere(0.085 * S, 8, 10), pp)
        rig_mod(build_obj("Pupil", pu, dark, weights=head_w(pu), bones=bones, parent=root))
        mp = []
        for q_ in range(10):
            t = 0.885 + 0.115 * q_ / 9
            i = min(60, int(round(t * 60)))
            pf, Tf, a1, a2 = neck["frames"][i]
            mp.append(pf + a2 * side * neck["radii"][i] * 0.94 - a1 * neck["radii"][i] * 0.22)
        ml = tube(mp, lambda t: 0.022, rings=14, radial=5, caps=False)
        rig_mod(build_obj("MouthLine", ml, dark, weights=[{5: 1.0} for _ in ml["verts"]], bones=bones, parent=root))

    # flippers (origin at the joint)
    flips = []
    for (jx, ln, wd, ph0) in [(1.1, 1.15, 0.4, 0.0), (-1.35, 1.0, 0.36, 1.3)]:
        for sg in (1, -1):
            L_ = ln * S * 2.0
            fl = tube([(0, 0, 0), (0, sg * L_, 0)], lambda t, W=wd * S: W * math.sin(math.pi * min(0.97, 0.12 + t * 0.85)) ** 0.8 + 0.02,
                      rings=14, radial=14, ref=(0, 0, 1), k=(1.0, 0.18))
            ob = build_obj("Flipper", fl, skin_ns, ink=0.05, parent=root, loc=(jx * S, sg * 0.55 * S, -0.5 * S))
            flips.append((ob, sg, ph0))
    # wake rings
    ringm = flat_emit_mat("Foam", color=(1, 1, 1, 1))
    rings_ = []
    for i in range(3):
        n = 48
        inner, outer = 0.88, 1.0
        vs = [Vector((math.cos(2 * math.pi * k / n) * R_, math.sin(2 * math.pi * k / n) * R_ * 0.55, 0)) for R_ in (inner, outer) for k in range(n)]
        fs = [(k, n + k, n + (k + 1) % n, (k + 1) % n) for k in range(n)]
        ob = build_obj(f"WakeRing{i}", dict(verts=vs, faces=fs, uv=None), ringm, smooth_shade=False, parent=root, loc=(0.0, 0.0, 0.7))
        rings_.append(ob)
    return root, arm, flips, rings_


def animate_plesio(root, arm, flips, rings_):
    qax = lambda b, ax: local_axis(arm, b, ax)
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
    ax_v = {f"N{k}": qax(f"N{k}", (0, 1, 0)) for k in range(6)}
    ax_z = {f"N{k}": qax(f"N{k}", (0, 0, 1)) for k in range(6)}
    tz = {f"T{k}": qax(f"T{k}", (0, 0, 1)) for k in range(4)}
    for f in range(1, END + 1, 3):
        t = (f - 1) / FPS
        for k in range(6):
            av = 0.075 * math.sin(1.25 * t - 0.6 * k) + (0.03 if k == 5 else 0.0) * math.sin(2.1 * t)
            az = 0.055 * math.sin(0.9 * t - 0.45 * k + 1.0)
            pb = arm.pose.bones[f"N{k}"]
            pb.rotation_quaternion = Quaternion(ax_v[f"N{k}"], av) @ Quaternion(ax_z[f"N{k}"], az)
            pb.keyframe_insert("rotation_quaternion", frame=f)
        for k in range(4):
            pb = arm.pose.bones[f"T{k}"]
            pb.rotation_quaternion = Quaternion(tz[f"T{k}"], 0.16 * math.sin(2.0 * t - 0.8 * k))
            pb.keyframe_insert("rotation_quaternion", frame=f)
        for ob, sg, ph0 in flips:
            ph = 2.3 * t + ph0
            ob.rotation_euler = (-sg * (0.62 + 0.5 * math.sin(ph)), 0.0, sg * (0.5 + 0.12 * math.sin(ph + 0.8)))
            ob.keyframe_insert("rotation_euler", frame=f)
        for i, rg in enumerate(rings_):
            u = ((t * 0.45) + i / 3.0) % 1.0
            sc = 0.0001 if (u < 0.02 or u > 0.985) else 2.6 + 6.5 * u
            rg.scale = (sc, sc, 1.0)
            rg.keyframe_insert("scale", frame=f)
    # swim path of the root
    for f in range(1, END + 1, 4):
        t = (f - 1) / FPS
        root.location = (-9 + 18 * (t / SECONDS), 30.0, -0.35 + 0.06 * math.sin(t * 2.2))
        root.rotation_euler = (0.0, 0.02 * math.sin(t * 1.7), 0.12 * math.sin(t * 0.55))
        root.keyframe_insert("location", frame=f)
        root.keyframe_insert("rotation_euler", frame=f)


def root_pos(f):
    t = (f - 1) / FPS
    return Vector((-9 + 18 * (t / SECONDS), 30.0, -0.35 + 0.06 * math.sin(t * 2.2)))


def build_ichthyos():
    mat = toon_mat("Ichthyo", builder=skin_builder(hexcol("#4f6f8d"), hexcol("#eaf0f2"), hexcol("#4f6f8d"), False))
    outs = []
    tab = [(0, 0.03), (0.05, 0.13), (0.14, 0.2), (0.42, 0.52), (0.64, 0.44), (0.86, 0.17), (1, 0.05)]
    for i in range(4):
        sc = 1.9
        body = tube([(2.0 * sc, 0, 0.1 * sc), (1.0 * sc, 0, 0.5 * sc), (-0.2 * sc, 0, 0.6 * sc), (-1.2 * sc, 0, 0.35 * sc), (-2.0 * sc, 0, -0.1 * sc)],
                    lambda t: prof(tab, t) * sc * 0.85, rings=30, radial=14)
        ob = build_obj(f"Ichthyo{i}", body, mat, ink=0.05)
        for sg in (-1, 1):  # tail fluke blades
            fl = ellipsoid(0.2 * sc, 0.05 * sc, 0.62 * sc, 8, 12)
            fl = moved(fl, (-2.12 * sc, 0, -0.1 * sc + sg * 0.5 * sc))
            build_obj("Fluke", fl, mat, ink=0.04, parent=ob)
        fin = moved(ellipsoid(0.3 * sc, 0.04 * sc, 0.4 * sc, 8, 12), (-0.2 * sc, 0, 1.0 * sc))
        build_obj("DorsalFin", fin, mat, ink=0.04, parent=ob)
        for sg in (-1, 1):
            e = moved(sphere(0.07 * sc, 6, 8), (1.55 * sc, sg * 0.2 * sc, 0.38 * sc))
            build_obj("IEye", e, flat_emit_mat("IEyeM", color=hexcol("#101820")), parent=ob)
        outs.append(ob)
    return outs


def animate_ichthyos(obs):
    plan = [(-16, 52, 104), (6, 70, 124), (22, 46, 148), (-4, 62, 170)]
    for ob, (x0, y0, f0) in zip(obs, plan):
        dur = 34
        for f in range(1, END + 1, 2):
            s = (f - f0) / dur
            if 0 <= s <= 1:
                x = x0 + 18 * s
                z = -0.5 + 4.4 * 4 * s * (1 - s)
                dz = 4.4 * 4 * (1 - 2 * s)
                tilt = math.atan2(dz, 18)
                ob.location = (x, y0, z)
                ob.rotation_euler = (0, -tilt, 0.15)
            else:
                ob.location = (x0, y0, -9.0)
                ob.rotation_euler = (0, 0, 0)
            ob.keyframe_insert("location", frame=f)
            ob.keyframe_insert("rotation_euler", frame=f)


def build_pteros():
    body_m = toon_mat("PteroBody", hexcol("#c98a5a"), shade=(0.55, 0.55, 0.75, 1))
    mem_m = toon_mat("PteroMembrane", hexcol("#e6b070"), shade=(0.6, 0.58, 0.78, 1))
    crest_m = toon_mat("PteroCrest", hexcol("#d9543a"))
    dark = flat_emit_mat("PteroEye", color=hexcol("#141b26"))
    out = []
    sc = 2.4
    for i in range(4):
        root = link(bpy.data.objects.new(f"Ptero{i}", None))
        build_obj("PBody", ellipsoid(0.6 * sc, 0.2 * sc, 0.2 * sc, 10, 14), body_m, ink=0.06, parent=root)
        head = tube([(0.45 * sc, 0, 0.06 * sc), (1.1 * sc, 0, 0.26 * sc), (1.9 * sc, 0, 0.3 * sc), (2.9 * sc, 0, 0.2 * sc)],
                    lambda t: (0.17 * (1 - 0.85 * t) + 0.03) * sc, rings=16, radial=10)
        build_obj("PHead", head, body_m, ink=0.05, parent=root)
        crest = tube([(1.15 * sc, 0, 0.33 * sc), (0.6 * sc, 0, 0.6 * sc), (0.05 * sc, 0, 0.8 * sc)], lambda t: (0.1 * (1 - t) + 0.02) * sc, rings=10, radial=6)
        build_obj("PCrest", crest, crest_m, ink=0.04, parent=root)
        for sg in (-1, 1):
            build_obj("PEye", moved(sphere(0.06 * sc, 6, 8), (1.35 * sc, sg * 0.12 * sc, 0.34 * sc)), dark, parent=root)
            A = Vector((0.25, 0.12 * sg, 0.14)) * sc
            E = Vector((0.05, 1.55 * sg, 0.16)) * sc
            Tp = Vector((-0.7, 3.6 * sg, 0.1)) * sc
            R1 = Vector((-1.1, 1.5 * sg, 0.0)) * sc
            R2 = Vector((-0.7, 0.25 * sg, -0.02)) * sc
            pts = [A, E, Tp, R1, R2]
            if sg == -1:
                pts = pts[::-1]
            wing = slab([p - A for p in pts], 0.07 * sc)
            ob = build_obj("Wing", wing, mem_m, ink=0.05, parent=root, loc=A, smooth_shade=False)
            ob["side"] = sg
        out.append(root)
    return out


def animate_pteros(roots):
    base = [(-70, 150, 44), (-40, 175, 52), (-15, 160, 38), (5, 195, 58)]
    for idx, (root, (x0, y0, z0)) in enumerate(zip(roots, base)):
        wings = [c for c in root.children if c.name.startswith("Wing")]
        for f in range(1, END + 1, 2):
            t = (f - 1) / FPS
            root.location = (x0 + 0.33 * (f - 1), y0 - 0.08 * (f - 1), z0 + 2.5 * math.sin(t * 0.8 + idx))
            root.rotation_euler = (0.18 * math.sin(t * 0.7 + idx), 0.05 * math.sin(t * 1.1), -0.06)
            root.keyframe_insert("location", frame=f)
            root.keyframe_insert("rotation_euler", frame=f)
            ang = 0.62 * math.sin(f * 0.42 + idx * 1.7)
            for w in wings:
                sg = w["side"]
                w.rotation_euler = (sg * ang, 0, 0)
                w.keyframe_insert("rotation_euler", frame=f)


# ----------------------------------------------------------------------------- cameras
def make_cam(name, lens=38):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_width = 36
    cd.clip_end = 8000
    return link(bpy.data.objects.new(name, cd))


def track(cam, target):
    c = cam.constraints.new("TRACK_TO")
    c.target = target
    c.track_axis = "TRACK_NEGATIVE_Z"
    c.up_axis = "UP_Y"


def build_cameras(scene, arm, root):
    head_t = link(bpy.data.objects.new("HeadTarget", None))
    c = head_t.constraints.new("COPY_LOCATION")
    c.target = arm
    c.subtarget = "N5"
    c.head_tail = 0.55
    far_t = link(bpy.data.objects.new("FarTarget", None))
    for f, loc in ((97, (22, 400, 58)), (192, (38, 400, 62))):
        far_t.location = loc
        far_t.keyframe_insert("location", frame=f)
    camA, camB, camC = make_cam("CamA_head"), make_cam("CamB_wide"), make_cam("CamC_aerial")
    # A: low, in front of the head, creeping closer
    for f, off in ((1, (11.5, -4.2, 2.4)), (96, (10.0, -4.6, 2.9))):
        camA.location = root_pos(f) + Vector(off)
        camA.keyframe_insert("location", frame=f)
    track(camA, head_t)
    # B: beach wide, slow push-in
    for f, loc in ((97, (0.0, -14.0, 2.7)), (192, (1.4, -8.5, 2.8))):
        camB.location = loc
        camB.keyframe_insert("location", frame=f)
    track(camB, far_t)
    # C: aerial descent
    for f, off in ((193, (16, -26, 27)), (288, (8, -15, 14))):
        camC.location = root_pos(f) + Vector(off)
        camC.keyframe_insert("location", frame=f)
    track(camC, root)
    for name, f, cam in (("SHOT_A", 1, camA), ("SHOT_B", 97, camB), ("SHOT_C", 193, camC)):
        m = scene.timeline_markers.new(name, frame=f)
        m.camera = cam
    scene.camera = camA


# ----------------------------------------------------------------------------- render setup
def setup_render(scene):
    for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        try:
            scene.render.engine = eng
            break
        except TypeError:
            continue
    scene.render.resolution_x, scene.render.resolution_y = RES_X, RES_Y
    scene.render.resolution_percentage = RES_PERCENT
    scene.render.fps = FPS
    scene.frame_start, scene.frame_end = 1, END
    try:
        scene.eevee.taa_render_samples = SAMPLES
    except Exception:
        pass
    try:
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.look = "None"
    except Exception:
        pass
    try:
        scene.render.image_settings.file_format = "FFMPEG"
        scene.render.ffmpeg.format = "MPEG4"
        scene.render.ffmpeg.codec = "H264"
        scene.render.ffmpeg.constant_rate_factor = "MEDIUM"
    except Exception:
        pass
    scene.render.filepath = OUTPUT_PATH


def main():
    global INK_MAT
    reset_scene()
    scene = bpy.context.scene
    INK_MAT = ink_mat()
    setup_render(scene)
    build_sky_and_light(scene)
    build_sea()
    build_beach()
    build_volcano()
    build_flora()
    root, arm, flips, rings_ = build_plesio()
    animate_plesio(root, arm, flips, rings_)
    animate_ichthyos(build_ichthyos())
    animate_pteros(build_pteros())
    build_cameras(scene, arm, root)
    scene.frame_set(1)
    if SAVE_BLEND:
        try:
            bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "plesio_test.blend"))
        except Exception as e:  # noqa
            print("could not save .blend:", e)
    print("Plesio test scene ready: %d frames @ %d fps. Render > Render Animation (Ctrl+F12)." % (END, FPS))


main()

"""Shared helpers: scene reset, collections, toon materials, mesh builders, keyframe helpers.
Targets Blender 4.0.2 (bpy). All geometry is procedural; no external assets."""
import bpy, bmesh, math
from mathutils import Vector, Matrix

PREFIX = "NCS_"          # every datablock this project owns starts with this -> safe to rerun
FPS = 30
TAU = math.tau
_cache = {}


def F(t):
    """Seconds (of voiceover) -> frame number. Voiceover starts at frame 1."""
    return 1 + int(round(t * FPS))


def lerp_table(table, t):
    """Piecewise-linear lookup in [(t, value), ...]."""
    if t <= table[0][0]:
        return table[0][1]
    for (t0, v0), (t1, v1) in zip(table, table[1:]):
        if t <= t1:
            return v0 + (v1 - v0) * (t - t0) / (t1 - t0)
    return table[-1][1]


# ----------------------------------------------------------------- scene / collections
def reset_scene():
    for c in list(bpy.data.collections):
        if c.name.startswith(PREFIX):
            for o in list(c.all_objects):
                bpy.data.objects.remove(o, do_unlink=True)
            bpy.data.collections.remove(c)
    for attr in ("meshes", "curves", "materials", "cameras", "lights", "actions"):
        coll = getattr(bpy.data, attr)
        for d in list(coll):
            if d.name.startswith(PREFIX) and d.users == 0:
                coll.remove(d)
    _cache.clear()


def coll(name):
    n = PREFIX + name
    c = bpy.data.collections.get(n)
    if c is None:
        c = bpy.data.collections.new(n)
        bpy.context.scene.collection.children.link(c)
    return c


def add(name, data, c, loc=(0, 0, 0), parent=None, rot=(0, 0, 0)):
    o = bpy.data.objects.new(name, data)
    c.objects.link(o)
    o.location = loc
    o.rotation_euler = rot
    if parent is not None:
        o.parent = parent
    return o


def empty(name, c, loc=(0, 0, 0), parent=None, rot=(0, 0, 0), size=1.0):
    o = add(name, None, c, loc, parent, rot)
    o.empty_display_type = 'PLAIN_AXES'
    o.empty_display_size = size
    return o


def family(o):
    return [o] + list(o.children_recursive)


# ----------------------------------------------------------------- materials
def _mat(name):
    m = bpy.data.materials.new(PREFIX + name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    return m


def toon(name, rgb, dark=0.50, mid=0.80):
    """3-band cel shading: Diffuse -> ShaderToRGB -> constant ColorRamp -> x base colour -> Emission."""
    key = ("toon", name)
    if key in _cache:
        return _cache[key]
    m = _mat(name)
    n, l = m.node_tree.nodes, m.node_tree.links
    out = n.new("ShaderNodeOutputMaterial"); em = n.new("ShaderNodeEmission")
    df = n.new("ShaderNodeBsdfDiffuse"); s2r = n.new("ShaderNodeShaderToRGB")
    bw = n.new("ShaderNodeRGBToBW"); ramp = n.new("ShaderNodeValToRGB"); mix = n.new("ShaderNodeMixRGB")
    cr = ramp.color_ramp
    cr.interpolation = 'CONSTANT'
    cr.elements[0].position = 0.0; cr.elements[0].color = (dark, dark, dark, 1)
    cr.elements[1].position = 0.30; cr.elements[1].color = (mid, mid, mid, 1)
    e2 = cr.elements.new(0.62); e2.color = (1, 1, 1, 1)
    mix.blend_type = 'MULTIPLY'; mix.inputs[0].default_value = 1.0
    mix.inputs[2].default_value = (rgb[0], rgb[1], rgb[2], 1)
    l.new(df.outputs["BSDF"], s2r.inputs["Shader"]); l.new(s2r.outputs["Color"], bw.inputs["Color"])
    l.new(bw.outputs["Val"], ramp.inputs["Fac"]); l.new(ramp.outputs["Color"], mix.inputs[1])
    l.new(mix.outputs["Color"], em.inputs["Color"]); l.new(em.outputs["Emission"], out.inputs["Surface"])
    m.diffuse_color = (rgb[0], rgb[1], rgb[2], 1)
    _cache[key] = m
    return m


def emit(name, rgb, strength=3.0):
    key = ("emit", name)
    if key in _cache:
        return _cache[key]
    m = _mat(name)
    n, l = m.node_tree.nodes, m.node_tree.links
    out = n.new("ShaderNodeOutputMaterial"); em = n.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (rgb[0], rgb[1], rgb[2], 1); em.inputs["Strength"].default_value = strength
    l.new(em.outputs["Emission"], out.inputs["Surface"])
    m.diffuse_color = (rgb[0], rgb[1], rgb[2], 1)
    _cache[key] = m
    return m


def outline_mat():
    key = ("outline",)
    if key not in _cache:
        m = emit("ink", (0.02, 0.03, 0.05), 1.0)
        m.use_backface_culling = True      # inverted-hull outline only shows its far side
        _cache[key] = m
    return _cache[key]


def water_surface_mat():
    key = ("water",)
    if key in _cache:
        return _cache[key]
    m = _mat("water_surface")
    n, l = m.node_tree.nodes, m.node_tree.links
    out = n.new("ShaderNodeOutputMaterial"); tr = n.new("ShaderNodeBsdfTransparent")
    em = n.new("ShaderNodeEmission"); mx = n.new("ShaderNodeMixShader")
    em.inputs["Color"].default_value = (0.20, 0.62, 0.78, 1); em.inputs["Strength"].default_value = 1.0
    mx.inputs["Fac"].default_value = 0.42
    l.new(tr.outputs["BSDF"], mx.inputs[1]); l.new(em.outputs["Emission"], mx.inputs[2])
    l.new(mx.outputs["Shader"], out.inputs["Surface"])
    for attr, val in (("blend_method", 'BLEND'), ("surface_render_method", 'BLENDED'),
                      ("shadow_method", 'NONE'), ("use_backface_culling", False), ("show_transparent_back", False)):
        try:
            setattr(m, attr, val)
        except Exception:
            pass
    m.diffuse_color = (0.2, 0.62, 0.78, 0.4)
    _cache[key] = m
    return m


def depth_gradient_mat(top=(0.13, 0.52, 0.64), bottom=(0.015, 0.07, 0.17), z_top=0.0, z_bot=-70.0):
    """Emission colour driven by world-space Z: pale teal at the surface -> navy at depth."""
    key = ("depth",)
    if key in _cache:
        return _cache[key]
    m = _mat("depth_gradient")
    n, l = m.node_tree.nodes, m.node_tree.links
    out = n.new("ShaderNodeOutputMaterial"); em = n.new("ShaderNodeEmission")
    geo = n.new("ShaderNodeNewGeometry"); sep = n.new("ShaderNodeSeparateXYZ")
    mr = n.new("ShaderNodeMapRange"); ramp = n.new("ShaderNodeValToRGB")
    mr.inputs["From Min"].default_value = z_top; mr.inputs["From Max"].default_value = z_bot
    mr.inputs["To Min"].default_value = 0.0; mr.inputs["To Max"].default_value = 1.0
    ramp.color_ramp.elements[0].color = (top[0], top[1], top[2], 1)
    ramp.color_ramp.elements[1].color = (bottom[0], bottom[1], bottom[2], 1)
    l.new(geo.outputs["Position"], sep.inputs["Vector"]); l.new(sep.outputs["Z"], mr.inputs["Value"])
    l.new(mr.outputs["Result"], ramp.inputs["Fac"]); l.new(ramp.outputs["Color"], em.inputs["Color"])
    l.new(em.outputs["Emission"], out.inputs["Surface"])
    _cache[key] = m
    return m


# ----------------------------------------------------------------- mesh builders
def add_outline(o, w=0.05):
    """Inverted-hull ink outline: solidify with flipped normals + black back-face-culled material."""
    o.data.materials.append(outline_mat())
    idx = len(o.data.materials) - 1
    m = o.modifiers.new("Outline", 'SOLIDIFY')
    m.thickness = w; m.offset = 1; m.use_flip_normals = True
    m.material_offset = idx; m.material_offset_rim = idx


def _finish(name, bm, mat, c, loc, parent, rot, smooth, outline, bevel):
    me = bpy.data.meshes.new(PREFIX + name)
    bm.to_mesh(me); bm.free(); me.update()
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    o = add(name, me, c, loc, parent, rot)
    if mat is not None:
        me.materials.append(mat)
    if bevel > 0:
        b = o.modifiers.new("Bevel", 'BEVEL'); b.width = bevel; b.segments = 2; b.limit_method = 'ANGLE'
    if outline > 0:
        add_outline(o, outline)
    return o


def _orient(bm, axis):
    if axis == 'X':
        bmesh.ops.transform(bm, matrix=Matrix.Rotation(math.pi / 2, 4, 'Y'), verts=bm.verts)
    elif axis == 'Y':
        bmesh.ops.transform(bm, matrix=Matrix.Rotation(-math.pi / 2, 4, 'X'), verts=bm.verts)


def box(name, size, loc, mat, c, parent=None, rot=(0, 0, 0), bevel=0.05, outline=0.04, smooth=False):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.transform(bm, matrix=Matrix.Diagonal((size[0], size[1], size[2], 1)), verts=bm.verts)
    return _finish(name, bm, mat, c, loc, parent, rot, smooth, outline, bevel)


def cyl(name, r, depth, axis, loc, mat, c, parent=None, rot=(0, 0, 0), seg=24, r2=None, outline=0.04, bevel=0.0, smooth=False):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=r,
                          radius2=(r if r2 is None else r2), depth=depth)
    _orient(bm, axis)
    return _finish(name, bm, mat, c, loc, parent, rot, smooth, outline, bevel)


def sphere(name, r, loc, mat, c, parent=None, scale=(1, 1, 1), seg=20, outline=0.04, rot=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=max(8, seg // 2), radius=r)
    bmesh.ops.transform(bm, matrix=Matrix.Diagonal((scale[0], scale[1], scale[2], 1)), verts=bm.verts)
    return _finish(name, bm, mat, c, loc, parent, rot, True, outline, 0.0)


def torus(name, R, r, axis, loc, mat, c, parent=None, rot=(0, 0, 0), nR=40, nr=10, outline=0.03):
    bm = bmesh.new(); vs = []
    for i in range(nR):
        a = TAU * i / nR
        ring = []
        for j in range(nr):
            b = TAU * j / nr
            rad = R + r * math.cos(b)
            ring.append(bm.verts.new((rad * math.cos(a), rad * math.sin(a), r * math.sin(b))))
        vs.append(ring)
    for i in range(nR):
        for j in range(nr):
            bm.faces.new((vs[i][j], vs[(i + 1) % nR][j], vs[(i + 1) % nR][(j + 1) % nr], vs[i][(j + 1) % nr]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    _orient(bm, axis)
    return _finish(name, bm, mat, c, loc, parent, rot, True, outline, 0.0)


def loft(name, rings, closed, mat, c, caps=False, loc=(0, 0, 0), parent=None, rot=(0, 0, 0), smooth=True, outline=0.0):
    """Skin a list of vertex rings. Axis of revolution = local X (used for the radial normal test)."""
    bm = bmesh.new()
    vr = [[bm.verts.new(p) for p in ring] for ring in rings]
    n = len(rings[0])
    for i in range(len(rings) - 1):
        for j in range(n if closed else n - 1):
            j2 = (j + 1) % n
            bm.faces.new((vr[i][j], vr[i][j2], vr[i + 1][j2], vr[i + 1][j]))
    if caps and closed:
        bm.faces.new(vr[0][::-1]); bm.faces.new(vr[-1])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    else:
        bm.normal_update()
        s = 0.0
        for f in bm.faces:
            ctr = f.calc_center_median()
            s += f.normal.dot(Vector((0, ctr.y, ctr.z)))
        if s < 0:
            bmesh.ops.reverse_faces(bm, faces=bm.faces)
    return _finish(name, bm, mat, c, loc, parent, rot, smooth, outline, 0.0)


def linspace(a, b, k):
    return [a + (b - a) * i / (k - 1) for i in range(k)]


def shell(name, xs, rfun, a0, a1, thick, mat, c, loc=(0, 0, 0), parent=None, n=28, aspect=1.0, outline=0.07, rot=(0, 0, 0)):
    """Thin hull shell around local X. Angles a0..a1 measured so y=r*cos, z=r*sin
    (top half = 0..pi, bottom = pi..2pi, left(y<0) = pi/2..3pi/2). Full ring if a1-a0 = 2pi."""
    full = abs((a1 - a0) - TAU) < 1e-6
    rings = []
    for x in xs:
        r = rfun(x)
        cnt = n if full else n + 1
        rings.append([Vector((x, r * math.cos(a0 + (a1 - a0) * k / n), r * aspect * math.sin(a0 + (a1 - a0) * k / n)))
                      for k in range(cnt)])
    o = loft(name, rings, full, mat, c, loc=loc, parent=parent, rot=rot)
    w = o.modifiers.new("Wall", 'SOLIDIFY'); w.thickness = thick; w.offset = -1
    if outline > 0:
        add_outline(o, outline)
    return o


def spindle(name, xs, rfun, mat, c, loc=(0, 0, 0), parent=None, n=24, aspect=1.0, outline=0.05, rot=(0, 0, 0)):
    """Closed streamlined body around local X with end caps."""
    rings = [[Vector((x, rfun(x) * math.cos(TAU * k / n), rfun(x) * aspect * math.sin(TAU * k / n))) for k in range(n)] for x in xs]
    return loft(name, rings, True, mat, c, caps=True, loc=loc, parent=parent, rot=rot, outline=outline)


def label(text, c, cam, loc, parent=None, size=1.5, color=(1, 1, 1)):
    """Billboard text with a dark stroke; always faces the camera."""
    cu = bpy.data.curves.new(PREFIX + "txt_" + text, 'FONT')
    cu.body = text; cu.size = size; cu.align_x = 'CENTER'; cu.align_y = 'CENTER'; cu.extrude = 0.04
    o = add("Label_" + text, cu, c, loc, parent)
    o.data.materials.append(emit("label_" + str(color), color, 1.0))
    st = bpy.data.curves.new(PREFIX + "stroke_" + text, 'FONT')
    st.body = text; st.size = size; st.align_x = 'CENTER'; st.align_y = 'CENTER'; st.bevel_depth = size * 0.055; st.extrude = 0.02
    so = add("LabelStroke_" + text, st, c, (0, 0, -0.07), o)
    so.data.materials.append(outline_mat())
    con = o.constraints.new('TRACK_TO'); con.target = cam; con.track_axis = 'TRACK_Z'; con.up_axis = 'UP_Y'
    return o


# ----------------------------------------------------------------- animation helpers
def key(obj, prop, frame, value, interp='BEZIER'):
    bpy.context.preferences.edit.keyframe_new_interpolation_type = interp
    setattr(obj, prop, value)
    obj.keyframe_insert(data_path=prop, frame=frame)


def move(o, f0, f1, p0, p1, interp='BEZIER'):
    key(o, "location", f0, p0, interp); key(o, "location", f1, p1, interp)


def scale_to(o, f0, f1, s0, s1, interp='BEZIER'):
    key(o, "scale", f0, (s0,) * 3 if isinstance(s0, (int, float)) else s0, interp)
    key(o, "scale", f1, (s1,) * 3 if isinstance(s1, (int, float)) else s1, interp)


def rot_to(o, f0, f1, r0, r1, interp='BEZIER'):
    key(o, "rotation_euler", f0, r0, interp); key(o, "rotation_euler", f1, r1, interp)


def _vis(o, f, on):
    key(o, "hide_render", f, not on, 'CONSTANT'); key(o, "hide_viewport", f, not on, 'CONSTANT')


def show_during(o, f_on, f_off=None, children=True):
    """Visible from f_on (until f_off). Hidden before. Applies to the whole family (hide isn't inherited)."""
    for ob in (family(o) if children else [o]):
        if f_on > 1:
            _vis(ob, 1, False)
        _vis(ob, f_on, True)
        if f_off is not None:
            _vis(ob, f_off, False)


def hide_after(o, f):
    for ob in family(o):
        _vis(ob, 1, True); _vis(ob, f, False)


def pop(o, f, dur=10, f_off=None, s=1.0):
    """Appear at frame f with an overshoot scale-in (and optionally vanish at f_off with a shrink)."""
    show_during(o, f, (f_off + 6) if f_off else None, children=True)
    key(o, "scale", 1, (0.001,) * 3, 'CONSTANT')
    scale_to(o, f, f + dur, 0.001, s, 'BACK')
    if f_off:
        scale_to(o, f_off, f_off + 6, s, 0.001, 'BEZIER')


def spin(o, axis, f0, f1, revs):
    r0 = [0, 0, 0]; r1 = [0, 0, 0]; r1[axis] = TAU * revs
    rot_to(o, f0, f1, tuple(r0), tuple(r1), 'LINEAR')

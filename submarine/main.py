"""
SUBMARINE CARGO TRANSPORT  -  iterative mechanical-comedy explainer
Blender 4.0.2 / bpy.  One script builds the whole scene, animates it and (optionally) renders it.

    blender -b -P main.py                                   # build scene, save submarine_cargo.blend (no render)
    blender -b -P main.py -- --still 12.5 --scale 50        # one test still at t = 12.5 s, half resolution
    blender -b -P main.py -- --beat-stills --scale 50       # one still per beat
    blender -b -P main.py -- --render                       # full animation -> renders/frames/frame_0001.png ...
    blender -b -P main.py -- --render --frames 1 600        # a chunk (safe to run several chunks in parallel)

See README.txt for every flag.  Everything is procedural: no external models, textures or fonts.
"""
import bpy, bmesh, math, os, sys, time, random
from math import sin, cos, tan, sqrt, atan2, radians, degrees, pi
from mathutils import Vector, Matrix

# =====================================================================================
#  USER CONFIG  (edit freely)
# =====================================================================================
FPS               = 30
RES_X, RES_Y      = 1080, 1920          # vertical 9:16
SAMPLES           = 32                  # Eevee TAA samples per frame
WORDS_PER_SECOND  = 2.7                 # narration pace used to time captions / action to words
LEAD_IN           = 0.30                # silence at the start of every beat before the first word (s)
BEAT_PAD          = 0.45                # breathing room after the last word of a beat (s)
CAPTION_MAX_CHARS = 19                  # per caption line
OUT_DIR           = "renders"           # relative to this script (or pass --out)
AMBER_HEX         = "#F5B041"           # new-part highlight colour

# One entry per narration paragraph.  'min' = minimum beat length in seconds (action needs room).
BEATS = [
 dict(key="hook",   min=10.0, text="If we send an ordinary cargo ship straight across a submarine-patrolled ocean, it won't make it because torpedoes and deck guns tear right through it."),
 dict(key="dive",   min=7.0,  text="So first, we drop the whole ship below the surface where waves and gunners can't see us."),
 dict(key="hull",   min=12.0, text="Then we give it a thick pressure hull so deep water crushes the outside, not us, and fill ballast tanks with water to sink or blow air in to rise."),
 dict(key="mast",   min=10.0, text="But underwater we're blind and running out of air, so we add a periscope and a snorkel mast to pull air in near the surface."),
 dict(key="drive",  min=11.5, text="Now we can sneak past patrols, but diesel engines need oxygen and leave a trail, so we switch to quiet electric drive underwater and nuclear power for long range."),
 dict(key="job",    min=6.0,  text="Next we get a real job: moving heavy containers to a blocked port without surfacing."),
 dict(key="hatch",  min=10.0, text="So we stretch the hull into a long cylinder and mount a wide hatch door with rollers so cargo slides straight out on the seabed."),
 dict(key="big",    min=4.6,  text="But what about oversized machinery that won't fit inside?"),
 dict(key="cradle", min=8.8,  text="We lock it into a streamlined cradle under the belly and release it on arrival."),
 dict(key="payoff", min=10.0, text="Congratulations, you've now got a submarine cargo transport, one hull that moves heavy freight unseen where surface ships can't go."),
]
# words highlighted amber in the captions
HIGHLIGHT_WORDS = {"torpedoes","guns","below","pressure","hull","ballast","periscope","snorkel","electric","nuclear",
                   "containers","blocked","hatch","rollers","oversized","cradle","release","submarine","cargo","unseen","blind","trail"}

# =====================================================================================
#  SCENE RESET / REGISTRY
# =====================================================================================
scene = None
COLL  = {}
REG   = {}       # material registry: key -> dict(mat, tint, alpha, base)
S     = {}       # object registry for the story code
VIS   = {}       # object name -> [(frame, hidden)]
RNG   = random.Random(42)   # every random choice in the script comes from this seeded generator
SCRIPT_DIR = os.getcwd()

def init_scene():
    global scene
    if bpy.app.background:
        bpy.ops.wm.read_factory_settings(use_empty=True)
    else:
        for o in list(bpy.data.objects): bpy.data.objects.remove(o, do_unlink=True)
    scene = bpy.context.scene
    for c in list(bpy.data.collections): bpy.data.collections.remove(c)
    root = bpy.data.collections.new("Submarine_Cargo"); scene.collection.children.link(root)
    for n in ("Environment", "Enemies", "Vessel", "FX", "Camera_HUD"):
        c = bpy.data.collections.new(n); root.children.link(c); COLL[n] = c

def lin(c): return tuple(x ** 2.2 for x in c)           # palette authored in sRGB, shaders want linear
def hex2rgb(h): h = h.lstrip("#"); return tuple(int(h[i:i+2], 16) / 255 for i in (0, 2, 4))
AMBER = hex2rgb(AMBER_HEX)

# =====================================================================================
#  MATERIALS  (toon ramp via Shader-to-RGB, per-material amber "Tint" and optional "Alpha" nodes)
# =====================================================================================
def toon(key, col, alpha=None, stops=(0.0, 0.36, 0.62), rc=((0.50,0.54,0.68),(0.80,0.83,0.90),(1,1,1))):
    if key in REG: return REG[key]['mat']
    m = bpy.data.materials.new("M_" + key); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear(); N = nt.nodes.new; L = nt.links.new
    out = N('ShaderNodeOutputMaterial'); em = N('ShaderNodeEmission'); df = N('ShaderNodeBsdfDiffuse')
    s2r = N('ShaderNodeShaderToRGB'); rp = N('ShaderNodeValToRGB')
    mul = N('ShaderNodeMixRGB'); tnt = N('ShaderNodeMixRGB'); tv = N('ShaderNodeValue'); tv.name = 'Tint'
    rp.color_ramp.interpolation = 'CONSTANT'
    el = rp.color_ramp.elements; el[0].position, el[1].position = stops[0], stops[1]; e3 = el.new(stops[2])
    for e, c in zip((el[0], el[1], e3), rc): e.color = (*c, 1)
    tnt.blend_type = 'MIX'; tnt.inputs[1].default_value = (*lin(col), 1); tnt.inputs[2].default_value = (*lin(AMBER), 1)
    mul.blend_type = 'MULTIPLY'; mul.inputs[0].default_value = 1.0
    L(tv.outputs[0], tnt.inputs[0]); L(df.outputs[0], s2r.inputs[0]); L(s2r.outputs[0], rp.inputs[0])
    L(rp.outputs[0], mul.inputs[1]); L(tnt.outputs[0], mul.inputs[2]); L(mul.outputs[0], em.inputs[0])
    av = None
    if alpha is None:
        L(em.outputs[0], out.inputs[0])
    else:
        av = N('ShaderNodeValue'); av.name = 'Alpha'; av.outputs[0].default_value = alpha
        tr = N('ShaderNodeBsdfTransparent'); mx = N('ShaderNodeMixShader')
        L(av.outputs[0], mx.inputs[0]); L(tr.outputs[0], mx.inputs[1]); L(em.outputs[0], mx.inputs[2]); L(mx.outputs[0], out.inputs[0])
        set_blend(m)
    REG[key] = dict(mat=m, tint=tv.outputs[0], alpha=(av.outputs[0] if av else None), base=col)
    return m

def set_blend(m):
    m.blend_method = 'BLEND'; m.use_backface_culling = False
    try: m.shadow_method = 'NONE'
    except Exception: pass
    try: m.show_transparent_back = False
    except Exception: pass

def emit(key, col, strength=1.0, alpha=None):
    if key in REG: return REG[key]['mat']
    m = bpy.data.materials.new("M_" + key); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear(); N = nt.nodes.new; L = nt.links.new
    out = N('ShaderNodeOutputMaterial'); em = N('ShaderNodeEmission'); em.name = 'Emit'
    em.inputs[0].default_value = (*lin(col), 1); em.inputs[1].default_value = strength
    av = None
    if alpha is None: L(em.outputs[0], out.inputs[0])
    else:
        av = N('ShaderNodeValue'); av.name = 'Alpha'; av.outputs[0].default_value = alpha
        tr = N('ShaderNodeBsdfTransparent'); mx = N('ShaderNodeMixShader')
        L(av.outputs[0], mx.inputs[0]); L(tr.outputs[0], mx.inputs[1]); L(em.outputs[0], mx.inputs[2]); L(mx.outputs[0], out.inputs[0]); set_blend(m)
    REG[key] = dict(mat=m, tint=None, alpha=(av.outputs[0] if av else None), base=col, emit=em.inputs[0], strength=em.inputs[1])
    return m

def gradient(key, stops, alpha_stops=None, lo=-70.0, hi=70.0):
    """Emission gradient driven by world-space Z.  stops: [(z, rgb)], alpha_stops: [(z, a)]"""
    if key in REG: return REG[key]['mat']
    m = bpy.data.materials.new("M_" + key); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear(); N = nt.nodes.new; L = nt.links.new
    out = N('ShaderNodeOutputMaterial'); em = N('ShaderNodeEmission'); geo = N('ShaderNodeNewGeometry'); sep = N('ShaderNodeSeparateXYZ')
    mr = N('ShaderNodeMapRange'); mr.inputs[1].default_value = lo; mr.inputs[2].default_value = hi
    mr.inputs[3].default_value = 0.0; mr.inputs[4].default_value = 1.0; mr.clamp = True
    L(geo.outputs['Position'], sep.inputs[0]); L(sep.outputs['Z'], mr.inputs[0])
    def ramp(pts, color):
        r = nt.nodes.new('ShaderNodeValToRGB'); r.color_ramp.interpolation = 'LINEAR'
        pts = sorted(pts, key=lambda p: p[0]); el = r.color_ramp.elements
        pos = [(z - lo) / (hi - lo) for z, _ in pts]
        el[0].position = pos[0]; el[1].position = pos[-1]
        for p_ in pos[1:-1]: el.new(p_)                   # add the inner stops by position so the ramp stays sorted
        for e, (z, c) in zip(el, pts): e.color = (*(lin(c) if color else (c, c, c)), 1)
        nt.links.new(mr.outputs[0], r.inputs[0]); return r
    r = ramp(stops, True); L(r.outputs[0], em.inputs[0])
    if alpha_stops is None: L(em.outputs[0], out.inputs[0])
    else:
        ar = ramp(alpha_stops, False); tr = N('ShaderNodeBsdfTransparent'); mx = N('ShaderNodeMixShader')
        L(ar.outputs[0], mx.inputs[0]); L(tr.outputs[0], mx.inputs[1]); L(em.outputs[0], mx.inputs[2]); L(mx.outputs[0], out.inputs[0]); set_blend(m)
    REG[key] = dict(mat=m, tint=None, alpha=None, base=None); return m

def M(key): return REG[key]['mat']
OUTLINE_COL = (0.015, 0.025, 0.045)
def outline_mat(key='outline', alpha=None):
    k = key
    if k in REG: return REG[k]['mat']
    return emit(k, OUTLINE_COL, 1.0, alpha) if alpha is not None else _outline_plain(k)
def _outline_plain(k):
    m = emit(k, OUTLINE_COL, 1.0); m.use_backface_culling = True; return m

def build_palette():
    P = dict(
        hull_low=(0.74,0.20,0.16), hull_up=(0.17,0.25,0.38), deck=(0.80,0.70,0.50), bridge=(0.92,0.92,0.90), glass=(0.10,0.18,0.26),
        funnel=(0.80,0.16,0.14), funnel_top=(0.10,0.10,0.12), mast=(0.55,0.58,0.62),
        c_red=(0.85,0.25,0.20), c_blue=(0.22,0.44,0.80), c_yel=(0.93,0.74,0.18), c_grn=(0.25,0.62,0.38), c_org=(0.90,0.46,0.16),
        steel=(0.46,0.52,0.60), dark=(0.16,0.18,0.22), rust=(0.45,0.25,0.15),
        enemy_hull=(0.33,0.38,0.30), enemy_dark=(0.24,0.12,0.14), enemy_red=(0.80,0.14,0.14), enemy_gray=(0.66,0.68,0.66),
        torp=(0.62,0.66,0.60), torp_band=(0.80,0.14,0.14),
        phull_out=(0.34,0.44,0.58), phull_in=(0.16,0.22,0.32), cut=(0.96,0.90,0.74), rib=(0.55,0.62,0.72),
        sail=(0.30,0.40,0.54), peri=(0.62,0.66,0.72), lens=(0.35,0.85,0.95),
        diesel=(0.30,0.58,0.34), diesel_b=(0.20,0.34,0.24), motor=(0.80,0.45,0.18), batt=(0.25,0.52,0.82), shield=(0.78,0.80,0.82),
        hazard=(0.95,0.78,0.15), core=(0.35,0.95,0.45),
        prop=(0.82,0.62,0.22), shaft=(0.64,0.68,0.74), valve=(0.84,0.18,0.16), pipe=(0.72,0.74,0.78),
        rail=(0.40,0.44,0.52), roller=(0.80,0.82,0.86), hatch=(0.42,0.52,0.68),
        machine=(0.90,0.42,0.12), machine_dk=(0.30,0.32,0.38), cradle=(0.26,0.30,0.38), fairing=(0.58,0.66,0.78),
        sand=(0.78,0.68,0.50), rock=(0.40,0.46,0.54), rock_dk=(0.26,0.32,0.40), cloud=(0.98,0.98,1.0), net=(0.22,0.26,0.30),
        buoy_r=(0.88,0.22,0.18), buoy_w=(0.95,0.95,0.92), mine=(0.28,0.30,0.34), pier=(0.55,0.56,0.58), pile=(0.35,0.30,0.26),
        crane=(0.92,0.62,0.14), warehouse=(0.62,0.40,0.34), drop=(0.20,0.28,0.34), smoke=(0.40,0.40,0.42), white=(0.96,0.96,0.98),
        foam=(0.90,0.97,1.0), spray=(0.85,0.95,1.0),
    )
    for k, v in P.items(): toon(k, v)
    toon('water_surf', (0.12,0.55,0.72), alpha=0.55, stops=(0.0, 0.20, 0.30), rc=((0.70,0.78,0.88),(0.88,0.93,0.97),(1,1,1)))
    toon('tank_glass', (0.55,0.80,0.95), alpha=0.35)
    toon('tank_water', (0.10,0.50,0.85), alpha=0.85)
    toon('hullF_out', P['phull_out'], alpha=1.0); toon('hullF_in', P['phull_in'], alpha=1.0); toon('hullF_cut', P['cut'], alpha=1.0)
    outline_mat('outline'); outline_mat('outlineF', alpha=1.0)
    emit('glow_orange', (1.0, 0.50, 0.08), 6.0); emit('glow_white', (1, 1, 1), 5.0); emit('glow_green', (0.30, 1.0, 0.45), 4.0)
    emit('bubble', (0.80, 0.97, 1.0), 1.0, alpha=0.75); emit('ring_cyan', (0.45, 0.95, 1.0), 2.0, alpha=0.8)
    emit('arrow', (0.30, 0.65, 1.0), 2.0); emit('amber_glow', AMBER, 3.0, alpha=0.5)
    emit('white_e', (1, 1, 1), 1.0); emit('black_e', (0.02, 0.02, 0.03), 1.0); emit('amber_e', AMBER, 1.0)
    emit('hud_bg', (0.05, 0.08, 0.12), 1.0, alpha=0.75); emit('hud_fill', (0.30, 0.85, 0.40), 1.0)
    emit('wipe', (1.0, 1.0, 1.0), 1.0, alpha=0.0); emit('view_cone', (1.0, 0.85, 0.35), 1.5, alpha=0.28)
    emit('dust', (0.82, 0.74, 0.58), 1.0, alpha=0.7)

# =====================================================================================
#  MESH HELPERS
# =====================================================================================
AXROT = {'Z': Matrix.Identity(4), 'Y': Matrix.Rotation(radians(-90), 4, 'X'), 'X': Matrix.Rotation(radians(90), 4, 'Y')}
def cyl(bm, r, d, c=(0,0,0), ax='Z', seg=28, r2=None):
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=r, radius2=r if r2 is None else r2, depth=d,
                          matrix=Matrix.Translation(c) @ AXROT[ax])
def box(bm, c, s):
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation(c) @ Matrix.Diagonal((s[0], s[1], s[2], 1)))
def sph(bm, r, c=(0,0,0), sc=(1,1,1), seg=14):
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=max(6, seg // 2), radius=r, matrix=Matrix.Translation(c) @ Matrix.Diagonal((sc[0], sc[1], sc[2], 1)))
def ico(bm, r, c=(0,0,0), sc=(1,1,1), sub=1):
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r, matrix=Matrix.Translation(c) @ Matrix.Diagonal((sc[0], sc[1], sc[2], 1)))
def pipe(bm, a, b, r, seg=10):
    a, b = Vector(a), Vector(b); d = b - a
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=r, radius2=r, depth=d.length,
                          matrix=Matrix.Translation((a + b) / 2) @ d.to_track_quat('Z', 'Y').to_matrix().to_4x4())
def prism(bm, pts, z0, z1):
    lo = [bm.verts.new((x, y, z0)) for x, y in pts]; hi = [bm.verts.new((x, y, z1)) for x, y in pts]; n = len(pts)
    bm.faces.new(lo[::-1]); bm.faces.new(hi)
    for i in range(n): bm.faces.new((lo[i], lo[(i + 1) % n], hi[(i + 1) % n], hi[i]))
def xf(bm, mat): bmesh.ops.transform(bm, matrix=mat, verts=bm.verts)
def fixn(bm): bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])

def revolve(bm, pts, a0, a1, steps, tags, cut_idx, offset=(0, 0, 0)):
    """Spin a closed (x, r) profile about the X axis from angle a0..a1 (angle measured from +Z toward +Y).
       tags[i] = material index of the surface swept by edge pts[i]->pts[i+1].  Cut faces get cut_idx."""
    ox, oy, oz = offset; angs = [a0 + (a1 - a0) * j / steps for j in range(steps + 1)]; V = {}
    def vert(k, j):
        x, r = pts[k]; key = (k, 0) if r < 1e-6 else (k, j)
        if key not in V:
            a = angs[key[1]]; V[key] = bm.verts.new((x + ox, r * sin(a) + oy, r * cos(a) + oz))
        return V[key]
    def dedupe(vs):
        u = []
        for v in vs:
            if not u or u[-1] is not v: u.append(v)
        if len(u) > 1 and u[0] is u[-1]: u.pop()
        return u
    n = len(pts)
    for k in range(n):
        k2 = (k + 1) % n
        for j in range(steps):
            u = dedupe([vert(k, j), vert(k, j + 1), vert(k2, j + 1), vert(k2, j)])
            if len(u) >= 3:
                try: f = bm.faces.new(u); f.material_index = tags[k]; f.smooth = True
                except ValueError: pass
    for j in (0, steps):
        u = dedupe([vert(k, j) for k in range(n)])
        if len(u) >= 3:
            try: f = bm.faces.new(u); f.material_index = cut_idx
            except ValueError: pass
    fixn(bm)

def mk(name, bm, mats, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), ol=0.025, smooth=True, bevel=0.0, coll='Vessel', fix=True, olm='outline'):
    if fix: fixn(bm)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); COLL[coll].objects.link(o); o.location = loc; o.rotation_euler = rot
    for m in mats: me.materials.append(m if not isinstance(m, str) else M(m))
    if smooth:
        for p in me.polygons: p.use_smooth = True
        if hasattr(me, 'use_auto_smooth'): me.use_auto_smooth = True; me.auto_smooth_angle = radians(38)
    if bevel:
        b = o.modifiers.new("Bevel", 'BEVEL'); b.width = bevel; b.segments = 2; b.limit_method = 'ANGLE'
    if ol:
        n = len(me.materials)
        for _ in range(n): me.materials.append(M(olm))
        s = o.modifiers.new("Outline", 'SOLIDIFY'); s.thickness = ol; s.offset = 1; s.use_flip_normals = True
        s.use_rim = False; s.material_offset = n; s.material_offset_rim = n
    if parent: o.parent = parent
    return o

def E(name, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), coll='Vessel', size=0.3):
    e = bpy.data.objects.new(name, None); e.empty_display_size = size; COLL[coll].objects.link(e)
    e.location = loc; e.rotation_euler = rot
    if parent: e.parent = parent
    return e

def family(o): return [o] + list(o.children_recursive)

# =====================================================================================
#  TIMELINE  (narration -> beats -> frames)
# =====================================================================================
BEAT_T0, BEAT_DUR, WORDT, TOTAL_S, NFRAMES = [], [], [], 0.0, 0
def FR(sec): return int(round(sec * FPS)) + 1

def build_timeline(voice_len=None, beat_starts=None):
    global BEAT_T0, BEAT_DUR, WORDT, TOTAL_S, NFRAMES
    nw = [len(b['text'].split()) for b in BEATS]
    dur = [max(b['min'], LEAD_IN + n / WORDS_PER_SECOND + BEAT_PAD) for b, n in zip(BEATS, nw)]
    speech = [n / WORDS_PER_SECOND for n in nw]
    if beat_starts:
        t0 = list(beat_starts); dur = [t0[i + 1] - t0[i] for i in range(len(t0) - 1)] + [dur[-1]]
        speech = [min(s, d - LEAD_IN - 0.15) for s, d in zip(speech, dur)]
    elif voice_len:
        k = voice_len / sum(dur); dur = [d * k for d in dur]; speech = [s * k for s in speech]
        t0 = [sum(dur[:i]) for i in range(len(dur))]
    else:
        t0 = [sum(dur[:i]) for i in range(len(dur))]
    BEAT_T0, BEAT_DUR, WORDT = t0, dur, []
    for i, b in enumerate(BEATS):
        words = b['text'].split(); wts = []
        for w in words:
            x = len(w.strip(",.:;—-")) + 1.0
            if w.endswith((",", ":", ";")): x += 3.5
            if w.endswith("."): x += 5.0
            wts.append(x)
        tot = sum(wts); t = t0[i] + LEAD_IN; out = []
        for w, x in zip(words, wts):
            d = speech[i] * x / tot; out.append((w.strip(",.:;—-").lower(), t, t + d)); t += d
        WORDT.append(out)
    TOTAL_S = t0[-1] + dur[-1]; NFRAMES = int(round(TOTAL_S * FPS))

def tb(i, frac): return FR(BEAT_T0[i] + frac * BEAT_DUR[i])                 # frame at a fraction of beat i
def ts(i, sec):  return FR(BEAT_T0[i] + sec)                                 # frame at seconds into beat i
def wf(i, word, off=0.0, nth=0):
    """frame at which narration word `word` (prefix match) starts in beat i (+off seconds)"""
    hits = [w for w in WORDT[i] if w[0].startswith(word)]
    if len(hits) <= nth: raise KeyError("word %r not in beat %d" % (word, i))
    return FR(hits[nth][1] + off)
def wsec(i, word, nth=0):
    return [w for w in WORDT[i] if w[0].startswith(word)][nth][1]

# =====================================================================================
#  ANIMATION HELPERS
# =====================================================================================
def _interp(kind): bpy.context.preferences.edit.keyframe_new_interpolation_type = kind
def kloc(o, f, v, i='BEZIER'): _interp(i); o.location = v; o.keyframe_insert('location', frame=f)
def krot(o, f, v, i='BEZIER'): _interp(i); o.rotation_euler = v; o.keyframe_insert('rotation_euler', frame=f)
def kscl(o, f, v, i='BEZIER'):
    _interp(i); o.scale = (v, v, v) if isinstance(v, (int, float)) else v; o.keyframe_insert('scale', frame=f)
def kval(sock, f, v, i='BEZIER'): _interp(i); sock.default_value = v; sock.keyframe_insert('default_value', frame=f)
def kidx(o, path, idx, f, v, i='BEZIER'):
    _interp(i); a = getattr(o, path); a[idx] = v; o.keyframe_insert(path, index=idx, frame=f)

def show(o, f):
    for m in family(o): VIS.setdefault(m.name, []).append((f, False))
def hide(o, f):
    for m in family(o): VIS.setdefault(m.name, []).append((f, True))
def hidden_at_start(o): hide(o, 1)
def apply_vis():
    _interp('CONSTANT')
    for name, seq in VIS.items():
        o = bpy.data.objects[name]; seq = sorted(seq, key=lambda s: s[0])      # stable: later call wins on the same frame
        byf = {}
        for f, h in seq: byf[f] = h
        fs = sorted(byf)
        if fs[0] > 1: byf[1] = not byf[fs[0]]; fs.insert(0, 1)
        for f in fs:
            o.hide_render = byf[f]; o.keyframe_insert('hide_render', frame=f)
    _interp('BEZIER')

def pop(o, f, s=1.0, dur=10):
    """spawn with a squash-and-settle scale pop"""
    sv = o.scale.copy() if hasattr(o.scale, 'copy') else Vector((1, 1, 1))
    base = Vector((s, s, s)) if isinstance(s, (int, float)) else Vector(s)
    kscl(o, 1, Vector((0.001, 0.001, 0.001)))
    kscl(o, f - 1, Vector((0.001, 0.001, 0.001)))
    kscl(o, f + int(dur * 0.6), base * 1.13); kscl(o, f + dur, base)
    show(o, f)
def unpop(o, f, s=1.0, dur=8):
    base = Vector((s, s, s)) if isinstance(s, (int, float)) else Vector(s)
    kscl(o, f, base); kscl(o, f + dur, Vector((0.001, 0.001, 0.001))); hide(o, f + dur)

def hl(key, f, hold=24):
    """amber highlight: tint a material up then ease back to its base colour over ~0.5 s"""
    t = REG[key]['tint']
    kval(t, max(1, f - 1), 0.0); kval(t, f + 5, 1.0); kval(t, f + 5 + hold, 1.0); kval(t, f + 5 + hold + 15, 0.0)

# =====================================================================================
#  FX LIBRARY  (shared meshes, deterministic keyframed bursts)
# =====================================================================================
_SH = {}
def shared(kind, matkey, ol=False):
    k = (kind, matkey, ol)
    if k in _SH: return _SH[k]
    bm = bmesh.new()
    if kind == 'sph': sph(bm, 1.0, seg=10)
    elif kind == 'box': box(bm, (0, 0, 0), (1, 1, 1))
    elif kind == 'cyl': cyl(bm, 1.0, 1.0, seg=16)
    fixn(bm); me = bpy.data.meshes.new("sh_%s_%s" % (kind, matkey)); bm.to_mesh(me); bm.free()
    me.materials.append(M(matkey))
    if ol: me.materials.append(M('outline'))
    for p in me.polygons: p.use_smooth = (kind != 'box')
    _SH[k] = me; return me

def fx(name, kind, matkey, loc, sc, ol=False, parent=None, olt=0.07):
    o = bpy.data.objects.new(name, shared(kind, matkey, ol)); COLL['FX'].objects.link(o)
    o.location = loc; o.scale = sc if not isinstance(sc, (int, float)) else (sc, sc, sc)
    if ol:
        s = o.modifiers.new('Outline', 'SOLIDIFY'); s.thickness = olt; s.offset = 1; s.use_flip_normals = True
        s.use_rim = False; s.material_offset = 1; s.material_offset_rim = 1
    if parent: o.parent = parent
    return o

def bubbles(origin, f0, n=22, rise=3.0, spread=0.6, dur=1.5, size=0.10, drift=0.0):
    ox, oy, oz = origin
    for _ in range(n):
        st = f0 + int(RNG.random() * 0.7 * FPS); d = int(dur * FPS * (0.7 + 0.6 * RNG.random()))
        p0 = (ox + (RNG.random() - .5) * spread, oy + (RNG.random() - .5) * spread * .4, oz)
        p1 = (p0[0] + drift + (RNG.random() - .5) * spread, p0[1], p0[2] + rise * (0.7 + 0.6 * RNG.random()))
        s = size * (0.6 + 0.9 * RNG.random()); o = fx("Bubble", 'sph', 'bubble', p0, s)
        kloc(o, st, p0, 'LINEAR'); kloc(o, st + d, p1, 'LINEAR'); kscl(o, st, s); kscl(o, st + d, 0.001)
        hidden_at_start(o); show(o, st); hide(o, st + d)

def splash(x, y, f0, big=1.0):
    ring = fx("SplashRing", 'cyl', 'foam', (x, y, 0.06), (0.2, 0.2, 0.03)); hidden_at_start(ring); show(ring, f0)
    kscl(ring, f0, (0.2, 0.2, 0.03), 'LINEAR'); kscl(ring, f0 + 16, (1.5 * big, 1.5 * big, 0.01), 'LINEAR'); hide(ring, f0 + 17)
    for i in range(9):
        a = 2 * pi * i / 9; s = 0.13 * big; o = fx("Drop", 'sph', 'spray', (x, y, 0.1), s, ol=False)
        vx, vy = cos(a) * 0.9 * big, sin(a) * 0.5 * big; hidden_at_start(o); show(o, f0)
        for j in range(0, 19, 3):
            t = j / FPS; kloc(o, f0 + j, (x + vx * t * 1.6, y + vy * t, 0.1 + 3.6 * big * t - 6.0 * big * t * t), 'LINEAR')
        hide(o, f0 + 19)

def puff(loc, f0, life=2.0, size=0.5, rise=0.6, drift=(0, 0), matkey='smoke', ol=True):
    o = fx("Puff", 'sph', matkey, loc, 0.01, ol=ol); hidden_at_start(o); show(o, f0); n = int(life * FPS)
    kscl(o, f0, 0.01); kscl(o, f0 + 8, size); kscl(o, f0 + n, size * 1.4); kscl(o, f0 + n + 8, 0.01)
    kloc(o, f0, loc, 'LINEAR'); kloc(o, f0 + n, (loc[0] + drift[0], loc[1] + drift[1], loc[2] + rise), 'LINEAR'); hide(o, f0 + n + 8)
    return o

def explosion(loc, f0, size=1.6, debris=9):
    for key, sc, d in (('glow_orange', size, 20), ('glow_white', size * 0.55, 11)):
        o = fx("Blast", 'sph', key, loc, 0.01); hidden_at_start(o); show(o, f0)
        kscl(o, f0, 0.01); kscl(o, f0 + 5, sc * 1.1); kscl(o, f0 + d, 0.01); hide(o, f0 + d + 1)
    for i in range(debris):
        a = RNG.random() * 2 * pi; sp = 1.6 + RNG.random() * 2.2; s = 0.12 + RNG.random() * 0.14
        o = fx("Debris", 'box', 'dark', loc, s, ol=True, olt=0.12); hidden_at_start(o); show(o, f0)
        for j in range(0, 31, 5):
            t = j / FPS; kloc(o, f0 + j, (loc[0] + cos(a) * sp * t, loc[1] + sin(a) * sp * 0.3 * t, loc[2] + abs(sin(a)) * sp * t - 3.2 * t * t), 'LINEAR')
            kidx(o, 'rotation_euler', 0, f0 + j, t * 9.0 * (1 if i % 2 else -1), 'LINEAR')
        hide(o, f0 + 31)

def dust(loc, f0, n=7, size=0.7, spread=1.6):
    for i in range(n):
        x = loc[0] + (i - n / 2) * spread / n * 2.0; o = fx("Dust", 'sph', 'dust', (x, loc[1], loc[2]), 0.01)
        hidden_at_start(o); show(o, f0 + i); kscl(o, f0 + i, 0.01); kscl(o, f0 + i + 10, size * (0.7 + 0.6 * RNG.random()))
        kscl(o, f0 + i + 40, 0.01); kloc(o, f0 + i, (x, loc[1], loc[2]), 'LINEAR'); kloc(o, f0 + i + 40, (x + (i - n / 2) * 0.25, loc[1], loc[2] + 1.3), 'LINEAR'); hide(o, f0 + i + 41)

def annulus_mesh(r0, r1, seg=56):
    bm = bmesh.new(); o = [bm.verts.new((r1 * cos(2 * pi * i / seg), 0, r1 * sin(2 * pi * i / seg))) for i in range(seg)]
    n = [bm.verts.new((r0 * cos(2 * pi * i / seg), 0, r0 * sin(2 * pi * i / seg))) for i in range(seg)]
    for i in range(seg): bm.faces.new((o[i], o[(i + 1) % seg], n[(i + 1) % seg], n[i]))
    return bm

def grid_mesh(x0, x1, nx, y0, y1, ny, hfun):
    bm = bmesh.new(); V = [[bm.verts.new((x0 + (x1 - x0) * i / nx, y0 + (y1 - y0) * j / ny, hfun(x0 + (x1 - x0) * i / nx, y0 + (y1 - y0) * j / ny))) for j in range(ny + 1)] for i in range(nx + 1)]
    for i in range(nx):
        for j in range(ny): bm.faces.new((V[i][j], V[i + 1][j], V[i + 1][j + 1], V[i][j + 1]))
    return bm

# =====================================================================================
#  ENVIRONMENT  (aquarium-style ocean cross-section: sky, surface, glass, seabed, blockade, port)
# =====================================================================================
SEABED_Z = -16.5
def smoothstep(a, b, x):
    t = min(1, max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t)
def seabed_h(x, y):
    flat = smoothstep(46, 54, x) * (1 - smoothstep(100, 110, x))
    wob = 0.40 * sin(0.33 * x + 0.7 * y) + 0.28 * sin(0.9 * x - 0.5 * y + 1.3) + 0.2 * sin(0.21 * x + 0.2 * y)
    return SEABED_Z + wob * (1 - flat) + 0.012 * flat * sin(x)

def build_env():
    gradient('sky_water', [(-70, (0.02,0.07,0.15)), (-28, (0.04,0.20,0.32)), (-1.0, (0.10,0.50,0.64)), (-0.02, (0.12,0.55,0.70)),
                           (0.02, (0.86,0.94,0.96)), (14, (0.62,0.82,0.94)), (70, (0.34,0.58,0.86))])
    gradient('water_glass', [(-70, (0.02,0.10,0.20)), (-20, (0.03,0.22,0.34)), (0, (0.10,0.52,0.66))],
             alpha_stops=[(-70, 0.85), (-30, 0.62), (-14, 0.42), (-1, 0.16), (0, 0.10), (60, 0.0)])
    bm = bmesh.new(); v = [bm.verts.new(p) for p in ((-220, 26, -70), (220, 26, -70), (220, 26, 70), (-220, 26, 70))]; bm.faces.new(v)
    mk("Env_BackWall", bm, ['sky_water'], ol=0, smooth=False, coll='Environment', fix=False)
    bm = bmesh.new(); v = [bm.verts.new(p) for p in ((-60, -4, 0), (140, -4, 0), (140, -4, -70), (-60, -4, -70))]; bm.faces.new(v)
    mk("Env_WaterGlass", bm, ['water_glass'], ol=0, smooth=False, coll='Environment', fix=False)
    bm = grid_mesh(-60, 140, 400, -4, 26, 12, lambda x, y: 0.0)
    ws = mk("Env_WaterSurface", bm, ['water_surf'], ol=0, smooth=True, coll='Environment', fix=False)
    w = ws.modifiers.new('Wave', 'WAVE'); w.use_x = True; w.use_y = False; w.height = 0.10; w.width = 3.4; w.narrowness = 1.6; w.speed = 0.10; w.time_offset = 0
    bm = bmesh.new(); box(bm, (40, -4.0, 0.0), (200, 0.05, 0.10)); mk("Env_Waterline", bm, ['foam'], ol=0, smooth=False, coll='Environment')
    bm = grid_mesh(-60, 140, 100, -4, 9, 9, seabed_h); mk("Env_Seabed", bm, ['sand'], ol=0, smooth=False, coll='Environment', fix=False)
    ridge = lambda x, y: seabed_h(x, y) + (y - 9) * 0.35 + 1.6 * (0.5 + 0.5 * sin(0.21 * x + 1.0)) * smoothstep(9, 14, y)
    bm = grid_mesh(-60, 140, 100, 9, 22, 6, ridge); mk("Env_Ridge", bm, ['rock_dk'], ol=0, smooth=False, coll='Environment', fix=False)
    gradient('ground', [(-70, (0.05, 0.07, 0.11)), (-34, (0.20, 0.17, 0.17)), (-21, (0.50, 0.40, 0.30)), (-16.0, (0.74, 0.64, 0.47))])
    bm = bmesh.new(); tops = [bm.verts.new((x, -4.03, seabed_h(x, -4) - 0.02)) for x in range(-60, 141, 2)]; bots = [bm.verts.new((x, -4.03, -70)) for x in range(-60, 141, 2)]
    for i in range(len(tops) - 1): bm.faces.new((tops[i], tops[i + 1], bots[i + 1], bots[i]))
    mk("Env_GroundSection", bm, ['ground'], ol=0, smooth=False, coll='Environment', fix=False)
    # rocks, deterministic
    bm = bmesh.new(); bm2 = bmesh.new()
    for i in range(34):
        x = -30 + i * 4.3 + RNG.random() * 2; y = 0.8 + RNG.random() * 7.0; s = 0.5 + RNG.random() * 1.1
        if 44 < x < 104 and y < 4: continue
        (bm if i % 3 else bm2) and None
        tgt = bm if i % 3 else bm2; ico(tgt, s, (x, y, seabed_h(x, y) + s * 0.3), (1.3, 1.0, 0.8), 1)
    mk("Env_Rocks", bm, ['rock'], ol=0.04, smooth=False, coll='Environment'); mk("Env_RocksDark", bm2, ['rock_dk'], ol=0.04, smooth=False, coll='Environment')
    # blind-bump pillar (beat "mast")
    bm = bmesh.new(); ico(bm, 1.0, (0, 0, 0), (1.7, 1.5, 4.6), 2)
    for vv in bm.verts: vv.co += Vector(((RNG.random() - .5) * .25, (RNG.random() - .5) * .25, (RNG.random() - .5) * .35))
    S['pillar'] = mk("Env_Pillar", bm, ['rock'], loc=(PILLAR_X, 0.2, -10.5), ol=0.05, smooth=False, coll='Environment')
    # clouds
    bm = bmesh.new()
    for cx, cz, cy in ((-12, 11, 22), (14, 15, 22), (46, 10, 22), (78, 14, 22), (108, 11, 22)):
        for k in range(4): sph(bm, 1.6 - 0.2 * k, (cx + k * 1.5, cy, cz + (k % 2) * 0.6), (1.5, 0.8, 0.8), 14)
    mk("Env_Clouds", bm, ['cloud'], ol=0, smooth=True, coll='Environment')
    build_blockade(); build_port()

PILLAR_X = 21.4
def build_blockade():
    bx = NET_X
    bm = bmesh.new()
    for y in [-3 + 1.25 * i for i in range(24)]: box(bm, (bx, y, -5.3), (0.08, 0.08, 10.6))
    for z in [-1.2 - 1.55 * i for i in range(7)]: box(bm, (bx, 11.0, z), (0.08, 28.5, 0.08))
    S['net'] = mk("Blockade_Net", bm, ['net'], ol=0, smooth=False, coll='Environment')
    b1 = bmesh.new(); b2 = bmesh.new()
    for i in range(12): sph(b1 if i % 2 else b2, 0.34, (bx, -2.5 + 2.45 * i, 0.12), (1, 1, 1), 12)
    S['buoys'] = [mk("Blockade_BuoysR", b1, ['buoy_r'], ol=0.035, coll='Environment'), mk("Blockade_BuoysW", b2, ['buoy_w'], ol=0.035, coll='Environment')]
    bm = bmesh.new()
    for y, z in ((1.0, -3.4), (4.5, -6.4), (8.0, -4.6), (12.0, -8.0), (16.0, -5.4)):
        sph(bm, 0.55, (bx - 3.6, y, z), (1, 1, 1), 14)
        for a in range(8):
            ang = a * pi / 4; d = Vector((cos(ang), 0, sin(ang)))
            pipe(bm, Vector((bx - 3.6, y, z)) + d * 0.5, Vector((bx - 3.6, y, z)) + d * 0.85, 0.07, 6)
        pipe(bm, (bx - 3.6, y, z - 0.5), (bx - 3.6, y, SEABED_Z + 0.3), 0.025, 5)
    S['mines'] = mk("Blockade_Mines", bm, ['mine'], ol=0.03, smooth=False, coll='Environment')

def build_port():
    x0 = PORT_X
    bm = bmesh.new(); box(bm, (x0 + 22, 6, 0.5), (46, 20, 1.4)); S['pier'] = mk("Port_Pier", bm, ['pier'], ol=0.04, smooth=False, bevel=0.04, coll='Environment')
    bm = bmesh.new()
    for i in range(6):
        for y in (5.0, 12.0): cyl(bm, 0.28, 17.0, (x0 + 4 + i * 8.0, y, -8.0), seg=10)
    mk("Port_Piles", bm, ['pile'], ol=0.03, smooth=False, coll='Environment')
    bm = bmesh.new(); h = 7.0
    for sx in (-2.4, 2.4):
        for sy in (-0.4, 3.6): box(bm, (x0 + 8 + sx, 2.0 + sy, 1.2 + h / 2), (0.35, 0.35, h))
    box(bm, (x0 + 8, 2.0, 1.2 + h), (7.6, 5.0, 0.5)); box(bm, (x0 + 8, -0.6, 1.2 + h - 0.1), (0.5, 9.0, 0.4)); box(bm, (x0 + 8, -4.2, 1.2 + h - 0.6), (0.14, 0.14, 1.6))
    S['crane'] = mk("Port_Crane", bm, ['crane'], ol=0.035, smooth=False, coll='Environment')
    for k, (ck, xx, yy, zz) in enumerate((('c_red', 14, 1.0, 1.9), ('c_blue', 15.3, 1.0, 1.9), ('c_yel', 14, 1.0, 2.5), ('c_grn', 17.2, 5.0, 1.9), ('c_org', 15.8, 5.0, 2.5), ('c_blue', 18.6, 5.0, 1.9))):
        bm = bmesh.new(); box(bm, (x0 + xx, yy, zz), (1.2, 0.62, 0.5)); S.setdefault('pier_boxes', []).append(mk("Port_Box%d" % k, bm, [ck], ol=0.03, smooth=False, coll='Environment'))
    bm = bmesh.new(); box(bm, (x0 + 30, 6.0, 3.0), (6.0, 6.0, 3.6)); box(bm, (x0 + 30, 6.0, 5.2), (6.4, 6.4, 0.8)); mk("Port_Warehouse", bm, ['warehouse'], ol=0.035, smooth=False, coll='Environment')

NET_X = 46.0; PORT_X = 64.0
def build_dropzone():
    bm = bmesh.new(); prism(bm, [(66.0, -1.7), (71.5, -1.7), (71.5, 1.7), (66.0, 1.7)], SEABED_Z - 0.2, SEABED_Z + 0.03)
    S['dropzone'] = mk("Env_DropZone", bm, ['drop'], ol=0.02, smooth=False, coll='Environment')
    bm = bmesh.new()
    for sx in (66.0, 71.5):
        for sy in (-1.7, 1.7): box(bm, (sx, sy, SEABED_Z + 0.06), (0.55, 0.12, 0.06)); box(bm, (sx, sy, SEABED_Z + 0.06), (0.12, 0.55, 0.06))
    mk("Env_DropZoneMarks", bm, ['amber_e'], ol=0, smooth=False, coll='Environment')

# =====================================================================================
#  ENEMIES
# =====================================================================================
def build_gunboat(tag, loc):
    r = E("Gunboat_" + tag, loc=loc, coll='Enemies', size=0.6); d = {'root': r}
    bm = bmesh.new(); prism(bm, [(2.3, -0.62), (-1.5, -0.62), (-2.4, 0), (-1.5, 0.62), (2.3, 0.62)], -0.42, 0.0)
    mk("GB%s_HullLow" % tag, bm, ['enemy_dark'], parent=r, bevel=0.03, ol=0.03, coll='Enemies', smooth=False)
    bm = bmesh.new(); prism(bm, [(2.3, -0.62), (-1.5, -0.62), (-2.4, 0), (-1.5, 0.62), (2.3, 0.62)], 0.0, 0.42)
    mk("GB%s_HullUp" % tag, bm, ['enemy_hull'], parent=r, bevel=0.03, ol=0.03, coll='Enemies', smooth=False)
    bm = bmesh.new(); box(bm, (0.7, 0, 0.82), (1.1, 0.85, 0.8)); box(bm, (0.7, 0, 1.3), (1.3, 1.0, 0.16))
    mk("GB%s_Bridge" % tag, bm, ['enemy_gray'], parent=r, bevel=0.025, ol=0.03, coll='Enemies', smooth=False)
    bm = bmesh.new(); box(bm, (1.27, 0, 0.92), (0.04, 0.7, 0.22)); mk("GB%s_Win" % tag, bm, ['glass'], parent=r, ol=0, coll='Enemies', smooth=False)
    bm = bmesh.new(); cyl(bm, 0.04, 1.2, (1.7, 0, 1.5), seg=8); box(bm, (1.7, 0.2, 1.95), (0.02, 0.4, 0.26))
    mk("GB%s_Mast" % tag, bm, ['enemy_red'], parent=r, ol=0.02, coll='Enemies', smooth=False)
    bm = bmesh.new(); cyl(bm, 0.28, 0.3, (-1.1, 0, 0.55), seg=16); mk("GB%s_Mount" % tag, bm, ['enemy_gray'], parent=r, ol=0.03, coll='Enemies')
    gun = E("GB%s_Gun" % tag, parent=r, loc=(-1.1, 0, 0.85), coll='Enemies', size=0.2); d['gun'] = gun
    bm = bmesh.new(); sph(bm, 0.25, (0, 0, 0), (1.1, 1.0, 0.8), 14); mk("GB%s_Turret" % tag, bm, ['enemy_gray'], parent=gun, ol=0.03, coll='Enemies')
    bm = bmesh.new(); cyl(bm, 0.065, 1.5, (-0.8, 0, 0), ax='X', seg=12); barrel = mk("GB%s_Barrel" % tag, bm, ['dark'], parent=gun, ol=0.025, coll='Enemies'); d['barrel'] = barrel
    d['muzzle'] = E("GB%s_Muzzle" % tag, parent=gun, loc=(-1.6, 0, 0), coll='Enemies', size=0.1)
    return d

def build_enemy_sub(loc):
    r = E("EnemySub", loc=loc, coll='Enemies', size=0.6); d = {'root': r}
    bm = bmesh.new(); sph(bm, 1.0, (0, 0, 0), (3.6, 0.62, 0.62), 28); mk("ES_Hull", bm, ['enemy_dark'], parent=r, ol=0.035, coll='Enemies')
    bm = bmesh.new(); box(bm, (0.4, 0, 0.78), (1.1, 0.32, 0.7)); mk("ES_Sail", bm, ['enemy_dark'], parent=r, bevel=0.06, ol=0.03, coll='Enemies', smooth=False)
    bm = bmesh.new(); cyl(bm, 0.045, 0.9, (0.6, 0, 1.45), seg=8); box(bm, (0.5, 0, 1.9), (0.3, 0.1, 0.1)); mk("ES_Peri", bm, ['dark'], parent=r, ol=0.02, coll='Enemies')
    bm = bmesh.new(); cyl(bm, 0.64, 0.22, (-2.2, 0, 0), ax='X', seg=24); mk("ES_Band", bm, ['enemy_red'], parent=r, ol=0.02, coll='Enemies')
    bm = bmesh.new(); box(bm, (3.0, 0, 0), (0.5, 1.7, 0.06)); box(bm, (3.0, 0, 0), (0.5, 0.06, 1.7)); mk("ES_Fins", bm, ['enemy_dark'], parent=r, ol=0.02, coll='Enemies', smooth=False)
    d['muzzle'] = E("ES_Muzzle", parent=r, loc=(-3.7, 0, 0), coll='Enemies', size=0.1); return d

def build_torpedo():
    r = E("Torpedo", coll='Enemies', size=0.3)
    bm = bmesh.new(); cyl(bm, 0.15, 1.2, (0, 0, 0), ax='X', seg=16); cyl(bm, 0.001, 0.5, (-0.85, 0, 0), ax='X', seg=16, r2=0.15); mk("Torp_Body", bm, ['torp'], parent=r, ol=0.025, coll='Enemies')
    bm = bmesh.new(); cyl(bm, 0.158, 0.16, (-0.1, 0, 0), ax='X', seg=16); mk("Torp_Band", bm, ['torp_band'], parent=r, ol=0.015, coll='Enemies')
    bm = bmesh.new()
    for a in (0, 120, 240): pipe(bm, (0.5, 0, 0), (0.78, sin(radians(a)) * 0.3, cos(radians(a)) * 0.3), 0.02, 6)
    mk("Torp_Fins", bm, ['dark'], parent=r, ol=0.015, coll='Enemies'); return r

# =====================================================================================
#  ORDINARY CARGO SHIP  (the thing that is about to have a bad day)
# =====================================================================================
HULL_PTS = [(-4.2, -0.9), (2.4, -0.9), (3.6, -0.5), (4.4, 0), (3.6, 0.5), (2.4, 0.9), (-4.2, 0.9)]
def container(parent, name, loc, key, coll='Vessel'):
    bm = bmesh.new(); box(bm, (0, 0, 0), (1.15, 0.62, 0.48))
    for i in range(7):
        for s in (-1, 1): box(bm, (-0.48 + i * 0.16, s * 0.315, 0), (0.05, 0.04, 0.42))
    return mk(name, bm, [key], parent=parent, loc=loc, ol=0.022, smooth=False, coll=coll)

def build_cargo_ship(root):
    d = {}
    bm = bmesh.new(); prism(bm, HULL_PTS, -0.62, 0.0); d['hull_low'] = mk("Ship_HullLow", bm, ['hull_low'], parent=root, bevel=0.04, ol=0.03, smooth=False)
    bm = bmesh.new(); prism(bm, HULL_PTS, 0.0, 0.58); d['hull_up'] = mk("Ship_HullUp", bm, ['hull_up'], parent=root, bevel=0.04, ol=0.03, smooth=False)
    bm = bmesh.new(); prism(bm, [(-4.0, -0.8), (2.3, -0.8), (3.3, -0.45), (4.0, 0), (3.3, 0.45), (2.3, 0.8), (-4.0, 0.8)], 0.58, 0.64); d['deck'] = mk("Ship_Deck", bm, ['deck'], parent=root, ol=0.02, smooth=False)
    bm = bmesh.new(); box(bm, (-3.2, 0, 1.25), (1.5, 1.4, 1.2)); box(bm, (-3.2, 0, 1.95), (1.8, 1.6, 0.18))
    d['bridge'] = mk("Ship_Bridge", bm, ['bridge'], parent=root, bevel=0.04, ol=0.03, smooth=False)
    bm = bmesh.new(); box(bm, (-2.43, 0, 1.45), (0.04, 1.2, 0.28)); box(bm, (-3.2, -0.72, 1.45), (1.2, 0.04, 0.28)); d['glass'] = mk("Ship_Windows", bm, ['glass'], parent=root, ol=0, smooth=False)
    bm = bmesh.new(); cyl(bm, 0.32, 0.9, (-3.45, 0, 2.5), seg=20); d['funnel'] = mk("Ship_Funnel", bm, ['funnel'], parent=root, ol=0.03)
    bm = bmesh.new(); cyl(bm, 0.335, 0.22, (-3.45, 0, 3.0), seg=20); d['funnel_top'] = mk("Ship_FunnelTop", bm, ['funnel_top'], parent=root, ol=0.025)
    bm = bmesh.new(); cyl(bm, 0.04, 1.8, (2.9, 0, 1.55), seg=8); box(bm, (2.9, 0, 2.2), (0.08, 0.9, 0.05)); d['mast'] = mk("Ship_Mast", bm, ['mast'], parent=root, ol=0.02)
    d['boxes'] = []; keys = ['c_red', 'c_blue', 'c_yel', 'c_grn', 'c_org', 'c_blue', 'c_yel', 'c_red', 'c_grn', 'c_org', 'c_red', 'c_blue']; n = 0
    for layer, z in enumerate((0.89, 1.39)):
        for xi, x in enumerate((-1.45, -0.2, 1.05)):
            for y in (-0.37, 0.37):
                d['boxes'].append(container(root, "Ship_Box%d" % n, (x, y, z), keys[n])); n += 1
    d['damage'] = []
    return d

def star(parent, name, loc, r, y_thick=0.03, key='dark'):
    pts = [((r if i % 2 == 0 else r * 0.5) * cos(pi * i / 6 + 0.3), (r if i % 2 == 0 else r * 0.5) * sin(pi * i / 6 + 0.3) * (0.9 if i % 3 else 1.1)) for i in range(12)]
    bm = bmesh.new(); prism(bm, pts, 0, y_thick); xf(bm, Matrix.Rotation(radians(90), 4, 'X'))
    return mk(name, bm, [key], parent=parent, loc=loc, ol=0.02, smooth=False)

# =====================================================================================
#  SUBMARINE  (modular: pressure hull -> ballast -> masts -> drive -> stretch/hatch -> cradle)
#  Coordinates: +X forward, Z up, camera looks along +Y (so the cut half-shell is the y>0 side).
# =====================================================================================
R_, T_ = 1.0, 0.14                  # hull radius / wall thickness
MID0, MID1 = 2.4, 7.0               # parallel mid-body length before / after the stretch
BOWL, STERNL = 2.8, 3.4
STRETCH = (MID1 - MID0) / 2         # each end moves this far
HINGE_Z = 0.95
CZ = -2.4                           # machine centre height under the keel (vessel coords)
RAIL_Z = -0.66

def cap_profile(L, dirn, e1, e2, n=10, m=8, ui=0.9):
    outer = [(dirn * L * k / n, R_ * (1 - (k / n) ** e1) ** e2) for k in range(n + 1)]
    inner = [(dirn * L * ui * k / m, max((R_ - T_) * (1 - (k / m) ** e1) ** e2, 0.0)) for k in range(m + 1)]
    return outer + inner[::-1], [0] * (n + 1) + [1] * m + [0]

def shell_pair(name, pts, tags, parent, offset=(0, 0, 0), steps=22, outer='phull_out'):
    """Only the back (y>0) half is built: the camera sees the open cut-away; after the U-turn in the payoff it sees the sleek outside."""
    bm = bmesh.new(); revolve(bm, pts, 0, pi, steps, tags, 2, offset)
    return mk("%s_B" % name, bm, [outer, 'phull_in', 'cut'], parent=parent, ol=0.035, fix=False), None

def hull_cylinder_xy(xs, radius):
    return radius

def gear_ring(bm, r0, r1, x, w=0.06, a0=0, a1=pi, steps=16):
    revolve(bm, [(x - w, r0), (x + w, r0), (x + w, r1), (x - w, r1)], a0, a1, steps, [1, 1, 1, 1], 2)

def build_sub():
    ves = S['ves'] = E("Vessel", coll='Vessel', size=0.8)
    base = S['base'] = E("Assembly_Base", parent=ves)                   # the ordinary ship
    S['ship'] = build_cargo_ship(base)
    S['loco'] = E("Assembly_Locomotion", parent=ves); S['add'] = E("Assembly_Addons", parent=ves); S['cargo'] = E("Assembly_Cargo", parent=ves)

    # ---------------- pressure hull (three sections so the middle can be stretched) ----------------
    hg = S['hullgrp'] = E("PressureHull", parent=ves)
    S['midAsm'] = E("Hull_Mid", parent=hg)
    pts = [(-0.5, R_), (0.5, R_), (0.5, R_ - T_), (-0.5, R_ - T_)]
    S['midB'], S['midF'] = shell_pair("HullMid", pts, [0, 0, 1, 0], S['midAsm']); S['midAsm'].scale = (MID0, 1, 1)
    S['bowAsm'] = E("Hull_Bow", parent=hg, loc=(MID0 / 2, 0, 0))
    S['bowHinge'] = E("Hull_BowHinge", parent=S['bowAsm'], loc=(0, 0, HINGE_Z))
    p, t = cap_profile(BOWL, 1, 2.3, 0.5); S['bowB'], S['bowF'] = shell_pair("HullBow", p, t, S['bowHinge'], offset=(0, 0, -HINGE_Z), outer='hatch')
    S['sternAsm'] = E("Hull_Stern", parent=hg, loc=(-MID0 / 2, 0, 0))
    p, t = cap_profile(STERNL, -1, 1.8, 0.62); S['sternB'], S['sternF'] = shell_pair("HullStern", p, t, S['sternAsm'])
    S['ribs'] = []
    for i, x in enumerate((-0.6, 0.6, -3.0, -1.8, 1.8, 3.0)):
        bm = bmesh.new(); gear_ring(bm, R_ - T_ - 0.15, R_ - T_, 0, 0.07, 0, pi, 14)
        S['ribs'].append(mk("Rib%d" % i, bm, ['rib', 'rib', 'rib'], parent=S['add'], loc=(x, 0, 0), ol=0.015, fix=False))

    # ---------------- sail, periscope, snorkel ----------------
    bm = bmesh.new(); prism(bm, [(-0.9, -0.28), (0.4, -0.28), (0.9, -0.12), (1.0, 0), (0.9, 0.12), (0.4, 0.28), (-0.9, 0.28), (-1.1, 0)], R_ - 0.12, R_ + 1.25)
    S['sail'] = mk("Sail", bm, ['sail'], parent=S['add'], loc=(0.15, 0, 0), bevel=0.07, ol=0.035, smooth=True)
    bm = bmesh.new(); box(bm, (0.95, 0, R_ + 0.9), (0.04, 0.22, 0.26)); S['sailwin'] = mk("SailWindow", bm, ['lens'], parent=S['add'], loc=(0.15, 0, 0), ol=0.01, smooth=False)
    top = R_ + 1.2
    for nm, x, r, key in (('peri', 0.55, 0.055, 'peri'), ('snk', -0.30, 0.085, 'pipe')):
        piv = S[nm + 'Piv'] = E("%sPivot" % nm, parent=S['add'], loc=(x, 0, top))
        bm = bmesh.new(); cyl(bm, r, 1.0, (0, 0, 0.5), seg=12); S[nm + 'Tube'] = mk("%sTube" % nm, bm, [key], parent=piv, ol=0.018)
        head = S[nm + 'Head'] = E("%sHead" % nm, parent=piv)
        if nm == 'peri':
            bm = bmesh.new(); box(bm, (0.13, 0, 0.0), (0.4, 0.15, 0.15)); mk("PeriHeadBody", bm, ['peri'], parent=head, ol=0.015, bevel=0.02, smooth=False)
            bm = bmesh.new(); cyl(bm, 0.055, 0.04, (0.33, 0, 0.0), ax='X', seg=12); mk("PeriLens", bm, ['lens'], parent=head, ol=0.01)
        else:
            bm = bmesh.new(); cyl(bm, 0.12, 0.3, (0, 0, 0.0), seg=14); cyl(bm, 0.07, 0.3, (0.18, 0, 0.12), ax='X', seg=10); sph(bm, 0.1, (0, 0, 0.2), (1, 1, 1), 10)
            mk("SnkHeadBody", bm, ['valve'], parent=head, ol=0.015)
    for k in ('periTube', 'snkTube'): S[k].scale = (1, 1, 0.05)

    # ---------------- ballast tanks (saddle tanks on the shoulders), translucent so the water level reads ----------------
    S['tanks'] = []
    for nm, par, lx in (('Bow', None, 1.0), ('Stern', None, -1.0)):
        holder = E("Tank%sAsm" % nm, parent=S['add'], loc=((MID0 / 2 + lx) if nm == 'Bow' else (-MID0 / 2 + lx), 0, 0)); S['tank' + nm + 'Asm'] = holder
        bm = bmesh.new(); box(bm, (0, 0, 1.22), (1.5, 0.95, 0.52)); glass = mk("Tank%sGlass" % nm, bm, ['tank_glass'], parent=holder, ol=0.022, bevel=0.05, smooth=False)
        bm = bmesh.new(); box(bm, (0, 0, 0.25), (1.38, 0.83, 0.46)); water = mk("Tank%sWater" % nm, bm, ['tank_water'], parent=holder, loc=(0, 0, 0.98), ol=0, smooth=False)
        water.scale = (1, 1, 0.02)
        bm = bmesh.new(); cyl(bm, 0.05, 0.5, (0.45, 0.25, 1.6), seg=10); cyl(bm, 0.13, 0.06, (0.45, 0.25, 1.88), seg=12); vent = mk("Tank%sVent" % nm, bm, ['valve'], parent=holder, ol=0.015)
        S['tanks'].append(dict(asm=holder, glass=glass, water=water, vent=vent, name=nm))

    # ---------------- drive train (all parented to a stern follower so it rides the stretch) ----------------
    sa = S['sternAdd'] = E("Stern_Followers", parent=S['loco'], loc=(-MID0 / 2, 0, 0))
    d = S['diesel'] = E("Diesel", parent=sa, loc=(-1.1, 0, -0.12))
    bm = bmesh.new(); box(bm, (0, 0, 0), (1.5, 0.72, 0.62)); mk("DieselBlock", bm, ['diesel'], parent=d, ol=0.025, bevel=0.03, smooth=False)
    bm = bmesh.new()
    for x in (-0.55, -0.18, 0.18, 0.55): cyl(bm, 0.13, 0.2, (x, 0, 0.4), seg=12)
    cyl(bm, 0.06, 0.45, (0.62, 0, 0.55), seg=10); cyl(bm, 0.3, 0.12, (0.86, 0, 0), ax='X', seg=20)
    mk("DieselHeads", bm, ['diesel_b'], parent=d, ol=0.02)
    m_ = S['motor'] = E("ElectricMotor", parent=sa, loc=(-1.15, 0, -0.1))
    bm = bmesh.new(); cyl(bm, 0.3, 1.1, (0, 0, 0), ax='X', seg=22); mk("MotorBody", bm, ['motor'], parent=m_, ol=0.025)
    bm = bmesh.new()
    for x in (-0.4, -0.15, 0.1, 0.35): cyl(bm, 0.335, 0.06, (x, 0, 0), ax='X', seg=22)
    box(bm, (0, 0, 0.36), (0.4, 0.3, 0.14)); mk("MotorFins", bm, ['dark'], parent=m_, ol=0.02, smooth=False)
    b_ = S['batt'] = E("BatteryBank", parent=sa, loc=(0.75, 0, -0.5))
    bm = bmesh.new()
    for i in range(3): box(bm, (-0.7 + i * 0.7, 0, 0), (0.62, 0.72, 0.42))
    mk("BatteryCells", bm, ['batt'], parent=b_, ol=0.025, bevel=0.03, smooth=False)
    bm = bmesh.new()
    for i in range(3): cyl(bm, 0.05, 0.06, (-0.7 + i * 0.7, -0.2, 0.24), seg=8); cyl(bm, 0.05, 0.06, (-0.7 + i * 0.7, 0.2, 0.24), seg=8)
    mk("BatteryTerm", bm, ['hazard'], parent=b_, ol=0, smooth=False)
    rx = S['reactor'] = E("Reactor", parent=sa, loc=(1.85, 0, 0.0))
    bm = bmesh.new(); cyl(bm, 0.5, 1.0, (0, 0, 0), ax='X', seg=24); mk("ReactorShield", bm, ['shield'], parent=rx, ol=0.028)
    bm = bmesh.new(); cyl(bm, 0.52, 0.12, (-0.42, 0, 0), ax='X', seg=24); cyl(bm, 0.52, 0.12, (0.42, 0, 0), ax='X', seg=24); mk("ReactorBands", bm, ['hazard'], parent=rx, ol=0.02)
    bm = bmesh.new(); cyl(bm, 0.22, 0.05, (0, -0.5, 0), ax='Y', seg=16); mk("ReactorWindow", bm, ['glow_green'], parent=rx, ol=0.015)
    bm = bmesh.new(); pipe(bm, (-0.5, 0, 0.3), (-1.3, 0, 0.3), 0.06); mk("ReactorPipe", bm, ['pipe'], parent=rx, ol=0.015)
    prop = S['prop'] = E("Propeller", parent=sa, loc=(-STERNL - 0.55, 0, 0))
    bm = bmesh.new(); cyl(bm, 0.085, 0.8, (0.35, 0, 0), ax='X', seg=12); mk("PropShaft", bm, ['shaft'], parent=sa, loc=(-STERNL - 0.2, 0, 0), ol=0.015)
    bm = bmesh.new(); sph(bm, 0.14, (0, 0, 0), (1.5, 1, 1), 12)
    for a in range(4):
        Mx = Matrix.Rotation(radians(a * 90), 4, 'X') @ Matrix.Translation((0, 0, 0.36)) @ Matrix.Rotation(radians(28), 4, 'Z') @ Matrix.Diagonal((0.05, 0.17, 0.5, 1))
        bmesh.ops.create_cube(bm, size=1.0, matrix=Mx)
    mk("PropBlades", bm, ['prop'], parent=prop, ol=0.02, smooth=False)
    bm = bmesh.new(); box(bm, (0, 0, 0), (0.9, 0.07, 1.1)); box(bm, (0, 0, 0), (0.9, 1.1, 0.07)); S['tail'] = mk("TailFins", bm, ['sail'], parent=sa, loc=(-2.85, 0, 0), ol=0.02, smooth=False)

    # ---------------- cargo bay: rails, rollers, bow-door ramp, containers ----------------
    cg = S['cargo']; S['rails'] = E("BayRails", parent=cg)
    bm = bmesh.new(); box(bm, (1.2, 0.5, RAIL_Z - 0.06), (4.6, 0.1, 0.12)); box(bm, (1.2, -0.5, RAIL_Z - 0.06), (4.6, 0.1, 0.12))
    mk("BayRailBeams", bm, ['rail'], parent=S['rails'], ol=0.02, smooth=False)
    S['rollers'] = []
    for i in range(14):
        bm = bmesh.new(); cyl(bm, 0.07, 0.95, (0, 0, 0), ax='Y', seg=12)
        S['rollers'].append(mk("Roller%02d" % i, bm, ['roller'], parent=S['rails'], loc=(-0.95 + i * 0.33, 0, RAIL_Z), ol=0.012))
    ramp = S['ramp'] = E("RampPivot", parent=cg, loc=(MID1 / 2, 0, RAIL_Z - 0.06), rot=(0, radians(8), 0))
    bm = bmesh.new(); box(bm, (1.3, 0.5, 0), (2.6, 0.1, 0.12)); box(bm, (1.3, -0.5, 0), (2.6, 0.1, 0.12)); mk("RampBeams", bm, ['rail'], parent=ramp, ol=0.02, smooth=False)
    S['ramp_rollers'] = []
    for i in range(8):
        bm = bmesh.new(); cyl(bm, 0.07, 0.95, (0, 0, 0), ax='Y', seg=12)
        S['ramp_rollers'].append(mk("RampRoller%02d" % i, bm, ['roller'], parent=ramp, loc=(0.15 + i * 0.33, 0, 0.06), ol=0.012))
    S['bay'] = []
    for i, key in enumerate(('c_red', 'c_blue', 'c_yel')):
        bm = bmesh.new(); box(bm, (0, 0, 0), (1.15, 0.82, 0.62))
        for k in range(7):
            for s_ in (-1, 1): box(bm, (-0.48 + k * 0.16, s_ * 0.415, 0), (0.05, 0.04, 0.55))
        S['bay'].append(mk("BayBox%d" % i, bm, [key], parent=cg, loc=(BAY_X[i], 0, BAY_Z), ol=0.025, smooth=False))

    # ---------------- cradle (yokes + fairings) ----------------
    cr = S['cradle'] = E("Assembly_Cradle", parent=ves)
    bm = bmesh.new(); box(bm, (0, 0, -1.08), (4.4, 0.55, 0.16)); S['cradleBeam'] = mk("CradleBeam", bm, ['cradle'], parent=cr, ol=0.025, bevel=0.03, smooth=False)
    S['yokes'] = []
    for xx in (-1.2, 1.2):
        hp = E("YokeHinge", parent=cr, loc=(xx, 0, CZ + 1.24)); halves = []
        for side, (a0, a1) in (('N', (-pi, 0)), ('F', (0, pi))):
            bm = bmesh.new(); revolve(bm, [(-0.17, 1.16), (0.17, 1.16), (0.17, 1.32), (-0.17, 1.32)], a0, a1, 18, [0, 0, 0, 0], 0, offset=(0, 0, -1.24))
            halves.append(mk("Yoke%s" % side, bm, ['cradle'], parent=hp, ol=0.025, fix=False))
        bm = bmesh.new(); box(bm, (0, 0, 0.06), (0.4, 0.3, 0.2)); mk("YokeHanger", bm, ['cradle'], parent=hp, ol=0.02, smooth=False)
        S['yokes'].append(dict(hinge=hp, near=halves[0], far=halves[1], x=xx))
    S['fairs'] = []
    for nm, sx in (('Nose', 1), ('Tail', -1)):
        bm = bmesh.new(); cyl(bm, 1.27, 1.7, (0, 0, 0), ax='X', seg=28, r2=0.14)
        if sx < 0: xf(bm, Matrix.Rotation(pi, 4, 'Z'))
        S['fairs'].append(mk("Fair%s" % nm, bm, ['fairing'], parent=cr, loc=(sx * 3.0, 0, CZ), ol=0.03))

BAY_X = (-0.3, 0.95, 2.2); BAY_Z = RAIL_Z + 0.07 + 0.31

def build_machine(name, parent=None, loc=(0, 0, 0)):
    r = E(name, parent=parent, loc=loc, coll='Vessel', size=0.8)
    bm = bmesh.new(); cyl(bm, 1.1, 3.2, (0, 0, 0), ax='X', seg=36); mk(name + "_Body", bm, ['machine'], parent=r, ol=0.04)
    bm = bmesh.new(); cyl(bm, 1.15, 0.32, (-1.65, 0, 0), ax='X', seg=36); cyl(bm, 1.15, 0.32, (1.65, 0, 0), ax='X', seg=36)
    for x in (-0.9, -0.3, 0.3, 0.9): cyl(bm, 1.16, 0.09, (x, 0, 0), ax='X', seg=36)
    mk(name + "_Bells", bm, ['machine_dk'], parent=r, ol=0.035)
    bm = bmesh.new(); box(bm, (0, 0, 1.2), (0.9, 0.6, 0.4)); cyl(bm, 0.13, 0.12, (-1.0, 0, 1.12), ax='Y', seg=12); cyl(bm, 0.13, 0.12, (1.0, 0, 1.12), ax='Y', seg=12)
    mk(name + "_Box", bm, ['machine_dk'], parent=r, ol=0.03, smooth=False, bevel=0.03)
    bm = bmesh.new(); box(bm, (0, 0, -1.15), (3.2, 1.7, 0.1)); box(bm, (-1.2, 0, -1.0), (0.2, 1.6, 0.35)); box(bm, (1.2, 0, -1.0), (0.2, 1.6, 0.35))
    mk(name + "_Skid", bm, ['dark'], parent=r, ol=0.03, smooth=False)
    bm = bmesh.new(); cyl(bm, 1.115, 0.22, (0, 0, 0), ax='X', seg=36); mk(name + "_Stripe", bm, ['hazard'], parent=r, ol=0.015)
    return r

# =====================================================================================
#  STAGE: camera, lights, HUD, wipe, captions
# =====================================================================================
CAM = TGT = RIG = None
def build_stage():
    global CAM, TGT, RIG
    w = bpy.data.worlds.new("World"); scene.world = w; w.use_nodes = True
    bg = w.node_tree.nodes['Background']; bg.inputs[0].default_value = (0.75, 0.88, 1.0, 1); bg.inputs[1].default_value = 0.30
    RIG = E("CamRig", coll='Camera_HUD'); TGT = E("CamTarget", coll='Camera_HUD')
    cd = bpy.data.cameras.new("Camera"); cd.lens = 35; cd.clip_start = 0.1; cd.clip_end = 600
    CAM = bpy.data.objects.new("Camera", cd); COLL['Camera_HUD'].objects.link(CAM); CAM.parent = RIG
    c = CAM.constraints.new('TRACK_TO'); c.target = TGT; c.track_axis = 'TRACK_NEGATIVE_Z'; c.up_axis = 'UP_Y'
    scene.camera = CAM
    def sun(name, loc, energy, col, shadow):
        ld = bpy.data.lights.new(name, 'SUN'); ld.energy = energy; ld.color = col; ld.angle = 0.05; ld.use_shadow = shadow
        try: ld.shadow_cascade_max_distance = 120.0
        except Exception: pass
        o = bpy.data.objects.new(name, ld); COLL['Camera_HUD'].objects.link(o); o.location = loc; o.parent = TGT
        t = o.constraints.new('TRACK_TO'); t.target = TGT; t.track_axis = 'TRACK_NEGATIVE_Z'; t.up_axis = 'UP_Y'
    sun("Key", (-5, -6, 9), 3.2, (1.0, 0.96, 0.9), True); sun("Rim", (6, 7, 6), 1.2, (0.7, 0.9, 1.0), False); sun("Fill", (7, -5, 3), 0.7, (0.85, 0.9, 1.0), False)

CAM_DIST, CAM_YAW, CAM_PITCH = 0.86, 0.6, 0.7            # global framing trims: closer, flatter, less skewed
def cam(f, tgt, dist, yaw=18, pitch=10, i='BEZIER'):
    dist *= CAM_DIST; tgt = Vector(tgt); yw, pt = radians(yaw * CAM_YAW), radians(pitch * CAM_PITCH)
    loc = tgt + dist * Vector((-sin(yw) * cos(pt), -cos(yw) * cos(pt), sin(pt)))
    kloc(CAM, f, loc, i); kloc(TGT, f, tgt, i)
def shake(f0, n=14, amp=0.35):
    for k in range(n + 1):
        a = amp * (1 - k / n); kloc(RIG, f0 + k, ((-1) ** k * a * (0.6 + 0.4 * sin(k * 2.1)), 0, (-1) ** (k + 1) * a * 0.8), 'LINEAR')

# ---- vessel waypoints (world x, z; angles in degrees: pitch>0 = nose down) ----
VW = []
def way(f, x, z, pitch=0.0, yaw=0.0, roll=0.0, i='BEZIER'): VW.append((f, x, z, pitch, yaw, roll, i))
def vpos(f):
    p = sorted(VW, key=lambda w: w[0])
    if f <= p[0][0]: return Vector((p[0][1], 0, p[0][2]))
    for a, b in zip(p, p[1:]):
        if a[0] <= f <= b[0]:
            t = (f - a[0]) / max(1, b[0] - a[0]); return Vector((a[1] + (b[1] - a[1]) * t, 0, a[2] + (b[2] - a[2]) * t))
    return Vector((p[-1][1], 0, p[-1][2]))
def apply_vessel():
    for f, x, z, pi_, yw, rl, i in sorted(VW, key=lambda w: w[0]):
        kloc(S['ves'], f, (x, 0, z), i); krot(S['ves'], f, (radians(rl), radians(pi_), radians(yw)), i)

CUES = []
def cue(f, text): CUES.append((f, text))

def build_hud():
    H = COLL['Camera_HUD']; x0, y0, dz = -1.04, 1.38, -4.0
    bm = bmesh.new(); box(bm, (0.5, 0, 0), (1.0, 0.1, 0.02)); fill = mk("HUD_AirFill", bm, ['hud_fill'], parent=CAM, loc=(x0, y0, dz), ol=0, smooth=False, coll='Camera_HUD', fix=False)
    bm = bmesh.new(); box(bm, (0.5, 0, -0.01), (1.12, 0.2, 0.01)); bg = mk("HUD_AirBack", bm, ['hud_bg'], parent=CAM, loc=(x0, y0, dz), ol=0, smooth=False, coll='Camera_HUD', fix=False)
    cu = bpy.data.curves.new("HUD_AirText", 'FONT'); cu.body = "AIR"; cu.size = 0.11; cu.align_x = 'LEFT'; cu.extrude = 0.004; cu.materials.append(M('white_e'))
    tx = bpy.data.objects.new("HUD_AirLabel", cu); COLL['Camera_HUD'].objects.link(tx); tx.parent = CAM; tx.location = (x0, y0 + 0.16, dz)
    S['hud'] = [fill, bg, tx]; S['hudfill'] = fill
    bm = bmesh.new(); box(bm, (0, 0, 0), (12, 18, 0.01)); w = mk("Wipe", bm, ['wipe'], parent=CAM, loc=(0, 0, -3.0), ol=0, smooth=False, coll='Camera_HUD', fix=False); S['wipe'] = w
    return fill

def wipe_to(f_in, f_full, f_out0, f_out1, a0=0.0):
    s = REG['wipe']['alpha']; kval(s, max(1, f_in), a0); kval(s, f_full, 1.0); kval(s, f_out0, 1.0); kval(s, f_out1, 0.0)

CAPTIONS = []
def build_captions():
    Y, DZ = -0.98, -4.0
    for bi, b in enumerate(BEATS):
        raw = b['text'].split(); wt = WORDT[bi]; chunks = []; cur = []
        for k, w in enumerate(raw):
            cur.append(k); txt = " ".join(raw[j].rstrip(",.:;") for j in cur)
            if w.endswith((",", ":", ".", ";")) or (len(cur) >= 3 and len(txt) >= 14) or len(cur) >= 5 or len(txt) >= 22: chunks.append(cur); cur = []
        if cur: chunks.append(cur)
        for ci, ch in enumerate(chunks):
            t0 = wt[ch[0]][1]; t1 = wt[chunks[ci + 1][0]][1] if ci + 1 < len(chunks) else wt[ch[-1]][2] + 0.45
            words = [raw[j].rstrip(",.:;") for j in ch]; txt = " ".join(words)
            if len(txt) > CAPTION_MAX_CHARS:                              # wrap near the middle
                best = min(range(1, len(words)), key=lambda q: abs(len(" ".join(words[:q])) - len(" ".join(words[q:])))); lines = [" ".join(words[:best]), " ".join(words[best:])]
            else: lines = [txt]
            body = "\n".join(lines); CAPTIONS.append((t0, t1, body.replace("\n", " ")))
            hi = [False] * len(body); pos = 0
            for line in lines:
                for wd in line.split(" "):
                    if wd.lower().strip(",.:;'") in HIGHLIGHT_WORDS:
                        for q in range(pos, pos + len(wd)): hi[q] = True
                    pos += len(wd) + 1
                # (newline consumed by the +1 above)
            for tag, mat, dz, off in (('B', 'black_e', DZ - 0.02, 0.012), ('W', 'white_e', DZ, 0.0)):
                cu = bpy.data.curves.new("Cap%02d_%02d%s" % (bi, ci, tag), 'FONT'); cu.body = body; cu.size = 0.17; cu.align_x = 'CENTER'; cu.align_y = 'CENTER'
                cu.space_line = 0.95; cu.extrude = 0.004 if tag == 'W' else 0.0; cu.offset = off
                cu.materials.append(M(mat))
                if tag == 'W':
                    cu.materials.append(M('amber_e'))
                    for q, h in enumerate(hi):
                        if h and q < len(cu.body_format): cu.body_format[q].material_index = 1
                o = bpy.data.objects.new(cu.name, cu); COLL['Camera_HUD'].objects.link(o); o.parent = CAM; o.location = (0, Y, dz)
                show(o, FR(t0)); hide(o, FR(t1))

# =====================================================================================
#  CHOREOGRAPHY
# =====================================================================================
def kinematic_arc(name, p0, p1, f0, f1, arc=1.6, size=0.16, matkey='dark'):
    o = fx(name, 'sph', matkey, p0, size, ol=True, olt=0.1); show(o, f0); n = max(2, (f1 - f0) // 3)
    for k in range(n + 1):
        s = k / n; f = f0 + int(round((f1 - f0) * s))
        kloc(o, f, (p0[0] + (p1[0] - p0[0]) * s, p0[1] + (p1[1] - p0[1]) * s, p0[2] + (p1[2] - p0[2]) * s + arc * 4 * s * (1 - s)), 'LINEAR')
    hide(o, f1 + 1); return o

def flash(loc, f, size=0.5):
    o = fx("Flash", 'sph', 'glow_orange', loc, 0.01); show(o, f); kscl(o, f, 0.01); kscl(o, f + 2, size); kscl(o, f + 6, 0.01); hide(o, f + 7)

def recoil(gb, f):
    b = gb['barrel']; kloc(b, f - 1, (0, 0, 0), 'LINEAR'); kloc(b, f + 2, (0.28, 0, 0), 'LINEAR'); kloc(b, f + 14, (0, 0, 0))

def build_arrows():
    A = []
    tips = [((x, 0, 1.25), (0, 0, -1)) for x in (-2.0, 0.2, 2.2)] + [((x, 0, -1.25), (0, 0, 1)) for x in (-2.0, 0.2, 2.2)] + [((4.15, 0, 0), (-1, 0, 0)), ((-4.75, 0, 0), (1, 0, 0))]
    for k, (tip, d) in enumerate(tips):
        bm = bmesh.new(); cyl(bm, 0.001, 0.4, (0, 0, 0.2), seg=10, r2=0.2); cyl(bm, 0.07, 0.8, (0, 0, 0.8), seg=10)
        o = mk("Arrow%d" % k, bm, ['arrow'], parent=S['ves'], ol=0.02, coll='FX')
        q = Vector((0, 0, -1)).rotation_difference(Vector(d)); o.rotation_euler = q.to_euler()
        A.append((o, Vector(tip), Vector(d)))
    return A

def beat_hook():
    ves = S['ves']; ship = S['ship']; gb = S['gbA']; es = S['es']; tp = S['torp']
    hit = wf(0, 'tear', 0.15); fE = tb(1, 0) - 1; v = 1.0
    xs = lambda f: -7.5 + (f - 1) / FPS * v
    xh = xs(hit)
    way(1, -7.5, 0.12); way(hit, xh, 0.12); way(hit + 22, xh + 0.7, -0.02, pitch=3, roll=-6); way(fE, xh + 1.5, -0.25, pitch=4, roll=-9, i='CONSTANT')
    gx = 7.2; muz = (gx - 2.7, 0.0, 1.0)
    # --- gunboat volleys: miss, container, bridge ---
    for k, (imp, tgt_local, kind) in enumerate(((hit - 52, None, 'miss'), (hit - 26, (-0.2, -0.69, 1.02), 'box'), (hit - 9, (-3.2, -0.71, 1.42), 'bridge'))):
        fire = imp - 28; xt = xs(imp)
        p1 = (xt + 1.6, -0.5, 0.05) if tgt_local is None else (xt + tgt_local[0], tgt_local[1], tgt_local[2])
        kinematic_arc("Shell%d" % k, muz, p1, fire, imp, arc=1.8); flash(muz, fire, 0.7); recoil(gb, fire); cue(fire, "deck gun boom")
        if tgt_local is None: splash(p1[0], -0.3, imp, 1.1); cue(imp, "shell splash")
        else:
            explosion(p1, imp, 0.55, debris=5); cue(imp, "shell impact / metal crunch")
            loc = (tgt_local[0], tgt_local[1] - 0.0, tgt_local[2] - 0.12 + 0.0)
            st = star(S['base'], "Hole%d" % k, loc, 0.32 if kind == 'box' else 0.36); show(st, imp); S['ship']['damage'].append(st)
            for q in range(6): puff((xt + tgt_local[0] + 0.1 * q, -0.6, tgt_local[2] + 0.2), imp + 4 + q * 9, 1.8, 0.38, 0.9, (0.7, 0.0))
    # --- torpedo: slow, ominous, wake strip ---
    ft0 = hit - 96; start = (es['root'].location.x - 3.7, 0.0, es['root'].location.z); end = (xh + 0.3, 0.0, -0.35)
    ang = atan2(end[2] - start[2], start[0] - end[0]); tp.rotation_euler = (0, ang, 0)
    kloc(tp, ft0, start, 'LINEAR'); kloc(tp, hit, end, 'LINEAR'); show(tp, ft0); hide(tp, hit + 1); cue(ft0, "torpedo launch / sonar ping")
    wk = fx("Wake", 'box', 'bubble', start, (0.01, 0.12, 0.1)); show(wk, ft0); hide(wk, hit + 40)
    for k in range(0, 5):
        f = ft0 + (hit - ft0) * k // 4; cx = start[0] + (end[0] - start[0]) * k / 4; cz = start[2] + (end[2] - start[2]) * k / 4
        kloc(wk, f, ((start[0] + cx) / 2, 0, (start[2] + cz) / 2), 'LINEAR'); kscl(wk, f, (max(0.01, abs(start[0] - cx)), 0.12, 0.1), 'LINEAR')
        kidx(wk, 'rotation_euler', 1, f, ang, 'LINEAR')
    explosion((xh + 0.3, -0.9, -0.3), hit, 2.1, debris=11); cue(hit, "TORPEDO EXPLOSION - big boom, ship groan")
    for k, sc in enumerate((0.55, 0.9)):
        pl = fx("Plume", 'cyl', 'spray', (xh + 0.3, 0.0, 0.0), (0.4, 0.4, 0.01), ol=True, olt=0.08); show(pl, hit); hide(pl, hit + 30 + k * 6)
        kscl(pl, hit, (0.4, 0.4, 0.01)); kscl(pl, hit + 8 + k * 3, (0.5 * sc + 0.2, 0.5 * sc + 0.2, 2.6 * sc)); kscl(pl, hit + 28 + k * 6, (0.3, 0.3, 0.01))
        kloc(pl, hit, (xh + 0.3, 0, 0.0)); kloc(pl, hit + 8 + k * 3, (xh + 0.3, 0, 1.3 * sc)); kloc(pl, hit + 28 + k * 6, (xh + 0.3, 0, 0.0))
    for q, (loc, r) in enumerate(((( 0.3, -0.915, -0.25), 0.58), ((-0.9, -0.915, -0.05), 0.3))):
        st = star(S['base'], "TorpHole%d" % q, loc, r); show(st, hit); ship['damage'].append(st)
    for q in range(10): puff((xh + 0.3 + 0.12 * q, -0.9, -0.1), hit + 6 + q * 8, 2.4, 0.5, 1.2, (0.9, 0), ol=True)
    # camera
    cam(1, (-5.5, 0, 0.8), 27, 16, 10); cam(tb(0, 0.40), (0.0, 0, 0.5), 30, 16, 9); cam(hit - 40, (2.0, 0, 0.3), 29, 14, 8); cam(hit + 2, (xh + 3.0, 0, 0.1), 30, 12, 7)
    cam(fE, (xh + 3.5, 0, 0.0), 30, 12, 8, i='CONSTANT'); shake(hit, 18, 0.55)
    S['xh'] = xh

def beat_dive():
    f1 = tb(1, 0); gb = S['gbA']; muz = lambda x: (x - 2.7, 0.0, 1.0)
    wipe_to(f1 - 9, f1, f1 + 3, f1 + 12)
    for st in S['ship']['damage']: hide(st, f1)
    fdrop = wf(1, 'drop'); fbelow = wf(1, 'below'); fg = wf(1, 'gunners'); f2 = tb(2, 0)
    way(f1, 1.0, 0.12); way(fdrop, 2.2, 0.12); way(fbelow + 10, 4.4, -3.4, pitch=7); way(tb(1, 0.66), 6.6, -6.0, pitch=2); way(f2 - 1, 9.0, -6.3, i='BEZIER')
    kloc(gb['root'], f1, (7.2, 0, 0.15)); kloc(gb['root'], f2 - 1, (3.8, 0, 0.15)); cue(fdrop, "whoosh: ship slips under")
    bubbles((2.6, 0, -0.2), fdrop + 6, 30, 3.0, 1.4, 1.4, 0.13); bubbles((4.4, 0, -3.0), fbelow + 14, 18, 2.6, 1.2, 1.2, 0.12)
    for k in range(3):                                                   # gunners keep shooting at the spot it used to be
        imp = fg + 6 + k * 26; gx = 7.2 - 3.4 * (imp - f1) / max(1, (f2 - f1)); fire = imp - 24; tx = 2.4 + 1.4 * k
        kinematic_arc("ShellB%d" % k, muz(gx), (tx, -0.4, 0.05), fire, imp, arc=1.6); flash(muz(gx), fire, 0.7); recoil(gb, fire); splash(tx, -0.3, imp, 1.0); cue(fire, "deck gun boom"); cue(imp, "plop (harmless)")
    for k in range(0, 5): krot(gb['gun'], tb(1, 0.3) + k * 22, (0, 0, radians(((-1) ** k) * 22)))
    cam(f1, (2.0, 0, 0.5), 24, 16, 10, i='BEZIER'); cam(fbelow + 10, (4.4, 0, -1.2), 27, 16, 9); cam(tb(1, 0.66), (7.0, 0, -3.2), 29, 16, 8); cam(f2 - 1, (10.0, 0, -3.4), 29, 16, 8)
    # the hook-camera cut: hold the last hook camera key until the wipe covers the screen
    S['wipe_f1'] = f1

def beat_hull():
    ves, ship = S['ves'], S['ship']; f2 = tb(2, 0); f3 = tb(3, 0)
    tA = wf(2, 'give'); tB = wf(2, 'thick', 0.2); tC = wf(2, 'crushes'); tD = wf(2, 'not'); tE = wf(2, 'ballast'); tF = wf(2, 'fill'); tG = wf(2, 'blow')
    way(f2, 9.0, -6.3); way(tA, 9.5, -10.0, pitch=3); way(tB + 20, 10.6, -10.3); way(tF, 11.6, -10.4); way(tF + 55, 12.2, -13.3, pitch=2); way(tG, 12.3, -13.4); way(tG + 60, 12.9, -9.0, pitch=-3); way(f3 - 1, 13.4, -8.2)
    # 1. the flat hull creaks, cracks, buckles
    for k, x in enumerate((-2.0, 0.0, 2.0)):
        st = star(S['base'], "Crack%d" % k, (x, -0.915, -0.15), 0.3, key='dark'); show(st, tA + 18 + k * 16)
        bubbles((vpos(tA).x + x, -0.9, -10.0), tA + 18 + k * 16, 8, 1.8, 0.6, 1.0, 0.08)
    for part in (ship['hull_low'], ship['hull_up']):
        for k in range(6): kscl(part, tA + 14 + k * 5, (1, 1 - 0.07 * (k % 2 + 1), 1 - 0.06 * (k % 2 + 1)))
    cue(tA + 14, "metal creak, groaning hull"); cue(tB, "CRUNCH then solid CLANK as the pressure hull snaps on")
    # 2. everything on the old deck is shed, old hull removed, pressure hull pops (amber)
    shed = list(ship['boxes']) + [ship['bridge'], ship['glass'], ship['funnel'], ship['funnel_top'], ship['mast'], ship['deck']]
    for k, o in enumerate(shed):
        p0 = o.location.copy(); a = RNG.random() * 2 - 1; up = 3.5 + RNG.random() * 3.0
        kloc(o, tB, p0, 'LINEAR'); kloc(o, tB + 40, (p0.x + a * 3.0, p0.y + (RNG.random() - .5) * 2, p0.z + up), 'LINEAR')
        krot(o, tB, (0, 0, 0), 'LINEAR'); krot(o, tB + 40, (RNG.random() * 5 - 2.5, RNG.random() * 5, RNG.random() * 4 - 2), 'LINEAR'); kscl(o, tB + 28, 1.0); kscl(o, tB + 40, 0.001); hide(o, tB + 41)
    for o in (ship['hull_low'], ship['hull_up']): kscl(o, tB, o.scale.copy()); kscl(o, tB + 10, 0.001); hide(o, tB + 11)
    for o in S['ship']['damage']: hide(o, tB + 1)
    for st in [x for x in bpy.data.objects if x.name.startswith("Crack")]: hide(st, tB + 11)
    bubbles((vpos(tB).x, 0, -10.0), tB, 36, 3.5, 5.0, 1.6, 0.14)
    pop(S['hullgrp'], tB + 6, 1.0, 12)
    for k in ('phull_out', 'phull_in', 'cut', 'hatch'): hl(k, tB + 6, 70)
    # 3. arrows: deep water pushes, thick hull holds, pressure bounces off
    arrows = S['arrows']
    for k, (o, tip, d) in enumerate(arrows):
        far = tip - d * 2.2
        kloc(o, tC - 30, far, 'BEZIER'); show(o, tC - 30); kscl(o, tC - 30, 0.01); kscl(o, tC - 22, 1.0)
        for p in range(3): kloc(o, tC - 14 + p * 16, far, 'BEZIER'); kloc(o, tC - 4 + p * 16, tip - d * 0.05, 'BEZIER')
        kloc(o, tD + 14, tip - d * 0.05); kloc(o, tD + 34, far - d * 1.4); kscl(o, tD + 22, 1.0); kscl(o, tD + 36, 0.01); hide(o, tD + 37)
    cue(tC, "deep pressure groan; arrows thump the hull"); cue(tD + 4, "metallic 'dink' - holds!")
    # 4. ballast: tanks pop, flood (sink), blow (rise)
    for T in S['tanks']:
        pop(T['asm'], tE, 1.0, 12)
    for k in ('tank_glass', 'tank_water', 'valve'): hl(k, tE, 60)
    for T in S['tanks']:
        w = T['water']
        kscl(w, tF - 1, (1, 1, 0.02)); kscl(w, tF + 44, (1, 1, 1.0)); kscl(w, tG - 1, (1, 1, 1.0)); kscl(w, tG + 40, (1, 1, 0.02))
        vx = (MID0 / 2 + 1.0 if T['name'] == 'Bow' else -MID0 / 2 - 1.0)
        for fb in (tF + 4,): bubbles((vpos(fb).x + vx + 0.45, 0.25, vpos(fb).z + 1.9), fb, 14, 1.8, 0.3, 1.0, 0.09)
        bubbles((vpos(tG + 6).x + vx, 0.0, vpos(tG + 6).z + 0.6), tG + 4, 26, 3.0, 0.9, 1.3, 0.13)
    cue(tF, "valves open: glug-glug flooding"); cue(tG, "compressed-air hiss and bubbling")
    cam(f2, (10.0, 0, -4.0), 29, 16, 8); cam(tA, (9.6, 0, -8.8), 24, 16, 9); cam(tB + 8, (10.4, 0, -9.8), 19, 18, 9); cam(tC, (10.6, 0, -9.8), 18, 20, 9)
    cam(tE, (11.0, 0, -10.0), 17, 18, 8); cam(tF + 30, (12.0, 0, -11.6), 20, 18, 8); cam(tG + 30, (12.6, 0, -11.2), 21, 18, 8); cam(f3 - 1, (13.6, 0, -8.6), 22, 18, 9)
    shake(tB + 3, 16, 0.5)

def beat_mast():
    f3 = tb(3, 0); f4 = tb(4, 0)
    tblind = wf(3, 'blind'); trun = wf(3, 'running'); tper = wf(3, 'periscope'); tsn = wf(3, 'snorkel'); tpull = wf(3, 'pull'); tsurf = wf(3, 'surface')
    bump = tblind + 18
    xb = PILLAR_X - 5.2
    way(f3, 13.4, -8.2); way(bump, xb, -7.6); way(bump + 22, xb - 1.0, -7.7); way(tper + 14, xb - 0.2, -5.4); way(tsn + 20, xb + 1.0, -3.2); way(f4 - 1, 18.0, -3.2)
    ves = S['ves']
    # blind bump
    cue(bump, "THUNK - hull bonks rock")
    for k in range(7):
        a = 2 * pi * k / 7; o = fx("Star", 'sph', 'amber_e', (xb + 4.3, -0.5, -7.2), 0.01)
        show(o, bump); hide(o, bump + 20); kscl(o, bump, 0.01); kscl(o, bump + 5, 0.14); kscl(o, bump + 18, 0.01)
        kloc(o, bump, (xb + 4.3, -0.5, -7.2), 'LINEAR'); kloc(o, bump + 18, (xb + 4.3 + cos(a) * 1.3, -0.5 + sin(a) * 0.3, -7.2 + sin(a) * 1.3 + cos(a) * 0.2), 'LINEAR')
    kscl(ves, bump - 1, (1, 1, 1)); kscl(ves, bump + 2, (0.93, 1.04, 1.04)); kscl(ves, bump + 10, (1, 1, 1))
    pop(S['sail'], tper - 18, 1.0, 12); pop(S['sailwin'], tper - 18, 1.0, 12)
    # air gauge
    for o in S['hud']: show(o, trun - 6); hide(o, tb(5, 0.0))
    F = S['hudfill']; kscl(F, 1, (1, 1, 1)); kscl(F, trun, (1, 1, 1)); kscl(F, tper + 20, (0.14, 1, 1)); kscl(F, tpull + 6, (0.14, 1, 1)); kscl(F, tsurf + 34, (1.0, 1, 1)); kscl(F, f4 + 30, (1.0, 1, 1))
    ce = REG['hud_fill']['emit']; kval(ce, 1, (*lin((0.30, 0.85, 0.40)), 1)); kval(ce, trun, (*lin((0.30, 0.85, 0.40)), 1)); kval(ce, trun + 50, (*lin((0.95, 0.70, 0.20)), 1)); kval(ce, tper + 20, (*lin((0.90, 0.20, 0.15)), 1)); kval(ce, tpull + 8, (*lin((0.90, 0.20, 0.15)), 1)); kval(ce, tsurf + 34, (*lin((0.30, 0.85, 0.40)), 1))
    # masts: tip stays ~0.7 above the surface
    top = R_ + 1.2; vz = lambda f: vpos(f).z
    pt, ph, st_, sh = S['periTube'], S['periHead'], S['snkTube'], S['snkHead']
    for piv, tube, head, f0, fs in ((S['periPiv'], pt, ph, tper, 'peri'), (S['snkPiv'], st_, sh, tsn, 'snk')):
        pop(piv, f0 - 4, 1.0, 8)
        for f in (f0 - 4, f0 + 14, f0 + 30, f4 - 1):
            ln = max(0.05, 0.75 - (vz(f) + top)) if f >= f0 + 14 else 0.05 + (0.75 - (vz(f) + top)) * 0.0
            kscl(tube, f, (1, 1, ln)); kloc(head, f, (0, 0, ln))
    hl('peri', tper, 50); hl('lens', tper, 50); hl('pipe', tsn, 50); hl('valve', tsn, 50); cue(tper, "servo whirr: periscope rises"); cue(tsn, "pneumatic hiss: snorkel mast rises")
    # periscope view cone toward the patrol boat; snorkel air arrows
    cone = fx("ViewCone", 'cyl', 'view_cone', (0, 0, 0), (0.01, 0.01, 0.01)); show(cone, tper + 28); hide(cone, tpull + 40)
    pb = S['patB']['root']
    kloc(pb, f3, (38, 0, 0.15)); kloc(pb, f4, (30.5, 0, 0.15)); kloc(pb, tper + 30, (34, 0, 0.15))
    for k in range(3):
        a = fx("AirArrow", 'cyl', 'arrow', (0, 0, 0), (0.07, 0.07, 0.3), ol=False); show(a, tpull + k * 9); hide(a, tpull + 60 + k * 9)
        for q in range(3):
            fq = tpull + k * 9 + q * 17; p = vpos(fq)
            kloc(a, fq, (p.x - 0.3, 0.0, 0.8 - q * 0.0), 'LINEAR'); kloc(a, fq + 16, (p.x - 0.3, 0.0, p.z + top + 0.05), 'LINEAR')
    cam(f3, (14.8, 0, -8.0), 24, 18, 9); cam(bump - 6, (xb + 2.0, 0, -7.4), 14, 20, 6); cam(bump + 26, (xb - 0.5, 0, -7.0), 15, 18, 8); cam(tper + 20, (xb + 0.4, 0, -3.4), 22, 17, 9)
    cam(tsn + 30, (xb + 1.4, 0, -2.6), 20, 17, 10); cam(f4 - 1, (19.0, 0, -2.8), 22, 17, 10); shake(bump, 14, 0.45)
    S['xb_end'] = 18.0

def beat_drive():
    f4 = tb(4, 0); f5 = tb(5, 0); ves = S['ves']
    tsn = wf(4, 'sneak'); tdi = wf(4, 'diesel'); tox = wf(4, 'oxygen'); ttr = wf(4, 'trail'); tsw = wf(4, 'switch'); tel = wf(4, 'electric'); tqu = wf(4, 'quiet'); tnu = wf(4, 'nuclear'); trg = wf(4, 'range')
    way(f4, 18.0, -3.2); way(tsw, 22.5, -3.2); way(tel + 40, 24.4, -6.3); way(tnu, 26.0, -6.4); way(trg, 28.4, -6.4); way(f5 - 1, 33.0, -6.6)
    pb = S['patB']['root']; kloc(pb, f4, (30.5, 0, 0.15)); kloc(pb, ttr, (27.0, 0, 0.15)); kloc(pb, tsw + 24, (22.0, 0, 0.15)); kloc(pb, tqu + 40, (17.0, 0, 0.15)); kloc(pb, f5 - 1, (10.0, 0, 0.15))
    # diesel pops in, rattles, smoke trail on the surface
    dsl = S['diesel']; pop(dsl, tdi, 1.0, 10); hl('diesel', tdi, 60); hl('diesel_b', tdi, 60); cue(tdi, "diesel rumble starts, rattling")
    for k in range(0, int((tsw - tdi)), 3): kloc(dsl, tdi + 10 + k, (-1.1, 0.0, -0.12 + (0.012 if (k // 3) % 2 else -0.012)), 'LINEAR')
    f = tdi + 6
    while f < tsw + 10:
        p = vpos(f); puff((p.x - 0.30, 0.0, 0.55), f, 3.2, 0.42, 0.6, (0.0, 0.0), ol=True); f += 8
    for q, fb in enumerate((tox, tox + 40)): cue(fb, "gauge alarm beeps (oxygen)")
    # patrol boat follows the trail; sonar rings sweep past the quiet sub
    kscl(ves, tdi, (1, 1, 1))
    for k, (fr, a) in enumerate(((ttr + 6, 'a'), (tqu - 10, 'b'), (tqu + 24, 'c'))):
        key = 'ring_' + a; emit(key, (0.45, 0.95, 1.0), 2.0, alpha=0.8)
        bm = annulus_mesh(0.93, 1.0); r = mk("Sonar" + a, bm, [key], loc=(pb.location.x, 0, -0.6), ol=0, smooth=False, coll='FX', fix=False)
        pxx = {'a': 26.4, 'b': 22.2, 'c': 20.0}[a]; r.location = (pxx, 0, -0.6)
        show(r, fr); hide(r, fr + 46); kscl(r, fr, (0.2, 1, 0.2), 'LINEAR'); kscl(r, fr + 45, (9.0, 1, 9.0), 'LINEAR')
        kval(REG[key]['alpha'], fr, 0.8); kval(REG[key]['alpha'], fr + 45, 0.0); cue(fr, "sonar ping")
    # switch: diesel ejected, motor + battery pop (amber), snorkel retracts
    unpop(dsl, tsw, 1.0, 8)
    bubbles((22.0 - 3.5, 0, -3.4), tsw, 20, 1.8, 0.6, 1.0, 0.1); cue(tsw, "clunk: diesel disconnects")
    pop(S['motor'], tel, 1.0, 10); pop(S['batt'], tel + 6, 1.0, 10)
    for k in ('motor', 'dark', 'batt', 'hazard'): hl(k, tel, 70)
    cue(tel, "soft electric hum begins"); cue(tqu, "silence - only a faint whir")
    for k in ('snkTube',): kscl(S[k], tsw + 6, S[k].scale.copy()); kscl(S[k], tsw + 30, (1, 1, 0.05))
    kloc(S['snkHead'], tsw + 6, S['snkHead'].location.copy()); kloc(S['snkHead'], tsw + 30, (0, 0, 0.05))
    kscl(S['periTube'], tqu + 4, S['periTube'].scale.copy()); kscl(S['periTube'], tqu + 30, (1, 1, 0.05)); kloc(S['periHead'], tqu + 4, S['periHead'].location.copy()); kloc(S['periHead'], tqu + 30, (0, 0, 0.05))
    # nuclear
    pop(S['reactor'], tnu, 1.0, 10); hl('shield', tnu, 70); hl('hazard', tnu, 70)
    cue(tnu, "deep reactor thrum, rising"); cue(trg, "whoosh: sub accelerates")
    # prop: rpm per stage (radians per second)
    spin = [(1, 2.0), (tdi, 9.0), (tsw, 1.0), (tel, 4.5), (tnu, 5.0), (trg, 11.0), (f5, 11.0)]; ang = 0.0
    for (fa, wa), (fb, wb) in zip(spin, spin[1:]):
        kidx(S['prop'], 'rotation_euler', 0, fa, ang, 'LINEAR'); ang += wa * (fb - fa) / FPS
    kidx(S['prop'], 'rotation_euler', 0, f5, ang, 'LINEAR')
    cam(f4, (20.5, 0, -2.0), 22, 17, 9)
    cam(tdi + 4, (vpos(tdi + 4).x - 2.8, 0, -2.6), 12.5, 22, 6); cam(ttr, (vpos(ttr).x - 0.5, 0, -1.4), 20, 17, 10); cam(tsw, (vpos(tsw).x - 1.2, 0, -2.0), 18, 20, 8)
    cam(tel + 6, (vpos(tel).x - 3.0, 0, -5.0), 12.5, 24, 6); cam(tqu + 18, (vpos(tqu).x + 0.5, 0, -3.2), 24, 17, 9); cam(tnu + 4, (vpos(tnu).x - 3.0, 0, -5.8), 12.5, 24, 6)
    cam(trg + 4, (vpos(trg).x + 2.0, 0, -5.4), 22, 17, 8); cam(f5 - 1, (vpos(f5).x + 3.0, 0, -5.4), 25, 16, 8)

def beat_job():
    f5 = tb(5, 0); f6 = tb(6, 0)
    tco = wf(5, 'containers'); tbl = wf(5, 'blocked'); twi = wf(5, 'without'); tsf = wf(5, 'surfacing')
    way(f5, 33.0, -6.6); way(tbl, 40.0, -9.5); way(tsf, 47.0, -13.0); way(tb(5, 0.93), 51.5, -13.3); way(f6 - 1, 53.8, -13.8)
    for k in ('c_red', 'c_blue', 'c_yel', 'c_grn', 'c_org'): hl(k, tco, 50)
    for k in ('net', 'mine', 'buoy_r', 'buoy_w'): hl(k, tbl, 70)
    cue(tbl, "alarm klaxon / warning bell"); cue(tsf, "sub slips under the net, quiet")
    # surface-blocking "X" : sub tries to go up, net says no  (a quick bob)
    cam(f5, (38.5, 0, -4.5), 34, 14, 8); cam(tco, (46.0, 0, -3.5), 40, 14, 7); cam(tbl, (49.0, 0, -4.8), 38, 14, 8); cam(tsf, (49.5, 0, -8.4), 34, 14, 7); cam(f6 - 1, (56.0, 0, -11.0), 28, 16, 8)
    S['net_pass'] = tsf

def beat_hatch():
    f6 = tb(6, 0); f7 = tb(7, 0); ves = S['ves']
    tst = wf(6, 'stretch'); tlo = wf(6, 'long', 0.0); tcy = wf(6, 'cylinder'); tmo = wf(6, 'mount'); tha = wf(6, 'hatch'); tdo = wf(6, 'door'); tro = wf(6, 'rollers'); tcg = wf(6, 'cargo'); tsl = wf(6, 'slides'); tse = wf(6, 'seabed')
    XR, ZR = 58.0, -15.5
    way(f6, 53.8, -13.8); way(f6 + 40, XR, ZR, pitch=0); way(f7 - 1, XR, ZR)
    dust((XR, 0, -16.2), f6 + 40, 8, 0.9, 6.0); cue(f6 + 42, "soft landing - silt puff")
    # --- stretch: mid body grows, ends move apart, followers ride along ---
    sD = 52; sD2 = tst + sD
    kscl(S['midAsm'], tst, (MID0, 1, 1)); kscl(S['midAsm'], sD2, (MID1, 1, 1))
    for asm, a, b in ((S['bowAsm'], MID0 / 2, MID1 / 2), (S['sternAsm'], -MID0 / 2, -MID1 / 2), (S['sternAdd'], -MID0 / 2, -MID1 / 2)):
        kloc(asm, tst, (a, 0, 0)); kloc(asm, sD2, (b, 0, 0))
    for T, a, b in ((S['tankBowAsm'], MID0 / 2 + 1.0, MID1 / 2 + 1.0), (S['tankSternAsm'], -MID0 / 2 - 1.0, -MID1 / 2 - 1.0)):
        kloc(T, tst, (a, 0, 0)); kloc(T, sD2, (b, 0, 0))
    for k, o in enumerate(S['ribs'][2:]): pop(o, tst + 14 + k * 8, 1.0, 8)
    for k in ('phull_out', 'phull_in', 'cut', 'rib'): hl(k, tcy - 10, 70)
    cue(tst, "stretching metal screech + servo"); cue(sD2, "hull locks - heavy clunk")
    # --- bay interior + hatch door ---
    pop(S['rails'], tmo - 8, 1.0, 10)
    kscl(S['bay'][0], 1, 0.001)
    for k, c in enumerate(S['bay']): pop(c, tmo + 4 + k * 5, 1.0, 10)
    hl('hatch', tha, 90); cue(tha, "hydraulic hiss: hatch door lifts")
    krot(S['bowHinge'], tdo - 6, (0, 0, 0)); krot(S['bowHinge'], tdo + 26, (0, radians(-72), 0))
    bubbles((XR + 3.7, 0, ZR + 0.8), tdo, 10, 1.2, 0.5, 0.9, 0.08)
    pop(S['ramp'], tro, 1.0, 6); kscl(S['ramp'], tro, (0.001, 1, 1)); kscl(S['ramp'], tro + 22, (1, 1, 1))
    for k in ('roller', 'rail'): hl(k, tro, 70)
    cue(tro, "rollers rattle into place")
    # --- containers slide out one by one (front first), roller spin synced ---
    v = 1.6; rx = lambda i: BAY_X[i]; ramp_x0 = MID1 / 2; seab_z = (ZR + BAY_Z - 0.4)
    final_x = {2: 12.4, 1: 11.1, 0: 9.8}
    first = tsl; last_end = first
    for j, i in enumerate((2, 1, 0)):
        c = S['bay'][i]; t0 = first + int(j * 0.95 * FPS); x0 = rx(i); x1 = ramp_x0 + 0.1; x2 = ramp_x0 + 2.55 * cos(radians(8)) ; x3 = final_x[i]
        z0 = BAY_Z; z2 = BAY_Z - 0.40
        ta = t0; tb_ = ta + int((x1 - x0) / v * FPS); tc = tb_ + int((x2 - x1) / v * FPS); td = tc + int((x3 - x2) / v * FPS * 0.9)
        kloc(c, ta, (x0, 0, z0), 'LINEAR'); kloc(c, tb_, (x1, 0, z0), 'LINEAR'); kloc(c, tc, (x2, 0, z2), 'LINEAR'); kloc(c, td, (x3, 0, z2), 'BEZIER')
        krot(c, tb_, (0, 0, 0), 'LINEAR'); krot(c, tb_ + 4, (0, radians(8), 0), 'LINEAR'); krot(c, tc - 2, (0, radians(8), 0), 'LINEAR'); krot(c, tc + 4, (0, 0, 0), 'LINEAR')
        dust((XR + x2, 0, ZR + z2 - 0.3), tc, 4, 0.45, 1.2); cue(ta, "container rumbles over rollers"); cue(tc, "thud on seabed"); last_end = max(last_end, td)
        S.setdefault('cont_end', []).append((c, td, i))
    for o in S['rollers'] + S['ramp_rollers']:
        kidx(o, 'rotation_euler', 1, first - 2, 0.0, 'LINEAR'); kidx(o, 'rotation_euler', 1, last_end, (last_end - first) / FPS * v / 0.07, 'LINEAR')
    # delivered: sparkle + vanish at the drop zone
    for c, td, i in S['cont_end']:
        tv = last_end + 14
        hl({0: 'c_red', 1: 'c_blue', 2: 'c_yel'}[i], tv, 10)
        kscl(c, tv, 1.0); kscl(c, tv + 6, 1.15); kscl(c, tv + 14, 0.001); hide(c, tv + 15)
    cue(last_end + 14, "delivery chime x3"); S['cargo_done'] = last_end + 16
    cam(f6, (55.0, 0, -12.8), 27, 15, 9); cam(f6 + 42, (XR + 0.5, 0, -13.2), 25, 16, 8); cam(tst + 28, (XR + 0.4, 0, -13.2), 29, 16, 8); cam(tmo, (XR + 2.0, 0, -13.8), 25, 18, 7)
    cam(tdo, (XR + 5.0, 0, -14.0), 21, 20, 6); cam(tro + 10, (XR + 7.5, 0, -14.3), 23, 18, 6); cam(tsl + 40, (XR + 8.5, 0, -14.3), 23, 17, 6); cam(last_end, (XR + 9.0, 0, -14.3), 23, 15, 7); cam(f7 - 1, (XR + 6.5, 0, -14.6), 22, 16, 8)

def beat_big():
    f7 = tb(7, 0); f8 = tb(8, 0); XR, ZR = 58.0, -15.5
    top = wf(7, 'oversized'); tfit = wf(7, 'fit')
    M0 = S['machine']; MX = XR + MID1 / 2 + 1.75 + 0.06
    unpop(S['ramp'], f7 + 2, 1.0, 20)
    for o in S['ramp_rollers']: hide(o, f7 + 22)
    kloc(M0, 1, (84.0, 0, -15.35)); show(M0, f7 + 4); kloc(M0, f7 + 4, (84.0, 0, -15.35), 'LINEAR'); kloc(M0, tfit - 12, (MX + 0.1, 0, -15.35), 'LINEAR')
    hl('machine', f7 + 6, 90); hl('machine_dk', f7 + 6, 90); cue(f7 + 6, "heavy machinery scrapes in, diesel puttering")
    # bonk: squash, recoil, shake, stars
    kloc(M0, tfit - 11, (MX, 0, -15.35), 'LINEAR'); kloc(M0, tfit - 5, (MX + 0.6, 0, -15.35)); kloc(M0, tfit + 8, (MX + 0.18, 0, -15.35))
    kscl(M0, tfit - 12, (1, 1, 1)); kscl(M0, tfit - 10, (0.92, 1.05, 1.05)); kscl(M0, tfit - 4, (1, 1, 1))
    for k in range(8):
        a = 2 * pi * k / 8; o = fx("Star", 'sph', 'amber_e', (XR + MID1 / 2 + 0.2, -1.0, -14.3), 0.01); show(o, tfit - 11); hide(o, tfit + 10)
        kscl(o, tfit - 11, 0.01); kscl(o, tfit - 6, 0.16); kscl(o, tfit + 8, 0.01); kloc(o, tfit - 11, (XR + MID1 / 2 + 0.2, -1.0, -14.3), 'LINEAR'); kloc(o, tfit + 8, (XR + MID1 / 2 + 0.2 + cos(a) * 1.5, -1.0, -14.3 + sin(a) * 1.5), 'LINEAR')
    cue(tfit - 11, "BONK - metal on metal"); dust((MX, 0, -16.2), tfit - 10, 5, 0.6, 2.4)
    way(f7, 58.0, -15.5); way(f8 - 1, 58.0, -15.5)
    cam(f7, (XR + 6.0, 0, -14.2), 23, 16, 8); cam(top, (XR + 7.5, 0, -14.2), 22, 16, 7); cam(tfit - 12, (XR + 6.5, 0, -14.2), 19, 18, 6); cam(f8 - 1, (XR + 6.5, 0, -14.2), 21, 18, 7); shake(tfit - 11, 14, 0.3)
    S['MX'] = MX

def beat_cradle():
    f8 = tb(8, 0); f9 = tb(9, 0); XR, ZR = 58.0, -15.5; MX = S['MX']; ves = S['ves']
    tlk = wf(8, 'lock'); tst = wf(8, 'streamlined'); tcr = wf(8, 'cradle'); tbe = wf(8, 'belly'); tre = wf(8, 'release'); tar = wf(8, 'arrival')
    HZ = -12.95; REL_X = MX + 10.8; S['REL_X'] = REL_X
    tarr = tcr + 18; tlock = tbe + 24; tlift = tlock + 8; trel = tar + 10
    krot(S['bowHinge'], f8 + 4, (0, radians(-72), 0)); krot(S['bowHinge'], f8 + 34, (0, 0, 0))
    way(f8, XR, ZR); way(f8 + 6, XR, ZR); way(tlk + 8, XR + 1.0, HZ, pitch=0); way(tarr, MX, HZ); way(tlock, MX, HZ); way(trel - 36, REL_X, -9.6); way(trel, REL_X, -9.9); way(trel + 40, REL_X, -9.9); way(f9 - 1, REL_X + 1.0, -9.0)
    cue(f8 + 4, "hatch door closes - thunk"); cue(tlk + 8, "sub lifts off the seabed - silt puff"); dust((XR, 0, -16.2), tlk + 8, 8, 0.9, 6.0)
    cr = S['cradle']; pop(cr, tlk, 1.0, 10); hl('cradle', tlk, 80)
    for y in S['yokes']:
        for side, sgn in (('near', -1), ('far', 1)):
            o = y[side]; krot(o, tlk, (sgn * radians(72), 0, 0)); krot(o, tcr + 4, (sgn * radians(72), 0, 0)); krot(o, tcr + 30, (0, 0, 0))
    cue(tcr + 4, "clamps swing shut - ker-chunk"); cue(tlock, "locking pins thunk")
    for k, (fa, sx) in enumerate(zip(S['fairs'], (1, -1))):
        pop(fa, tst, 1.0, 10); kloc(fa, tst + 8, (sx * 4.6, 0, CZ)); kloc(fa, tbe + 10, (sx * 4.6, 0, CZ)); kloc(fa, tbe + 34, (sx * 2.7, 0, CZ))
    hl('fairing', tst, 80)
    # machine swap: world copy -> carried copy (identical pose) at lock; reverse at release
    Mw, Mc = S['machine'], S['machineC']
    kloc(Mw, f8, (MX, 0, -15.35)); hide(Mw, tlock); show(Mc, tlock); hide(Mc, trel + 1)
    show(Mw, trel + 1); xr = REL_X; zr0 = -9.9 + CZ
    kloc(Mw, trel + 1, (xr, 0, zr0)); kloc(Mw, trel + 22, (xr, 0, -15.35), 'BEZIER'); kloc(Mw, trel + 28, (xr, 0, -15.1)); kloc(Mw, trel + 36, (xr, 0, -15.35))
    kscl(Mw, trel + 22, (1, 1, 1)); kscl(Mw, trel + 24, (1.05, 0.94, 1.05)); kscl(Mw, trel + 30, (1, 1, 1))
    dust((xr, 0, -16.2), trel + 22, 7, 0.9, 4.0); cue(trel + 22, "THUD - machine lands, silt cloud")
    # release: fairings retract, yokes open, sub eases up
    for y in S['yokes']:
        for side, sgn in (('near', -1), ('far', 1)):
            o = y[side]; krot(o, trel - 14, (0, 0, 0)); krot(o, trel + 12, (sgn * radians(72), 0, 0))
    for fa, sx in zip(S['fairs'], (1, -1)): kloc(fa, trel - 28, (sx * 2.7, 0, CZ)); kloc(fa, trel - 4, (sx * 4.6, 0, CZ)); kscl(fa, trel + 20, 1.0); kscl(fa, trel + 30, 0.001); hide(fa, trel + 31)
    unpop(cr, trel + 40, 1.0, 10)
    hl('cradle', trel - 14, 60); cue(trel - 14, "yokes unlatch - release")
    cam(f8, (XR + 4.0, 0, -13.2), 28, 16, 9); cam(tlk + 10, (XR + 3.5, 0, -13.4), 26, 17, 8); cam(tarr, (MX, 0, -13.2), 25, 20, 7); cam(tcr + 18, (MX, 0, -13.8), 21, 22, 5)
    cam(tbe + 30, (MX, 0, -13.8), 24, 20, 7); cam(tlock + 18, (vpos(tlock + 18).x + 2.0, 0, -12.0), 28, 18, 8); cam(trel - 30, (REL_X - 1.0, 0, -12.4), 27, 18, 8); cam(trel + 18, (REL_X, 0, -13.6), 22, 18, 6); cam(f9 - 1, (REL_X + 1.0, 0, -12.0), 26, 17, 8)

def beat_payoff():
    f9 = tb(9, 0); fE = NFRAMES
    tco = wf(9, 'congratulations'); tsu = wf(9, 'submarine'); tha = wf(9, 'heavy'); tun = wf(9, 'unseen'); tsh = wf(9, 'ships')
    REL_X = S['REL_X']
    way(f9, REL_X + 1.0, -9.0); way(tsu - 12, REL_X + 1.4, -7.0, yaw=0); way(tsu + 50, REL_X - 0.5, -6.0, yaw=180, pitch=0)
    way(tun, REL_X - 10.0, -5.6, yaw=180); way(fE - 10, REL_X - 30.0, -5.4, yaw=180); way(fE, REL_X - 32.0, -5.4, yaw=180)
    for k in ('phull_out', 'sail', 'cut', 'hatch', 'tank_glass'): hl(k, tsu + 40, 60)
    cue(tco, "fanfare sting"); cue(tsu + 50, "sub turns - bubbling whoosh"); cue(tun, "gentle ambient: sub glides unseen")
    pb = S['patC']['root']; kloc(pb, f9, (REL_X + 14, 0, 0.15)); kloc(pb, tun - 20, (REL_X - 14, 0, 0.15)); kloc(pb, fE, (REL_X - 40, 0, 0.15))
    for q in range(0, 6): bubbles((vpos(tsu + 54 + q * 16).x + 4.0 * (-1 if q else 1), 0.0, vpos(tsu + 54 + q * 16).z), tsu + 54 + q * 16, 8, 1.6, 0.5, 1.0, 0.1)
    cam(f9, (REL_X + 1.0, 0, -9.0), 26, 17, 9); cam(tsu, (REL_X + 1.0, 0, -7.2), 23, 18, 10); cam(tsu + 50, (REL_X - 0.5, 0, -5.4), 20, 20, 9)
    for ff in (tun, tsh + 30, fE - 12): v_ = vpos(ff); cam(ff, (v_.x - 2.0, 0, v_.z + 1.2), 22, 18, 10)
    a = REG['wipe']['alpha']; kval(a, fE - 22, 0.0); kval(a, fE, 1.0)      # fade to white so the last frame matches the first (loop)
    S['payoff_f'] = (f9, fE)

# =====================================================================================
#  EXPORTS  (SRT captions, narration, foley cue sheet)
# =====================================================================================
def srt_time(t):
    ms = int(round(t * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return "%02d:%02d:%02d,%03d" % (h, m, s, ms)

def export_sidecars(outdir):
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "captions.srt"), "w") as fh:
        for i, (t0, t1, txt) in enumerate(CAPTIONS, 1): fh.write("%d\n%s --> %s\n%s\n\n" % (i, srt_time(t0), srt_time(t1), txt))
    with open(os.path.join(outdir, "narration.txt"), "w") as fh:
        for i, b in enumerate(BEATS): fh.write("[%02d] %s  (%.2fs - %.2fs)\n%s\n\n" % (i, b['key'].upper(), BEAT_T0[i], BEAT_T0[i] + BEAT_DUR[i], b['text']))
    with open(os.path.join(outdir, "foley_cues.txt"), "w") as fh:
        fh.write("frame\ttime(s)\tcue\n")
        for f, t in sorted(CUES): fh.write("%d\t%.2f\t%s\n" % (f, (f - 1) / FPS, t))

# =====================================================================================
#  BUILD EVERYTHING
# =====================================================================================
def build_all(voice_len=None, beat_starts=None, captions=True):
    init_scene(); build_palette(); build_timeline(voice_len, beat_starts)
    build_env(); build_dropzone()
    S['gbA'] = build_gunboat('A', (7.2, 0, 0.15)); S['patB'] = build_gunboat('B', (38, 0, 0.15)); S['patC'] = build_gunboat('C', (95, 0, 0.15))
    S['es'] = build_enemy_sub((11.5, 0, -2.0)); S['torp'] = build_torpedo()
    build_sub()
    S['machine'] = build_machine('Machine'); S['machineC'] = build_machine('MachineC', parent=S['ves'], loc=(0, 0, CZ))
    S['arrows'] = build_arrows(); build_stage(); build_hud()
    b = lambda i, f=0.0: tb(i, f)
    hide(S['gbA']['root'], b(2)); hide(S['es']['root'], b(2)); show(S['patB']['root'], b(3) - 30); hide(S['patB']['root'], b(5)); show(S['patC']['root'], b(9) - 20)
    beat_hook(); beat_dive(); beat_hull(); beat_mast(); beat_drive(); beat_job(); beat_hatch(); beat_big(); beat_cradle(); beat_payoff()
    wipe_to(1, 1, 1, 10)
    if captions: build_captions()
    apply_vessel(); apply_vis()
    scene.frame_start, scene.frame_end = 1, NFRAMES; scene.frame_set(1)

# =====================================================================================
#  RENDER SETTINGS
# =====================================================================================
def trySet(o, name, val):
    try: setattr(o, name, val)
    except Exception: pass

def configure_render(scale=100, samples=None):
    r = scene.render
    try: r.engine = 'BLENDER_EEVEE'
    except TypeError: r.engine = 'BLENDER_EEVEE_NEXT'
    r.resolution_x, r.resolution_y, r.resolution_percentage, r.fps = RES_X, RES_Y, scale, FPS
    r.film_transparent = False
    scene.view_settings.view_transform = 'Standard'; scene.view_settings.look = 'None'
    ev = scene.eevee
    trySet(ev, 'taa_render_samples', samples or SAMPLES); trySet(ev, 'taa_samples', 16)
    for n, v in (('use_soft_shadows', True), ('use_gtao', False), ('use_ssr', False), ('shadow_cascade_size', '2048'), ('shadow_cube_size', '1024'),
                 ('use_bloom', True), ('bloom_threshold', 1.2), ('bloom_intensity', 0.08), ('use_shadows', True)): trySet(ev, n, v)

STILL_POINTS = [("hook_hit", 0, 'tear', 0.12), ("dive", 1, 'below', 1.0), ("hull_replace", 2, 'thick', 0.9), ("hull_pressure", 2, 'crushes', 0.9), ("hull_ballast_flood", 2, 'fill', 1.4),
                ("mast_bump", 3, 'blind', 0.95), ("mast_periscope", 3, 'snorkel', 1.1), ("drive_diesel", 4, 'oxygen', 0.2), ("drive_electric", 4, 'quiet', 0.2), ("drive_nuclear", 4, 'nuclear', 1.0),
                ("job_blockade", 5, 'blocked', 0.9), ("hatch_stretch", 6, 'cylinder', 0.3), ("hatch_door", 6, 'rollers', 0.2), ("hatch_slide", 6, 'slides', 2.2),
                ("big_bonk", 7, 'fit', 0.35), ("cradle_lock", 8, 'cradle', 1.3), ("cradle_release", 8, 'arrival', 0.9), ("payoff", 9, 'unseen', 0.6)]

def render_still(path, frame):
    scene.frame_set(frame); scene.render.image_settings.file_format = 'PNG'; scene.render.filepath = path
    t = time.time(); bpy.ops.render.render(write_still=True); print("  still frame %d -> %s  (%.1fs)" % (frame, path, time.time() - t))

def audio_len(path):
    try:
        import aud; s = aud.Sound(path); return s.length / s.specs[0]
    except Exception as e:
        print("WARNING: could not read audio length (%s); using the default narration pace" % e); return None

def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    A = dict(still=None, frame=None, scale=100, samples=None, out=None, render=False, frames=None, mp4=False, voice=None, starts=None,
             beat_stills=False, captions=True, blend=True, resume=False); i = 0
    while i < len(argv):
        a = argv[i]
        if a == '--still': A['still'] = float(argv[i + 1]); i += 1
        elif a == '--frame': A['frame'] = int(argv[i + 1]); i += 1
        elif a == '--scale': A['scale'] = int(argv[i + 1]); i += 1
        elif a == '--samples': A['samples'] = int(argv[i + 1]); i += 1
        elif a == '--out': A['out'] = argv[i + 1]; i += 1
        elif a == '--frames': A['frames'] = (int(argv[i + 1]), int(argv[i + 2])); i += 2
        elif a == '--voice': A['voice'] = argv[i + 1]; i += 1
        elif a == '--beat-starts': A['starts'] = [float(x) for x in argv[i + 1].split(",")]; i += 1
        elif a == '--render': A['render'] = True
        elif a == '--mp4': A['mp4'] = True
        elif a == '--resume': A['resume'] = True
        elif a == '--beat-stills': A['beat_stills'] = True
        elif a == '--no-captions': A['captions'] = False
        elif a == '--no-blend': A['blend'] = False
        i += 1
    return A

def main():
    global SCRIPT_DIR
    try: SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
    except NameError: SCRIPT_DIR = os.path.dirname(bpy.data.filepath) or os.getcwd()
    A = parse_args(); t0 = time.time()
    out = A['out'] or os.path.join(SCRIPT_DIR, OUT_DIR); out = os.path.abspath(out); os.makedirs(out, exist_ok=True)
    vl = audio_len(A['voice']) if A['voice'] else None
    build_all(vl, A['starts'], A['captions']); configure_render(A['scale'], A['samples'])
    if A['voice']:
        try:
            se = scene.sequence_editor_create(); se.sequences.new_sound("voiceover", os.path.abspath(A['voice']), 1, 1)
        except Exception as e: print("WARNING: voice-over not added to the sequencer:", e)
    export_sidecars(out)
    print("SCENE BUILT: %d frames (%.1f s) at %dx%d, %d objects, %.1fs" % (NFRAMES, TOTAL_S, RES_X, RES_Y, len(bpy.data.objects), time.time() - t0))
    for i, b in enumerate(BEATS): print("  beat %d %-7s %6.2fs -> %6.2fs  frames %d-%d" % (i, b['key'], BEAT_T0[i], BEAT_T0[i] + BEAT_DUR[i], tb(i, 0), tb(i, 1.0) - 1))
    if A['blend']:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(SCRIPT_DIR, "submarine_cargo.blend"), compress=True)
    if A['beat_stills']:
        os.makedirs(os.path.join(out, "stills"), exist_ok=True)
        for k, (name, bi, word, off) in enumerate(STILL_POINTS): render_still(os.path.join(out, "stills", "%02d_%s.png" % (k, name)), wf(bi, word, off))
    if A['still'] is not None or A['frame'] is not None:
        f = A['frame'] if A['frame'] is not None else FR(A['still']); render_still(os.path.join(out, "still_%05d.png" % f), f)
    if A['render']:
        r = scene.render
        if A['frames']: scene.frame_start, scene.frame_end = A['frames']
        if A['mp4']:
            r.image_settings.file_format = 'FFMPEG'; r.ffmpeg.format = 'MPEG4'; r.ffmpeg.codec = 'H264'; r.ffmpeg.constant_rate_factor = 'HIGH'; r.ffmpeg.ffmpeg_preset = 'GOOD'
            r.ffmpeg.audio_codec = 'AAC' if A['voice'] else 'NONE'; r.filepath = os.path.join(out, "submarine_cargo_")
        else:
            os.makedirs(os.path.join(out, "frames"), exist_ok=True); r.image_settings.file_format = 'PNG'; r.filepath = os.path.join(out, "frames", "frame_")
            if A['resume']: r.use_overwrite = False; r.use_placeholder = True
        print("RENDERING frames %d-%d  ->  %s" % (scene.frame_start, scene.frame_end, r.filepath)); bpy.ops.render.render(animation=True)
        print("DONE in %.1f min" % ((time.time() - t0) / 60))

main()

"""Story timeline. Every time below is in SECONDS of the voiceover (59.4 s). F(t) converts to frames.
Voiceover beats (measured with silence detection + word counts):
  0.0-7.6   hook: ordinary cargo ship is torn apart        | 22.7-30.1  periscope + snorkel
  7.85-12.7 hull dropped below the waves                   | 30.2-34.4  patrols / diesel gives us away
  12.7-17.5 thick pressure hull                            | 34.4-38.9  electric drive + nuclear power
  17.5-22.1 ballast tanks                                  | 39.3-51.0  real job: stretch, hatch, cradle
  51.5-59.4 result                                         |
"""
from lib_common import *
from build_sub import LM, R

T_SUBDROP = 9.6          # sub replaces the sinking ship
SUB_X0, SPEED = -5.0, 2.6
SUB_X_END = SUB_X0 + SPEED * (59.6 - T_SUBDROP)
SUB_Z = [(9.6, -9.5), (18.2, -9.5), (20.0, -16.0), (20.8, -16.0), (22.4, -9.5), (23.0, -9.5), (25.0, -17.0),
         (26.8, -8.4), (34.3, -8.4), (35.6, -14.0), (59.6, -14.0)]


def sub_pos(t):
    return (SUB_X0 + SPEED * max(0.0, t - T_SUBDROP), 0.0, lerp_table(SUB_Z, t))


def key_idx(o, prop, idx, frame, value, interp='BEZIER'):
    bpy.context.preferences.edit.keyframe_new_interpolation_type = interp
    v = list(getattr(o, prop)); v[idx] = value; setattr(o, prop, v)
    o.keyframe_insert(data_path=prop, index=idx, frame=frame)


# ---------------------------------------------------------------- reusable effects
def bubbles(c, origin, f0, n=14, rise=7.0, spread=1.6, tag="B"):
    m = emit("bubble", (0.85, 0.97, 1.0), 2.5)
    for i in range(n):
        dx = ((i * 37) % 11 - 5) / 5.0 * spread; dy = ((i * 53) % 9 - 4) / 4.0 * spread
        s = 0.22 + 0.10 * ((i * 17) % 5)
        fs = f0 + 3 * i; fe = fs + 42
        b = sphere("Bubble_%s%02d" % (tag, i), s, (0, 0, 0), m, c, seg=8, outline=0.0)
        move(b, fs, fe, (origin[0] + dx, origin[1] + dy, origin[2]), (origin[0] + dx * 1.5, origin[1] + dy * 1.5, origin[2] + rise), 'LINEAR')
        show_during(b, fs, fe)


def tracer(c, p0, p1, f, tag):
    d = Vector(p1) - Vector(p0)
    o = box("Tracer_%s" % tag, (2.6, 0.13, 0.13), p0, emit("tracer", (1.0, 0.9, 0.35), 8.0), c, rot=d.to_track_quat('X', 'Z').to_euler(), bevel=0, outline=0)
    move(o, f, f + 7, p0, p1, 'LINEAR'); show_during(o, f, f + 7)
    return o


def explode(c, pos, f, size, tag):
    a = sphere("Boom_Outer_" + tag, 1.0, pos, emit("boom_orange", (1.0, 0.42, 0.06), 6.0), c, seg=14, outline=0)
    b = sphere("Boom_Core_" + tag, 1.0, pos, emit("boom_yellow", (1.0, 0.9, 0.4), 8.0), c, seg=12, outline=0)
    for o, k in ((a, 1.0), (b, 0.6)):
        scale_to(o, f, f + 6, 0.05, size * k); scale_to(o, f + 6, f + 24, size * k, 0.02)
        show_during(o, f, f + 25)
    sp = cyl("Splash_" + tag, 1.4, 8, 'Z', (pos[0], pos[1], 0.0), emit("foam", (0.95, 0.98, 1.0), 2.2), c, r2=0.5, seg=14, outline=0)
    key(sp, "scale", f, (0.2, 0.2, 0.05)); key(sp, "location", f, (pos[0], pos[1], 0.0))
    key(sp, "scale", f + 10, (1, 1, 1)); key(sp, "location", f + 10, (pos[0], pos[1], 4.0))
    key(sp, "scale", f + 34, (1.5, 1.5, 0.05)); key(sp, "location", f + 34, (pos[0], pos[1], 0.3))
    show_during(sp, f, f + 35)
    for k in range(8):
        ang = TAU * k / 8 + 0.3
        v = Vector((math.cos(ang) * (7 + k % 3), math.sin(ang) * (7 + k % 3), 0))
        d = box("Debris_%s_%d" % (tag, k), (0.9, 0.7, 0.5), pos, toon("debris", (0.2, 0.2, 0.22)), c, bevel=0.05, outline=0.03)
        P = Vector(pos)
        key(d, "location", f, P); key(d, "location", f + 12, P + v * 0.5 + Vector((0, 0, 7)))
        key(d, "location", f + 30, P + v + Vector((0, 0, -2.5)))
        rot_to(d, f, f + 30, (0, 0, 0), (k, k * 0.7, 0), 'LINEAR')
        show_during(d, f, f + 31)


def make_torpedo(c, name):
    root = empty(name, c, size=2)
    spindle(name + "_Body", linspace(-3.5, 3.5, 15), lambda x: max(0.03, 0.42 * math.sqrt(max(0.0, 1 - (x / 3.5) ** 6))),
            toon("torpedo", (0.36, 0.40, 0.45)), c, parent=root, n=14, outline=0.04)
    sphere(name + "_Nose", 0.3, (3.25, 0, 0), toon("torpedo_red", (0.85, 0.15, 0.12)), c, root, seg=10, outline=0.03)
    for i, (sy, sz) in enumerate(((1, 0), (-1, 0), (0, 1), (0, -1))):
        box("%s_Fin%d" % (name, i), (0.8, 0.07 if sz == 0 else 0.9, 0.9 if sz == 0 else 0.07), (-3.0, sy * 0.5, sz * 0.5), toon("torpedo", (0.36, 0.40, 0.45)), c, root, bevel=0, outline=0.02)
    wake = box(name + "_Wake", (1.0, 1.0, 0.06), (0, 0, 0), emit("foam", (0.95, 0.98, 1.0), 2.0), c, root, bevel=0, outline=0)
    wake.data.transform(Matrix.Translation((-0.5, 0, 0)))
    return root, wake


def ping(c, center, f, color, tag):
    r = torus("Ping_" + tag, 1.0, 0.035, 'Z', (center[0], center[1], -0.8), emit("ping" + str(color), color, 4.0), c, outline=0.0)
    scale_to(r, f, f + 48, (0.5, 0.5, 2.5), (30, 30, 2.5), 'LINEAR'); show_during(r, f, f + 49)


def sway(o, f0, f1, amp, step=8):
    """Deterministic idle shake/bob around the object's current location."""
    base = Vector(o.location)
    for i, f in enumerate(range(f0, f1, step)):
        key(o, "location", f, base + Vector((0, 0, amp * math.sin(i * 1.7))), 'BEZIER')
    key(o, "location", f1, base, 'BEZIER')


# ---------------------------------------------------------------- the story
def build_story(cfx, clab, cam, S, ship, P0, P1, port_gear, surface=None):
    root, fwd, mid, aft = S["root"], S["fwd"], S["mid"], S["aft"]
    tF, tM, tA = S["tops"]

    # ===== 0-7.6  hook: surface ship, gunboat, two torpedoes =====
    sr = ship["root"]
    key(sr, "location", F(0), (-32, 0, 0), 'LINEAR'); key(sr, "location", F(5.0), (-10, 0, 0), 'BEZIER')
    key(sr, "location", F(8.0), (-6, 0, 0), 'BEZIER'); key(sr, "location", F(9.6), (-5, 0, -16), 'BEZIER')
    key(sr, "rotation_euler", F(0), (0, 0, 0), 'LINEAR'); key(sr, "rotation_euler", F(2.5), (0.025, 0, 0), 'BEZIER')
    key(sr, "rotation_euler", F(5.0), (0, 0, 0), 'BEZIER'); key(sr, "rotation_euler", F(6.4), (0.26, 0, 0), 'BEZIER')
    key(sr, "rotation_euler", F(8.0), (0.30, 0, 0), 'BEZIER'); key(sr, "rotation_euler", F(9.6), (0.75, 0.0, 0.05), 'BEZIER')
    hide_after(sr, F(9.7))
    P0.rotation_euler = (0, 0, math.pi / 2)
    for t, y in ((0, -48), (5, -30), (10.3, -12), (60, -12)):
        key(P0, "location", F(t), (-12 + (6 if t >= 10.3 else 0), y, 0.0), 'BEZIER')
    # tracers (burst 1 while ship is alive, burst 2 at the empty water where it sank)
    for k in range(14):
        t = 1.0 + 0.33 * k; endx = -32 + 4.4 * t + ((k * 7) % 5 - 2) * 2.0
        tracer(cfx, (-12, -48 + 3.6 * t + 6, 2.4),
               (min(endx, -8), -5.5, 5.0 + (k % 3)), F(t), "A%d" % k)
    for k in range(7):
        t = 8.0 + 0.3 * k
        tracer(cfx, (-9, -48 + 3.4 * t + 6 - 5, 2.4), (-6 + k * 0.7, -1.0, 0.0), F(t), "B%d" % k)
        bubbles(cfx, (-6 + k * 0.7, -1.0, -0.2), F(t) + 7, n=1, rise=2, spread=0.1, tag="Splash%d" % k)
    for nm, (sx, sy), (ex, ey), t0, t1, spd in (("Torpedo1", (-11, -36), (-11, -5.0), 2.0, 5.0, 0), ("Torpedo2", (-19, -33), (-18, -5.0), 2.6, 5.6, 0)):
        tp, wk = make_torpedo(cfx, nm)
        tp.rotation_euler = (0, 0, math.pi / 2)
        move(tp, F(t0), F(t1), (sx, sy, -0.9), (ex, ey, -0.9), 'LINEAR'); show_during(tp, F(t0), F(t1))
        scale_to(wk, F(t0), F(t1), (0.1, 1, 1), (min(abs(ey - sy), 24), 1, 1), 'LINEAR')
    explode(cfx, (-10, -5.4, 2.2), F(5.0), 5.5, "1"); explode(cfx, (-18, -5.4, 2.0), F(5.6), 4.5, "2")
    # containers thrown off, flames on the wreck
    for i, ct in enumerate(ship["containers"][:6]):
        p = Vector(ct.location); d = Vector(((((i * 5) % 7) - 3) * 2.0, -9 - i, 0))
        key(ct, "location", F(5.1), p); key(ct, "location", F(5.7), p + d * 0.5 + Vector((0, 0, 11)))
        key(ct, "location", F(6.5), p + d + Vector((0, 0, -3)))
        rot_to(ct, F(5.1), F(6.5), (0, 0, 0), (1.4, 2.0 + i, 0.5), 'LINEAR'); hide_after(ct, F(6.6))
    for i, (fx, fy) in enumerate(((-6, 0), (-14, 1.5), (-20, -1))):
        fl = cyl("Flame%d" % i, 1.6, 4.5, 'Z', (fx, fy, 6.5), emit("flame", (1.0, 0.5, 0.1), 5.0), cfx, sr, r2=0.1, seg=10, outline=0)
        for j, f in enumerate(range(F(5.2), F(9.5), 6)):
            key(fl, "scale", f, (1 + 0.25 * math.sin(j * 2.1 + i), 1 + 0.25 * math.sin(j * 2.1 + i), 0.8 + 0.5 * abs(math.sin(j * 1.3 + i))), 'BEZIER')
        show_during(fl, F(5.2), F(9.6))

    # ===== 7.85-12.7  hull dropped below the waves: ship sinks, sub takes its place =====
    key(root, "scale", 1, (0.001,) * 3, 'CONSTANT'); scale_to(root, F(T_SUBDROP), F(T_SUBDROP) + 14, 0.001, 1.0, 'BACK')
    root.location = (SUB_X0, 0, SUB_Z[0][1])
    key_idx(root, "location", 0, F(T_SUBDROP), SUB_X0, 'LINEAR'); key_idx(root, "location", 0, F(59.6), SUB_X_END, 'LINEAR')
    for t, z in SUB_Z:
        key_idx(root, "location", 2, F(t), z, 'BEZIER')
    bubbles(cfx, (-5, 0, -12), F(T_SUBDROP) - 2, n=18, rise=11, spread=5.0, tag="Drop")
    spin(S["prop"], 0, F(T_SUBDROP), F(59.6), 2.0 * (59.6 - T_SUBDROP))

    # ===== 12.7-17.5 pressure hull cutaway =====
    def lift(tops, t0, t1, up=True):
        for o in tops:
            key_idx(o, "location", 2, F(t0), 0.0 if up else 9.0); key_idx(o, "location", 2, F(t1), 9.0 if up else 0.0)
    key_idx(tF, "location", 2, 1, 0.0, 'CONSTANT'); key_idx(tM, "location", 2, 1, 0.0, 'CONSTANT'); key_idx(tA, "location", 2, 1, 0.0, 'CONSTANT')
    lift([tF, tM, tA], 12.9, 14.2, True)
    pop(S["hoop"], F(14.4), 12, F(17.3))
    arrows = []
    for i, phi_d in enumerate((0, 30, 60, 90, 120, 150, 180)):
        phi = math.radians(phi_d); ar = empty("PressureArrow%d" % i, cfx, (3.3, 0, 0), parent=fwd, rot=(phi - math.pi / 2, 0, 0))
        cyl("Arrow_Shaft%d" % i, 0.13, 1.6, 'Z', (0, 0, 1.0), emit("arrow_blue", (0.25, 0.6, 1.0), 3.0), cfx, ar, seg=8, outline=0)
        cyl("Arrow_Head%d" % i, 0.0, 0.9, 'Z', (0, 0, -0.25), emit("arrow_blue", (0.25, 0.6, 1.0), 3.0), cfx, ar, r2=0.48, seg=8, outline=0)
        t0 = 15.3
        for cyc in range(3):
            f = F(t0 + cyc * 0.75)
            for fr, rr in ((f, 6.4), (f + 10, 3.55), (f + 14, 3.55), (f + 22, 6.4)):
                key(ar, "location", fr, (3.3, rr * math.cos(phi), rr * math.sin(phi)), 'BEZIER')
        show_during(ar, F(15.2), F(17.6)); arrows.append(ar)

    # ===== 17.5-22.1 ballast: flood to sink, blow air to rise =====
    for w in S["water"]:
        key(w, "scale", F(17.6), (1, 0.04, 0.04), 'BEZIER'); key(w, "scale", F(19.4), (1, 1, 1), 'BEZIER')
        key(w, "scale", F(20.3), (1, 1, 1), 'BEZIER'); key(w, "scale", F(21.7), (1, 0.04, 0.04), 'BEZIER')
    bubbles(cfx, (sub_pos(20.5)[0] + 1.5, -2.65, -15), F(20.3), n=16, rise=9, spread=1.0, tag="BlowL")
    bubbles(cfx, (sub_pos(20.5)[0] + 1.5, 2.65, -15), F(20.5), n=16, rise=9, spread=1.0, tag="BlowR")
    lift([tF, tM, tA], 22.4, 23.0, False)

    # ===== 22.7-30.1 periscope + snorkel =====
    per, snk = S["periscope"], S["snorkel"]
    key(per, "location", 1, (1.6, 0, -0.6), 'BEZIER'); key(snk, "location", 1, (-1.3, 0, -0.6), 'BEZIER')
    for o, x, t0, t1 in ((per, 1.6, 26.7, 27.8), (snk, -1.3, 28.2, 29.4)):
        key(o, "location", F(t0), (x, 0, -0.6), 'BEZIER'); key(o, "location", F(t1), (x, 0, 2.7), 'BEZIER')
        key(o, "location", F(34.3), (x, 0, 2.7), 'BEZIER'); key(o, "location", F(34.9), (x, 0, -0.6), 'BEZIER')

    # ===== 30.2-34.4 patrol boats, sonar, diesel exhaust gives us away =====
    P1.location = (50, 3, 0)
    sway(P1, F(28), F(40), 0.25, 12)
    for k, t in enumerate((30.3, 31.1)):
        ping(cfx, (50, 3), F(t), (0.4, 0.8, 1.0), "Blue%d" % k)
    for k, t in enumerate((32.2, 32.9, 33.6)):
        ping(cfx, (50, 3), F(t), (1.0, 0.25, 0.2), "Red%d" % k)
    for k in range(9):
        t = 32.2 + 0.24 * k; sp = sub_pos(t)
        pf = F(t); pm = sphere("Smoke_%d" % k, 0.7, (0, 0, 0), toon("smoke", (0.28, 0.28, 0.3)), cfx, seg=10, outline=0.04)
        move(pm, pf, pf + 38, (sp[0] + 4.6, 0, 0.8), (sp[0] + 4.0, 0.5 * (k % 3 - 1), 7.0), 'BEZIER')
        scale_to(pm, pf, pf + 38, 0.5, 2.3, 'BEZIER'); show_during(pm, pf, pf + 38)
    lift([tM, tA], 32.0, 33.0, True)
    diesel = S["diesel"]; show_during(diesel, F(32.0), F(34.6))
    diesel.location = Vector((-3.9, 0, -1.1)); sway(diesel, F(32.8), F(34.4), 0.05, 2)

    # ===== 34.4-38.9 electric drive + nuclear power =====
    pop(S["motor"], F(34.7), 12); pop(S["batteries"], F(35.1), 12); pop(S["reactor"], F(36.7), 12)
    g = S["glow"]
    for j, f in enumerate(range(F(37.4), F(39.0), 10)):
        key(g, "scale", f, (1.0 + 0.1 * (j % 2), 1.0 + 0.1 * (j % 2), 1.0), 'BEZIER')
    key_idx(tF, "location", 2, F(34.4), 0.0); key_idx(tF, "location", 2, F(35.2), 9.0)
    lift([tM, tA], 38.9, 39.5, False); key_idx(tF, "location", 2, F(38.9), 9.0); key_idx(tF, "location", 2, F(39.5), 0.0)

    # ===== 39.3-51.0  the job: stretch, roller hatch, cradle =====
    key(mid, "scale", 1, (0.001, 1, 1), 'CONSTANT'); scale_to(mid, F(43.7), F(45.2), (0.001, 1, 1), (1, 1, 1))
    key(aft, "location", 1, (0, 0, 0), 'CONSTANT'); move(aft, F(43.7), F(45.2), (0, 0, 0), (-LM, 0, 0))
    hz = R + 0.05; drum_p = (-7.55, 0, hz + 0.4)
    for k in range(8):
        i = 7 - k; sl = S["slats"][i]; p0 = Vector(sl.location)
        key(sl, "location", 1, p0, 'BEZIER'); key(sl, "scale", 1, (1, 1, 1), 'BEZIER')
        a = F(45.5) + 3 * k; b = F(47.7) + 3 * k
        key(sl, "location", a, p0); key(sl, "location", a + 9, drum_p); key(sl, "location", b, drum_p); key(sl, "location", b + 9, p0)
        key(sl, "scale", a, (1, 1, 1)); key(sl, "scale", a + 9, (0.15, 1, 0.15)); key(sl, "scale", b, (0.15, 1, 0.15)); key(sl, "scale", b + 9, (1, 1, 1))
    rot_to(S["drum"], F(45.5), F(46.8), (0, 0, 0), (0, -TAU * 2, 0)); rot_to(S["drum"], F(47.7), F(49.0), (0, -TAU * 2, 0), (0, 0, 0))
    cr = S["crate"]; c0 = Vector(cr.location)
    key(cr, "location", F(46.4), c0); key(cr, "location", F(47.5), Vector((c0.x, 0, hz + 0.5)))
    key(cr, "scale", F(46.4), (1, 1, 1)); key(cr, "scale", F(47.5), (0.2, 0.2, 0.2)); show_during(cr, F(46.4), F(47.55))
    gear, GZ = S["gear"], S["GZ"]; gx = S["GX"]
    key(gear, "location", F(47.6), (gx, 0, GZ - 14)); key(gear, "location", F(49.0), (gx, 0, GZ)); show_during(gear, F(47.5))
    for i, rg in enumerate(S["cradle_rings"]):
        f = F(49.0 + 0.2 * i); key(rg, "scale", 1, (1.7, 1.7, 1.7), 'CONSTANT'); scale_to(rg, f, f + 9, 1.7, 1.0, 'BACK'); show_during(rg, f)
    for fo, sy in ((S["fair_L"], -1), (S["fair_R"], 1)):
        f = F(49.7); key(fo, "location", f, (0, sy * 7.0, S["GZ"]), 'BACK'); key(fo, "location", f + 14, (0, 0, S["GZ"]), 'BACK'); show_during(fo, f, children=False)

    if surface is not None:      # title must not be tinted by the transparent sea: hide the surface for the closing hold
        show_during(surface, 1, F(56.4), children=False)

    # ===== labels (billboards, pop in/out) =====
    def lab(text, parent, loc, t0, t1, size=1.3, col=(1, 1, 1)):
        o = label(text, clab, cam, loc, parent, size, col); pop(o, F(t0), 9, F(t1) if t1 else None); return o
    lab("PRESSURE HULL", fwd, (3.3, 0, 7.8), 14.5, 17.3, 1.5, (1.0, 0.6, 0.2))
    lab("DEEP WATER PRESSURE", fwd, (3.3, 0, 10.6), 15.3, 17.3, 1.1, (0.5, 0.8, 1.0))
    lab("BALLAST TANKS", fwd, (1.5, -5.6, 2.8), 17.8, 21.9, 1.4, (0.5, 0.95, 1.0))
    lab("PERISCOPE", root, (8.9, 0, 11.4), 27.0, 30.0, 1.1)
    lab("SNORKEL", root, (2.4, 0, 10.6), 28.6, 30.0, 1.1)
    lab("DIESEL: NEEDS AIR", aft, (-3.9, 0, 3.0), 32.4, 34.4, 1.1, (1.0, 0.5, 0.45))
    lab("QUIET ELECTRIC DRIVE", aft, (-9.9, 0, 3.4), 34.9, 38.8, 1.1, (0.5, 0.95, 1.0))
    lab("NUCLEAR POWER", aft, (-7.3, 0, 1.8), 36.9, 38.8, 1.1, (0.5, 1.0, 0.75))
    lab("BLOCKED PORT", None, (172, -4, 32), 39.4, 41.3, 6.0, (1.0, 0.85, 0.4))
    lab("HEAVY FREIGHT", None, (178, 4, 19), 39.9, 41.3, 3.6)
    lab("STRETCH THE HULL", root, (-6, -6, -7.5), 43.8, 45.5, 1.5, (1.0, 0.85, 0.4))
    lab("ROLLER HATCH", aft, (-5.2, 0, 8.4), 45.7, 47.6, 1.3, (1.0, 0.65, 0.3))
    lab("CARGO CRADLE", root, (S["GX"], 0, -9.0), 49.0, 51.2, 1.5, (1.0, 0.85, 0.2))
    t = label("NUCLEAR CARGO SUBMARINE", clab, cam, (0, -24, -58), cam, 4.3, (1, 1, 1)); t.constraints.clear()
    t.rotation_euler = (0, 0, 0); pop(t, F(56.6), 14)

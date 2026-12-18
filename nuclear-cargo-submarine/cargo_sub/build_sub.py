"""Procedural nuclear cargo submarine. Local frame: bow = +X, axis of hull = X, deck = +Z, origin on hull axis.
Hull is split in three segments (fwd / mid 'stretch plug' / aft) and each outer segment into top+bottom halves,
so the lid can lift for cutaways and the plug can grow for the stretch."""
from lib_common import *

R = 3.2          # outer hull radius
PH_R = 2.3       # pressure hull radius
LM = 8.0         # length added by the stretch plug


def outer_r(x):
    if x > 10:
        u = (x - 10) / 6.0
        return max(0.02, R * math.sqrt(max(0.0, 1 - u * u)))
    if x >= -6:
        return R
    u = (-6 - x) / 10.0
    return R * (1 - 0.9 * u ** 1.5)


def ph_r(x):
    base = min(PH_R, outer_r(x) - 0.6)
    if x > 9:
        u = (x - 9) / 3.0
        return max(0.02, base * math.sqrt(max(0.0, 1 - u * u)))
    if x < -9:
        u = (-9 - x) / 3.0
        return max(0.02, base * math.sqrt(max(0.0, 1 - u * u)))
    return base


def build_sub(c):
    S = {}
    root = empty("Sub_Root", c, size=6)
    fwd = empty("Sub_Fwd", c, parent=root); mid = empty("Sub_Mid", c, (-2, 0, 0), parent=root); aft = empty("Sub_Aft", c, parent=root)
    S.update(root=root, fwd=fwd, mid=mid, aft=aft)
    top_m = toon("sub_hull_top", (0.22, 0.42, 0.62)); bot_m = toon("sub_hull_belly", (0.14, 0.27, 0.45))
    steel = toon("steel_ph", (0.66, 0.70, 0.76)); orange = toon("rib_orange", (0.95, 0.58, 0.16))
    dark = toon("dark_metal", (0.25, 0.27, 0.31)); brass = toon("brass", (0.88, 0.66, 0.22))
    const = lambda x: R

    # ---- outer hull halves
    segs = (("Fwd", fwd, linspace(-2, 16, 37), outer_r, (0, 0, 0)),
            ("Mid", mid, linspace(-LM, 0, 5), const, (0, 0, 0)),
            ("Aft", aft, linspace(-16, -2, 29), outer_r, (0, 0, 0)))
    S["tops"] = []
    for nm, grp, xs, rf, loc in segs:
        S["tops"].append(shell("OuterHull_%s_Top" % nm, xs, rf, 0, math.pi, 0.22, top_m, c, parent=grp))
        shell("OuterHull_%s_Bottom" % nm, xs, rf, math.pi, TAU, 0.22, bot_m, c, parent=grp)
    top_f, top_m_obj, top_a = S["tops"]

    # ---- pressure hull (bottom half tray + ribs) -> the 'thick' inner hull
    shell("PressureHull_Fwd", linspace(-2, 12, 29), ph_r, math.pi, TAU, 0.2, steel, c, parent=fwd, outline=0.05)
    shell("PressureHull_Mid", linspace(-LM, 0, 5), lambda x: PH_R, math.pi, TAU, 0.2, steel, c, parent=mid, outline=0.05)
    shell("PressureHull_Aft", linspace(-12, -2, 21), ph_r, math.pi, TAU, 0.2, steel, c, parent=aft, outline=0.05)
    for x in (-1, 1, 5.5, 7.5):
        torus("Rib_F%+.0f" % x, ph_r(x) + 0.02, 0.11, 'X', (x, 0, 0), orange, c, fwd, nR=36, nr=8, outline=0.03)
    for x in (-4, -6, -8, -10):
        torus("Rib_A%+.0f" % x, ph_r(x) + 0.02, 0.11, 'X', (x, 0, 0), orange, c, aft, nR=36, nr=8, outline=0.03)
    S["hoop"] = shell("PressureHull_SectionHoop", [3.0, 3.7], lambda x: PH_R + 0.04, 0, TAU, 0.36, toon("hoop", (1.0, 0.45, 0.1)), c, parent=fwd, n=40, outline=0.05)

    # ---- ballast tanks (saddle tanks) + water fill
    tank_m = toon("tank", (0.36, 0.78, 0.88)); water_m = toon("ballast_water", (0.08, 0.40, 0.95))
    trf = lambda x: max(0.03, 0.40 * math.sqrt(max(0.0, 1 - ((x - 1.5) / 7.5) ** 6)))
    xs = linspace(-6, 9, 31); S["water"] = []; S["tanks"] = []
    for side, sy in (("L", -1), ("R", 1)):
        loc = (0, sy * 2.65, -0.55)
        S["tanks"].append(spindle("BallastTank_" + side, xs, trf, tank_m, c, loc=loc, parent=fwd, n=16, outline=0.04))
        w = spindle("BallastWater_" + side, xs, lambda x: trf(x) * 0.86, water_m, c, loc=loc, parent=fwd, n=16, outline=0)
        w.scale = (1, 0.04, 0.04); S["water"].append(w)

    # ---- sail, periscope, snorkel (children of the top shell so they lift with the lid)
    sail = box("Sail", (7, 1.5, 3.2), (5.5, 0, 4.2), top_m, c, top_f, bevel=0.55, outline=0.07, smooth=True)
    sail_trim = box("Sail_Window", (2.2, 1.56, 0.45), (7.2, 0, 4.9), toon("glass", (0.15, 0.3, 0.4), 0.6, 0.9), c, top_f, bevel=0.1, outline=0.0)
    per = cyl("Periscope", 0.17, 4.2, 'Z', (1.6, 0, -0.6), steel, c, sail, seg=12, outline=0.04)
    box("Periscope_Head", (0.6, 0.36, 0.46), (0.12, 0, 2.2), steel, c, per, bevel=0.05, outline=0.03)
    box("Periscope_Lens", (0.08, 0.28, 0.26), (0.45, 0, 2.2), emit("lens", (0.4, 0.9, 1.0), 3.0), c, per, bevel=0, outline=0)
    snk = cyl("Snorkel", 0.22, 4.2, 'Z', (-1.3, 0, -0.6), toon("snorkel", (0.88, 0.78, 0.25)), c, sail, seg=12, outline=0.04)
    cyl("Snorkel_Elbow", 0.25, 0.9, 'X', (0.3, 0, 2.2), toon("snorkel", (0.88, 0.78, 0.25)), c, snk, seg=12, outline=0.04)
    sphere("Snorkel_Float", 0.3, (0.75, 0, 2.2), toon("float_red", (0.9, 0.2, 0.15)), c, snk, seg=10, outline=0.04)
    S.update(sail=sail, periscope=per, snorkel=snk)

    # ---- bow dive planes, stern rudders, propeller
    for sy in (-1, 1):
        box("DivePlane_%s" % ("L" if sy < 0 else "R"), (1.7, 2.4, 0.16), (11.4, sy * 3.7, 0.3), top_m, c, fwd, bevel=0.06, outline=0.04, rot=(0, 0, sy * 0.35))
    for i, (y, z, rot) in enumerate(((0, 1.75, (0, 0, 0)), (0, -1.75, (0, 0, 0)), (1.75, 0, (0, 0, 0)), (-1.75, 0, (0, 0, 0)))):
        sz = (2.4, 0.16, 2.6) if y == 0 else (2.4, 2.6, 0.16)
        box("Rudder_%d" % i, sz, (-14.4, y, z), top_m, c, aft, bevel=0.06, outline=0.04)
    cyl("Stern_Cone", 0.45, 1.0, 'X', (-16.4, 0, 0), dark, c, aft, r2=0.2, seg=16, outline=0.04, smooth=True)
    prop = empty("Propeller", c, (-17.0, 0, 0), parent=aft)
    cyl("Prop_Hub", 0.4, 0.9, 'X', (0, 0, 0), brass, c, prop, seg=14, r2=0.22, outline=0.04)
    bm = bmesh.new()
    for k in range(5):
        ret = bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=1.0)
        M = Matrix.Rotation(TAU * k / 5, 4, 'X') @ Matrix.Translation((0, 0, 1.55)) @ Matrix.Rotation(math.radians(32), 4, 'Z') @ Matrix.Diagonal((0.16, 0.55, 1.35, 1))
        bmesh.ops.transform(bm, matrix=M, verts=ret["verts"])
    from lib_common import _finish
    _finish("Prop_Blades", bm, brass, c, (0, 0, 0), prop, (0, 0, 0), True, 0.04, 0.0)
    S["prop"] = prop

    # ---- interior machinery (hidden until their story beat)
    red = toon("diesel_red", (0.86, 0.22, 0.18))
    diesel = empty("Diesel_Engine", c, (-3.9, 0, -1.1), parent=aft, size=2)
    box("Diesel_Block", (3.8, 2.0, 1.1), (0, 0, -0.35), red, c, diesel, bevel=0.1)
    for i, dx in enumerate((-1.4, -0.47, 0.47, 1.4)):
        cyl("Diesel_Cyl%d" % i, 0.42, 1.0, 'Z', (dx, 0, 0.7), red, c, diesel, seg=14, outline=0.04)
        cyl("Diesel_Cap%d" % i, 0.46, 0.18, 'Z', (dx, 0, 1.25), dark, c, diesel, seg=14, outline=0.03)
    cyl("Diesel_Exhaust", 0.26, 2.2, 'Z', (-1.9, 0.7, 1.2), dark, c, diesel, seg=10, outline=0.04)
    S["diesel"] = diesel

    motor = empty("Electric_Motor", c, (-9.9, 0, -0.9), parent=aft, size=2)
    blue = toon("motor_blue", (0.2, 0.46, 0.88))
    cyl("Motor_Body", 0.8, 1.8, 'X', (0, 0, 0), blue, c, motor, seg=24, outline=0.05)
    for i, dx in enumerate((-0.6, 0, 0.6)):
        torus("Motor_Coil%d" % i, 0.84, 0.1, 'X', (dx, 0, 0), emit("coil_cyan", (0.3, 0.95, 1.0), 4.0), c, motor, outline=0.0)
    cyl("Motor_Shaft", 0.28, 5.6, 'X', (-3.6, 0, 0), dark, c, motor, seg=12, outline=0.04)
    S["motor"] = motor

    bats = empty("Battery_Bank", c, (3.25, 0, -1.7), parent=fwd, size=2)
    for i, (dx, dy) in enumerate(((-1.7, -1.0), (-1.7, 1.0), (1.7, -1.0), (1.7, 1.0))):
        box("Battery%d" % i, (2.8, 1.6, 1.0), (dx, dy, 0), toon("battery", (0.95, 0.80, 0.18)), c, bats, bevel=0.1)
        box("BatteryStrip%d" % i, (2.2, 0.5, 0.08), (dx, dy, 0.52), emit("coil_cyan", (0.3, 0.95, 1.0), 4.0), c, bats, bevel=0, outline=0)
    S["batteries"] = bats

    reactor = empty("Nuclear_Reactor", c, (-7.3, 0, -0.8), parent=aft, size=2)
    cyl("Reactor_Vessel", 0.95, 2.4, 'Z', (0, 0, 0), toon("reactor_gray", (0.55, 0.66, 0.62)), c, reactor, seg=24, outline=0.05)
    sphere("Reactor_Dome", 0.95, (0, 0, 1.2), toon("reactor_gray", (0.55, 0.66, 0.62)), c, reactor, scale=(1, 1, 0.5), seg=20, outline=0.05)
    S["glow"] = cyl("Reactor_GlowBand", 1.0, 0.55, 'Z', (0, 0, 0.1), emit("reactor_glow", (0.35, 1.0, 0.7), 5.0), c, reactor, seg=24, outline=0.0)
    cyl("Reactor_Pipe", 0.2, 2.6, 'X', (-1.6, 0, -0.5), dark, c, reactor, seg=10, outline=0.03)
    S["reactor"] = reactor

    # ---- roller hatch (children of the aft top shell): coaming, dark opening, 8 slats, drum, crate
    hz = R + 0.05
    for nm, sz, p in (("F", (0.3, 2.3, 0.45), (-3.2, 0, hz + 0.1)), ("B", (0.3, 2.3, 0.45), (-7.2, 0, hz + 0.1)),
                      ("L", (4.3, 0.3, 0.45), (-5.2, -1.1, hz + 0.1)), ("R", (4.3, 0.3, 0.45), (-5.2, 1.1, hz + 0.1))):
        box("HatchCoaming_" + nm, sz, p, dark, c, top_a, bevel=0.06, outline=0.03)
    box("HatchOpening", (3.9, 1.9, 0.05), (-5.2, 0, hz + 0.02), toon("pit", (0.03, 0.04, 0.06), 0.9, 1.0), c, top_a, bevel=0, outline=0)
    S["slats"] = [box("HatchSlat_%d" % i, (0.46, 1.9, 0.1), (-3.45 - 0.5 * i, 0, hz + 0.22), toon("hatch_orange", (0.95, 0.48, 0.14)), c, top_a, bevel=0.03, outline=0.03) for i in range(8)]
    S["drum"] = cyl("HatchDrum", 0.32, 1.95, 'Y', (-7.55, 0, hz + 0.4), steel, c, top_a, seg=14, outline=0.04)
    S["crate"] = box("HatchCrate", (1.5, 1.5, 1.5), (-5.2, 0, hz + 6), toon("crate", (0.85, 0.55, 0.25)), c, top_a, bevel=0.1)
    S["hatch_world_local"] = (-5.2, 0, hz)

    # ---- cargo gear, cradle rings and streamlined fairing (under the belly, spans the stretched hull)
    GZ, GX = -4.65, -4.5
    gear = empty("Gear", c, (GX, 0, GZ), parent=root, size=2); ym = toon("gear_yellow", (0.95, 0.78, 0.15))
    cyl("Gear_Body", 1.0, 11.5, 'X', (0, 0, 0), ym, c, gear, seg=24, outline=0.06)
    for dx in (-5.6, 5.6):
        cyl("Gear_EndCap", 1.18, 0.6, 'X', (dx, 0, 0), dark, c, gear, seg=24, outline=0.05)
    for dx in (-3.5, 0, 3.5):
        torus("Gear_Ring", 1.02, 0.2, 'X', (dx, 0, 0), dark, c, gear, outline=0.03)
    S["gear"] = gear
    rings = []
    for i, x in enumerate((-10.5, -4.5, 1.5)):
        rg = empty("CradleRing%d" % i, c, (x, 0, GZ), parent=root, size=1)
        torus("Cradle_Strap%d" % i, 1.55, 0.17, 'X', (0, 0, 0), orange, c, rg, outline=0.04)
        for sy in (-1, 1):
            box("Cradle_Strut%d%d" % (i, sy), (0.4, 0.32, 1.15), (0, sy * 1.05, 1.25), orange, c, rg, bevel=0.05, outline=0.03)
        rings.append(rg)
    S["cradle_rings"] = rings
    prf = lambda x: max(0.03, 1.72 * math.sqrt(max(0.0, 1 - ((x - GX) / 10.0) ** 4)))
    xs = linspace(GX - 10, GX + 10, 41)
    S["fair_L"] = shell("Fairing_L", xs, prf, math.pi / 2, 3 * math.pi / 2, 0.14, top_m, c, loc=(0, 0, GZ), parent=root, aspect=0.82, outline=0.06)
    S["fair_R"] = shell("Fairing_R", xs, prf, -math.pi / 2, math.pi / 2, 0.14, top_m, c, loc=(0, 0, GZ), parent=root, aspect=0.82, outline=0.06)
    S["GZ"], S["GX"] = GZ, GX
    return S

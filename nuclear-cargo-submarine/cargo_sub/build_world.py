"""Environment, lighting, surface cargo ship, patrol boats, blockade and port. All procedural."""
import random
from lib_common import *


def build_world(cenv, cam):
    scene = bpy.context.scene
    w = bpy.data.worlds.get(PREFIX + "World") or bpy.data.worlds.new(PREFIX + "World")
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = (0.72, 0.85, 0.93, 1); bg.inputs[1].default_value = 1.0
    scene.world = w

    # --- water volume: open-topped box with depth gradient (walls + seabed), plus transparent animated surface
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.transform(bm, matrix=Matrix.Diagonal((900, 700, 90, 1)), verts=bm.verts)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.normal.z > 0.5], context='FACES')
    box_o = _finish_plain("WaterVolume", bm, depth_gradient_mat(z_bot=-60), cenv, (0, 0, -45))
    # sea surface (Wave modifier driven by frame number -> deterministic)
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=150, y_segments=150, size=300)
    surf = _finish_plain("SeaSurface", bm, water_surface_mat(), cenv, (60, 0, 0))
    wv = surf.modifiers.new("Waves", 'WAVE'); wv.height = 0.18; wv.width = 4.0; wv.narrowness = 3.0
    wv.speed = 0.0; wv.start_position_x = 0; wv.use_normal = False
    key(wv, "time_offset", 1, 0.0, 'LINEAR'); key(wv, "time_offset", 1800, 60.0, 'LINEAR')
    # seabed floor + rocks (fixed seed)
    seabed = box("Seabed", (900, 700, 2), (0, 0, -52), toon("seabed", (0.10, 0.24, 0.30)), cenv, bevel=0, outline=0)
    rng = random.Random(7)
    rock_m = toon("rock", (0.16, 0.30, 0.36))
    for i in range(46):
        x = -60 + 11 * i + rng.uniform(-4, 4); y = rng.choice((-1, 1)) * rng.uniform(14, 90)
        s = rng.uniform(3, 8)
        sphere("Rock%02d" % i, 1.0, (x, y, -50.5), rock_m, cenv, scale=(s, s * rng.uniform(0.7, 1.2), s * 0.6), seg=12, outline=0.1)

    # --- lights: key (warm, shadows), fill (cool), rim
    def sun(name, energy, rot, col, shadow=True):
        ld = bpy.data.lights.new(PREFIX + name, 'SUN'); ld.energy = energy; ld.color = col; ld.angle = math.radians(8)
        try:
            ld.use_shadow = shadow; ld.use_contact_shadow = shadow
        except Exception:
            pass
        return add(name, ld, cenv, (0, 0, 60), rot=rot)
    sun("Key_Sun", 2.6, (math.radians(52), math.radians(8), math.radians(-38)), (1.0, 0.96, 0.88))
    sun("Fill_Sun", 0.7, (math.radians(70), 0, math.radians(140)), (0.7, 0.85, 1.0), False)
    sun("Rim_Sun", 1.2, (math.radians(120), 0, math.radians(200)), (0.8, 0.95, 1.0), False)
    return surf


def _finish_plain(name, bm, mat, c, loc):
    me = bpy.data.meshes.new(PREFIX + name); bm.to_mesh(me); bm.free(); me.materials.append(mat)
    return add(name, me, c, loc)


def hull_loft(name, L, W, depth, free, mat, c, parent=None, loc=(0, 0, 0), n_st=30, bow_start=0.72):
    """Ship hull from cross-section rings along X (bow at +X). Ring = deck-left, down, keel, up, deck-right."""
    rings = []
    for k in range(n_st):
        u = k / (n_st - 1)
        x = -L / 2 + L * u
        if u > bow_start:
            t = (u - bow_start) / (1 - bow_start); wf = max(0.03, 1 - t ** 1.6)
        else:
            wf = 1.0 - 0.06 * (1 - u / bow_start) ** 2
        hw = W / 2 * wf; fz = free * (1 + 0.45 * max(0, u - 0.6) ** 2 * 2.5); dd = depth * (0.35 + 0.65 * min(1, wf * 1.6))
        rings.append([Vector((x, -hw, fz)), Vector((x, -hw, 0)), Vector((x, -hw * 0.82, -dd * 0.75)), Vector((x, -hw * 0.45, -dd)),
                      Vector((x, hw * 0.45, -dd)), Vector((x, hw * 0.82, -dd * 0.75)), Vector((x, hw, 0)), Vector((x, hw, fz))])
    return loft(name, rings, True, mat, c, caps=True, loc=loc, parent=parent, outline=0.09, smooth=False)


def build_ship(c):
    root = empty("CargoShip", c, size=4)
    hull = hull_loft("Ship_Hull", 46, 10.5, 3.6, 4.2, toon("ship_hull", (0.62, 0.16, 0.13)), c, root)
    box("Ship_BoottopStripe", (43, 10.9, 0.5), (-1, 0, 0.1), toon("stripe", (0.9, 0.9, 0.88)), c, root, bevel=0.02, outline=0.02)
    box("Ship_DeckHouse", (9, 8, 7), (-15, 0, 7.6), toon("house", (0.93, 0.93, 0.9)), c, root, bevel=0.3)
    box("Ship_Bridge", (4, 9, 2.2), (-13, 0, 11.7), toon("bridge", (0.93, 0.93, 0.9)), c, root, bevel=0.2)
    box("Ship_BridgeWindows", (0.3, 8.4, 1.0), (-11, 0, 11.8), toon("glass", (0.15, 0.3, 0.4), 0.6, 0.9), c, root, bevel=0.0, outline=0.0)
    cyl("Ship_Funnel", 1.5, 5.5, 'Z', (-17, 0, 12), toon("funnel", (0.85, 0.25, 0.15)), c, root, seg=20, outline=0.07)
    cyl("Ship_FunnelBand", 1.55, 1.2, 'Z', (-17, 0, 13.3), toon("funnelband", (0.12, 0.12, 0.14)), c, root, seg=20, outline=0.0)
    cyl("Ship_Mast", 0.22, 8, 'Z', (-12, 0, 17), toon("mast", (0.7, 0.72, 0.75)), c, root, seg=8, outline=0.04)
    cols = [(0.95, 0.55, 0.12), (0.2, 0.5, 0.85), (0.2, 0.7, 0.4), (0.85, 0.2, 0.2)]
    containers = []
    for i, x in enumerate((-4, 3, 10, 17)):
        for j, y in enumerate((-2.6, 2.6)):
            m = toon("cont%d" % ((i + j) % 4), cols[(i + j) % 4])
            containers.append(box("Container_%d_%d" % (i, j), (6, 2.4, 2.6), (x, y, 5.5), m, c, root, bevel=0.08))
    for i, x in enumerate((-4, 3)):
        containers.append(box("Container_top%d" % i, (6, 2.4, 2.6), (x, 0, 8.2), toon("cont%d" % ((i + 2) % 4), cols[(i + 2) % 4]), c, root, bevel=0.08))
    for x in (-9, 20):
        cyl("Ship_Bollard%d" % x, 0.4, 1.2, 'Z', (x, 0, 4.8), toon("steel", (0.55, 0.58, 0.62)), c, root, seg=10, outline=0.03)
    return {"root": root, "hull": hull, "containers": containers}


def build_patrol_boat(name, c, loc=(0, 0, 0), rot=(0, 0, 0)):
    root = empty(name, c, loc, rot=rot, size=3)
    hull_loft(name + "_Hull", 16, 4.4, 1.5, 1.9, toon("patrol_hull", (0.42, 0.50, 0.50)), c, root, bow_start=0.6)
    box(name + "_Cabin", (4.5, 3.0, 2.0), (-2.2, 0, 2.9), toon("patrol_cabin", (0.75, 0.78, 0.78)), c, root, bevel=0.25)
    box(name + "_CabinGlass", (0.2, 2.6, 0.7), (0.05, 0, 3.2), toon("glass", (0.15, 0.3, 0.4), 0.6, 0.9), c, root, bevel=0, outline=0)
    sphere(name + "_Turret", 0.8, (4.6, 0, 2.2), toon("patrol_gun", (0.3, 0.33, 0.35)), c, root, scale=(1, 1, 0.8), seg=12)
    cyl(name + "_Barrel", 0.13, 3.0, 'X', (6.0, 0, 2.35), toon("patrol_gun", (0.3, 0.33, 0.35)), c, root, seg=8, outline=0.03)
    cyl(name + "_Mast", 0.12, 4.0, 'Z', (-2.5, 0, 6.0), toon("mast", (0.7, 0.72, 0.75)), c, root, seg=6, outline=0.03)
    return root


def build_port(c):
    sand = toon("quay", (0.78, 0.70, 0.52)); conc = toon("concrete", (0.62, 0.64, 0.66))
    box("Port_Land", (80, 300, 56), (220, 0, -25), sand, c, bevel=0.0, outline=0.12)
    box("Port_Quay", (6, 120, 2.5), (178, 0, 3.5), conc, c, bevel=0.1, outline=0.08)
    for i, (y, col) in enumerate(((-30, (0.7, 0.3, 0.25)), (34, (0.3, 0.5, 0.72)))):
        box("Warehouse%d" % i, (16, 24, 9), (205, y, 8), toon("wh%d" % i, col), c, bevel=0.2)
    for i, y in enumerate((-14, 16)):
        crane = empty("Crane%d" % i, c, (186, y, 3.5), size=5)
        cm = toon("crane", (0.95, 0.72, 0.15))
        for dx in (-3, 3):
            for dy in (-3, 3):
                box("Crane%d_Leg" % i, (0.9, 0.9, 22), (dx, dy, 11), cm, c, crane, bevel=0.05, outline=0.05)
        box("Crane%d_Top" % i, (9, 9, 1.8), (0, 0, 22), cm, c, crane, bevel=0.1)
        box("Crane%d_Boom" % i, (24, 1.6, 1.6), (-9, 0, 24), cm, c, crane, bevel=0.1)
        cyl("Crane%d_Cable" % i, 0.08, 8, 'Z', (-18, 0, 19.5), toon("cable", (0.1, 0.1, 0.1)), c, crane, seg=6, outline=0)
    crate_cols = [(0.85, 0.35, 0.2), (0.25, 0.55, 0.8), (0.3, 0.7, 0.45), (0.9, 0.75, 0.2)]
    for i in range(8):
        box("QuayCrate%d" % i, (4, 4, 4), (192 + (i % 4) * 4.4, -46 + (i // 4) * 4.4 * -1 - 6, 6.5), toon("qc%d" % (i % 4), crate_cols[i % 4]), c, bevel=0.1)
    gear = empty("HeavyFreight_Quay", c, (183, 0, 6.2), size=3)
    ym = toon("gear_yellow", (0.95, 0.78, 0.15))
    cyl("QuayGear_Body", 1.5, 9, 'Y', (0, 0, 0), ym, c, gear, seg=24, outline=0.07)
    for yy in (-3.5, 0, 3.5):
        torus("QuayGear_Ring", 1.55, 0.25, 'Y', (0, yy, 0), toon("gear_dark", (0.25, 0.27, 0.3)), c, gear)
    box("QuayGear_Base", (4.2, 10.5, 0.8), (0, 0, -1.7), toon("gear_dark", (0.25, 0.27, 0.3)), c, gear)
    return gear


def build_blockade(c):
    boats = []
    for i, y in enumerate((-36, -12, 12, 36)):
        boats.append(build_patrol_boat("Blockade%d" % i, c, (160, y, 0), (0, 0, math.pi)))
    red = toon("buoy", (0.9, 0.2, 0.15)); wht = toon("buoywhite", (0.95, 0.95, 0.95))
    for i in range(22):
        y = -46 + i * 4.4
        sphere("BlockadeBuoy%02d" % i, 0.75, (160, y, 0.3), red if i % 2 == 0 else wht, c, seg=10, outline=0.05)
    box("BlockadeNet", (0.25, 96, 6), (160, 0, -3.2), toon("net", (0.12, 0.2, 0.26), 0.7, 0.9), c, bevel=0, outline=0.06)
    return boats

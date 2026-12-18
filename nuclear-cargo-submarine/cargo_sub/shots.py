"""Camera shot plan. Each shot is data: frames, archetype, attention target, camera+target path (rig-relative), lens, easing, cut.
The rig empty follows the submarine's X, so offsets are relative to the sub; early shots use W() = world coordinates."""
from lib_common import *
from story import SUB_X0, SPEED, T_SUBDROP


def rig_x(t):
    return SUB_X0 + SPEED * max(0.0, t - T_SUBDROP)


def W(t, x, y, z):
    """World position -> rig-relative at time t."""
    return (x - rig_x(t), y, z)


# (id, t0, t1, archetype, attention target, cam0, tgt0, cam1, tgt1, lens0, lens1, ease, cut, reason)
SHOTS = [
    ("S01", 0.0, 2.6, "ESTABLISHING_WIDE", "cargo ship + torpedo-patrolled sea", W(0, 30, -26, 6), W(0, -26, 0, 4), W(2.6, 24, -22, 5), W(2.6, -18, 0, 4), 24, 26, 'BEZIER', True, "show the ship and the threat"),
    ("S02", 2.6, 5.0, "FOLLOW_TRACK", "torpedo running at the hull", W(2.6, -4, -45, 2), W(2.6, -10, -20, 0), W(5.0, -4, -14, 1.5), W(5.0, -10, 0, 2), 28, 35, 'LINEAR', True, "follow the torpedo to impact"),
    ("S03", 5.0, 7.6, "BEAT_PUSH_IN", "explosion tearing the hull", W(5.0, 6, -16, 5), W(5.0, -12, -4, 3), W(7.6, 0, -14, 7), W(7.6, -10, -3, 4), 40, 35, 'BEZIER', True, "show guns and torpedoes tearing through"),
    ("S04a", 7.85, 10.3, "ARC_PARALLAX", "ship sinking below the waves", W(7.85, 20, -28, 9), W(7.85, -5, 0, -3), W(10.3, 24, -24, 10), W(10.3, -5, 0, -5), 28, 28, 'BEZIER', True, "hull drops out of sight"),
    ("S04b", 10.3, 12.7, "LOW_OR_EYE_LEVEL_ACTION", "sub hidden under the gunboat", (22, -20, -10), (-2, 0, -6), (18, -17, -9), (-2, 0, -6), 24, 24, 'BEZIER', True, "gunners cannot see the hull"),
    ("S05a", 12.7, 15.0, "CUTAWAY_OR_SECTION_VIEW", "lid lifts: inner pressure hull", (-8, -20, 16), (-2, 0, -9), (10, -22, 18), (2, 0, -9), 24, 24, 'BEZIER', True, "reveal the hull-in-hull structure"),
    ("S05b", 15.0, 17.5, "DETAIL_INSERT", "thick hoop + inward pressure arrows", (16, -14, -3), (3, 0, -9.5), (14, -10, -4.5), (3, 0, -9.5), 35, 40, 'BEZIER', True, "water crushes the outside, not us"),
    ("S06a", 17.5, 19.8, "CUTAWAY_OR_SECTION_VIEW", "ballast tanks flooding, sub sinking", (-4, -24, 4), (0, 0, -9.5), (-4, -24, 0), (0, 0, -14), 28, 28, 'LINEAR', False, "tanks fill with water"),
    ("S06b", 19.8, 22.67, "FOLLOW_TRACK", "air blown out, sub rising", (-4, -24, 0), (0, 0, -14), (-4, -22, 2), (0, 0, -10), 28, 28, 'LINEAR', True, "blow air to rise"),
    ("S07a", 22.67, 25.2, "AXIAL_OR_FRONTAL_REVEAL", "blind bow in the dark deep", (26, -10, -12), (4, 0, -12), (20, -6, -14), (6, 0, -15), 35, 45, 'BEZIER', True, "underwater we are blind"),
    ("S07b", 25.2, 27.0, "LOW_OR_EYE_LEVEL_ACTION", "sail climbing to periscope depth", (-4, -18, -10), (6, 0, -10), (0, -16, -8), (6, 0, -6), 30, 30, 'BEZIER', True, "rise toward the surface"),
    ("S07c", 27.0, 30.1, "DETAIL_INSERT", "periscope then snorkel rising", (14, -9, -3), (6, 0, -3), (12, -7, -2), (5, 0, -3), 40, 45, 'BEZIER', True, "show the two masts"),
    ("S08", 30.2, 32.0, "LOW_OR_EYE_LEVEL_ACTION", "sail slipping under a patrol boat", (-14, -14, -12), (0, 0, -4), (-4, -12, -11), (2, 0, -3), 24, 24, 'BEZIER', True, "sneak past patrols"),
    ("S09", 32.0, 34.4, "CUTAWAY_OR_SECTION_VIEW", "diesel + exhaust + red sonar rings", (-14, -15, 6), (-6, 0, -8), (-12, -11, 4), (-6, 0, -8.5), 35, 35, 'BEZIER', True, "diesel gives us away"),
    ("S10", 34.4, 36.6, "ARC_PARALLAX", "electric motor + batteries", (-24, -10, 2), (-9, 0, -10), (-22, -14, 4), (-8, 0, -13), 35, 35, 'BEZIER', True, "quiet electric drive"),
    ("S11", 36.6, 39.3, "DETAIL_INSERT", "glowing reactor, spinning propeller", (-18, -6, -3), (-6, 0, -13), (-14, -9, 0), (-6, 0, -14), 40, 35, 'BEZIER', True, "nuclear power for long range"),
    ("S12a", 39.3, 41.3, "ESTABLISHING_WIDE", "blockaded port + heavy freight", W(39.3, 120, -55, 28), W(39.3, 172, 0, 5), W(41.3, 134, -45, 20), W(41.3, 176, 0, 6), 24, 30, 'BEZIER', True, "the real job: a blocked port"),
    ("S12b", 41.3, 43.7, "SYSTEM_WIDEN", "sub ready, hull closed", (-10, -24, -8), (0, 0, -13), (-4, -26, -9), (-2, 0, -13), 28, 28, 'BEZIER', True, "re-establish the sub"),
    ("S13", 43.7, 45.4, "ARC_PARALLAX", "stern sliding back, plug growing", (-2, -30, -6), (-8, 0, -14), (-12, -28, -8), (-10, 0, -14), 28, 28, 'BEZIER', True, "stretch the hull"),
    ("S14", 45.4, 47.6, "DETAIL_INSERT", "roller hatch rolling open", (-8, -11, -6), (-13, 0, -10.5), (-10, -9, -7), (-13, 0, -10.5), 40, 40, 'BEZIER', True, "open the roller hatch"),
    ("S15", 47.6, 51.5, "ARC_PARALLAX", "gear rising into cradle, fairing closing", (-20, -14, -22), (-4.5, 0, -17.5), (6, -16, -21), (-4.5, 0, -18), 28, 28, 'BEZIER', True, "lock gear under the belly"),
    ("S16", 51.5, 55.5, "HERO_OR_RESULT", "finished cargo sub cruising", (24, -22, -9), (-4, 0, -15), (-18, -26, -6), (-4, 0, -15), 28, 28, 'BEZIER', True, "result: arc around the finished boat"),
    ("S17", 55.5, 59.6, "SYSTEM_WIDEN", "whole sub + title", (-26, -30, -4), (-4, 0, -15), (-32, -38, 5), (-4, 0, -14), 24, 24, 'BEZIER', True, "recap payoff / DIAGRAM_HOLD for the title"),
]


def build_camera(c, rig, cam, tgt):
    key(rig, "location", 1, (SUB_X0, 0, 0), 'LINEAR'); key(rig, "location", F(T_SUBDROP), (SUB_X0, 0, 0), 'LINEAR')
    key(rig, "location", F(59.6), (rig_x(59.6), 0, 0), 'LINEAR')
    for i, (sid, t0, t1, arch, focus, p0, q0, p1, q1, l0, l1, ease, cut, why) in enumerate(SHOTS):
        f0, f1 = F(t0), F(t1)
        # Working-copy fix (approved by cro 2026-12-18): a cut shot must end
        # one frame before the next shot starts. Keying the end pose on the
        # same frame as the next start pose lets Blender overwrite it, which
        # made the camera drift toward the next shot during the current one.
        # For gaps between shots, hold the end pose until the frame before
        # the next shot so the cut stays a cut.
        next_f0 = F(SHOTS[i + 1][1]) if i + 1 < len(SHOTS) else None
        end_frame = f1
        hold_frame = None
        if cut and next_f0 is not None:
            if next_f0 <= f1:
                end_frame = max(f0, next_f0 - 1)
            elif next_f0 - 1 > f1:
                hold_frame = next_f0 - 1
        end = 'CONSTANT' if cut else ease
        key(cam, "location", f0, p0, ease); key(cam, "location", end_frame, p1, end)
        key(tgt, "location", f0, q0, ease); key(tgt, "location", end_frame, q1, end)
        key(cam.data, "lens", f0, l0, ease); key(cam.data, "lens", end_frame, l1, end)
        if hold_frame is not None:
            key(cam, "location", hold_frame, p1, 'CONSTANT')
            key(tgt, "location", hold_frame, q1, 'CONSTANT')
            key(cam.data, "lens", hold_frame, l1, 'CONSTANT')

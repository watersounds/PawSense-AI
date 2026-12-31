#!/usr/bin/env python3
"""Parametric pure-ABS 3D enclosure generator for PawSense AI (W1-H).

Uses CadQuery 2.8.0 to produce:
  - pawsense_w1h_body.stl / .step         (STL oriented flat on X=0 backplane)
  - pawsense_w1h_top_lid.stl / .step      (STL oriented top-face-down, zero supports)
  - pawsense_w1h_radome_1mm.stl / .step   (23.2 x 23.2 x 1.00 mm flat pure ABS plate)
  - pawsense_w1h_assembly.step            (full assembly with colored dummy electronics)
  - renders/*.png                         (multi-angle verification renders)
  - enclosure_report.json                 (trimesh watertight/volume/bbox verification)

Locked W1-H coordinate system (right-handed, mm):
  +X = Right (into litter box; X=0 is pure-flat Left mounting wall for 3M VHB tape)
  -Y = Front (USB-C horizontal exit)
  +Y = Rear  (flush JH-2009 vertical window facing litter-box entrance)
  +Z = Up    (top maintenance lid)
"""

from __future__ import annotations

import json
import math
import pathlib
import sys

import cadquery as cq
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
import numpy as np
import trimesh

OUT_DIR = pathlib.Path(__file__).resolve().parent
RENDER_DIR = OUT_DIR / "renders"

# Outer envelope (mm)
WX, WY, WZ = 30.2, 55.0, 51.3
WALL = 2.0
WALL_FRONT_UPPER = 1.4
LID_T = 1.8
LID_Z = WZ - LID_T  # 49.5
STL_TOL = 0.02


def norm(v) -> np.ndarray:
    a = np.asarray(v, dtype=float)
    return a / np.linalg.norm(a)


def make_plane(origin, x_dir, normal) -> cq.Plane:
    """Build a right-handed CadQuery Plane from world origin, local U (x_dir), and local W (normal)."""
    n = norm(normal)
    u = norm(np.asarray(x_dir, dtype=float) - np.dot(x_dir, n) * n)
    v = np.cross(n, u)
    assert np.linalg.det(np.column_stack([u, v, n])) > 0.999
    return cq.Plane(origin=tuple(origin), xDir=tuple(u), normal=tuple(n))


def local_box(plane: cq.Plane, u0: float, u1: float, v0: float, v1: float, w0: float, w1: float) -> cq.Workplane:
    cx, cy, cz = 0.5 * (u0 + u1), 0.5 * (v0 + v1), 0.5 * (w0 + w1)
    return (
        cq.Workplane(plane)
        .center(cx, cy)
        .workplane(offset=w0)
        .rect(u1 - u0, v1 - v0)
        .extrude(w1 - w0)
    )


def local_cyl(plane: cq.Plane, u: float, v: float, w0: float, w1: float, d: float) -> cq.Workplane:
    return (
        cq.Workplane(plane)
        .center(u, v)
        .workplane(offset=w0)
        .circle(d / 2.0)
        .extrude(w1 - w0)
    )


def local_frustum(plane: cq.Plane, w0: float, half0: float, w1: float, half1: float) -> cq.Workplane:
    return (
        cq.Workplane(plane)
        .workplane(offset=w0)
        .rect(2.0 * half0, 2.0 * half0)
        .workplane(offset=w1 - w0)
        .rect(2.0 * half1, 2.0 * half1)
        .loft(combine=True)
    )


def local_rect_frustum(plane: cq.Plane, w0: float, hu0: float, hv0: float, w1: float, hu1: float, hv1: float) -> cq.Workplane:
    return (
        cq.Workplane(plane)
        .workplane(offset=w0)
        .rect(2.0 * hu0, 2.0 * hv0)
        .workplane(offset=w1 - w0)
        .rect(2.0 * hu1, 2.0 * hv1)
        .loft(combine=True)
    )


def world_box(x0: float, x1: float, y0: float, y1: float, z0: float, z1: float) -> cq.Workplane:
    return (
        cq.Workplane("XY")
        .box(x1 - x0, y1 - y0, z1 - z0, centered=(True, True, True))
        .translate((0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)))
    )


def world_cyl(cx: float, cy: float, z0: float, z1: float, d: float) -> cq.Workplane:
    return (
        cq.Workplane("XY")
        .center(cx, cy)
        .workplane(offset=z0)
        .circle(d / 2.0)
        .extrude(z1 - z0)
    )


def rounded_rect_prism_x(x0: float, x1: float, y0: float, y1: float, z0: float, z1: float, r: float) -> cq.Workplane:
    """Rounded rectangle along Y-Z extruded along X (for front USB-C slot)."""
    w = y1 - y0
    h = z1 - z0
    return (
        cq.Workplane("XZ")
        .center(0.5 * (x0 + x1), 0.5 * (z0 + z1))
        .workplane(offset=y0)
        .rect(x1 - x0, h)
        .extrude(w)
    )


def build_outer_envelope(z0: float = 0.0, z1: float = WZ, r_right: float = 2.0) -> cq.Workplane:
    """Outer shell block with flat X=0 left wall and R=2.0 mm fillets on X=WX vertical edges."""
    box = world_box(0.0, WX, 0.0, WY, z0, z1)
    # Fillet ONLY the two vertical edges at X = WX (keep X=0 backplane 100% pure flat!)
    try:
        box = box.edges(f"|Z and (>X)").fillet(r_right)
    except Exception:
        pass
    return box


def sensor_frames():
    # HLK-LD2410S: Pitch 28° Down, Yaw 25° Rear
    ld_n = norm([0.8002, 0.3731, -0.4695])
    ld_u = norm([-0.4226, 0.9063, 0.0])
    ld_c = np.array([15.8, 37.5, 14.2])
    ld_plane = make_plane(ld_c, ld_u, ld_n)

    # JH-2009-G-100-N: vertical window, In 15° Right, Dn 28°
    # Flipped U sign guarantees det(U, V, N) = +1.0 (right-handed).
    # Nudged slightly to (16.2, 46.8, 34.4) so rear potted body stays below Z=49.5 lid & X=28.2 right wall.
    jh_n = norm([0.2285, 0.8529, -0.4695])
    jh_u = norm([-0.9659, 0.2588, 0.0])
    jh_c = np.array([16.2, 46.8, 34.4])
    jh_plane = make_plane(jh_c, jh_u, jh_n)
    return ld_plane, ld_c, ld_n, jh_plane, jh_c, jh_n


# Lid screw boss locations (x, y, z_bottom) verified clear of Main_PCB, U1, JH-2009, LD2410S
LID_BOSSES = [
    (26.2, 4.2, 42.0),   # Front-Right
    (4.4, 27.6, 40.5),   # Mid-Left (behind Main_PCB H2)
    (26.0, 29.0, 40.5),  # Mid-Right (behind Main_PCB H1)
]


def build_body() -> cq.Workplane:
    ld_plane, ld_c, ld_n, jh_plane, jh_c, jh_n = sensor_frames()

    # 1. Sculpt outer_solid FIRST: flat X=0 left backplane + clean planar bevels for LD2410S & JH-2009
    outer_solid = build_outer_envelope(0.0, LID_Z, r_right=2.0)

    # Lower-rear-right LD2410S bevel (slices beyond w_LD=5.4 flush radome plane; zero corner shard)
    ld_bevel = local_box(ld_plane, -60, 60, -60, 60, 5.4, 60).intersect(
        world_box(2.5, 45.0, 24.0, 65.0, -10.0, LID_Z)
    )
    outer_solid = outer_solid.cut(ld_bevel)

    # Upper-rear JH-2009 bevel (w_JH>0.0) with Z=47.0..49.5 dust eyebrow & full-height X=0..3.5 left wall
    jh_bevel = local_box(jh_plane, -60, 60, -60, 60, 0.0, 60).intersect(
        world_box(3.5, 45.0, 34.0, 65.0, 24.0, 47.0)
    )
    outer_solid = outer_solid.cut(jh_bevel)

    # 2. Build hollow interior while protecting solid sensor mounting walls behind both bevels
    inner_cavity = world_box(WALL, WX - WALL, WALL, WY - WALL, WALL, LID_Z + 1.0)
    # Thinner front wall (1.4mm) above baffle so USB-C plugs seat cleanly
    inner_cavity = inner_cavity.union(world_box(WALL, WX - WALL, WALL_FRONT_UPPER, WALL + 0.5, 24.4, LID_Z + 1.0))

    # Preserve solid 4.2 mm ABS radar wall (w_LD = 1.2..5.4) and 3.8 mm ABS IR mounting wall (w_JH = -3.8..0.0)
    ld_wall_protect = local_box(ld_plane, -60, 60, -60, 60, 1.2, 60).intersect(
        world_box(2.0, 45.0, 24.0, 65.0, -10.0, 25.0)
    )
    jh_wall_protect = local_box(jh_plane, -60, 60, -60, 60, -3.8, 60).intersect(
        world_box(2.0, 45.0, 30.0, 65.0, 23.5, 47.5)
    )
    inner_cavity = inner_cavity.cut(ld_wall_protect).cut(jh_wall_protect)
    body = outer_solid.cut(inner_cavity)

    # 3. Horizontal thermal/gas baffle separating TW210 (lower-front) from Main_PCB (upper-front)
    #    Main slab Z=22.8..24.4 gives 1.8mm clearance under Main_PCB (Z=26.2) for 10uF B.Cu SMD caps.
    #    Stepped cap Z=23.9..25.1 over TW210 XH4P plug zone (Z_max=23.7) with underside cutout clears plug by 0.2mm.
    baffle = world_box(WALL - 0.1, WX - WALL + 0.1, WALL_FRONT_UPPER - 0.1, 22.8, 22.8, 24.4)
    xh_cap = world_box(WALL - 0.1, 9.5, 5.0, 19.5, 23.9, 25.1)
    baffle = baffle.union(xh_cap)
    # Carve underside pocket for TW210 XH4P plug (Z=11.2..23.7 -> 0.2mm headroom under Z=23.9 roof)
    baffle = baffle.cut(world_box(2.3, 8.9, 5.3, 18.8, 22.5, 23.9))
    # Small 4.2 x 3.4 mm front-left cable notch for TW210 4-wire pigtail rising straight to J1
    baffle = baffle.cut(world_box(2.2, 6.4, 1.8, 5.0, 22.0, 26.0))
    body = body.union(baffle)

    # 4. TW210-D150 lower-front chamber supports (PCB Z=9.6..11.2, X=2.6..26.6, Y=2.0..22.0)
    #    4 corner support ledges + 1x M2.5x6 retaining clamp boss on right edge (no hole through TW210 PCB)
    for sx0, sx1 in ((2.0, 4.4), (25.2, 28.2)):
        for sy0, sy1 in ((1.8, 4.2), (19.8, 22.4)):
            body = body.union(world_box(sx0, sx1, sy0, sy1, 2.0, 9.6))
    body = body.union(world_cyl(27.2, 12.0, 2.0, 11.3, 5.4))

    # 5. Main_PCB rear standoffs (2x M2x6 self-tapping, Ø1.7mm pilot, 5.0mm deep) + tiny front corner ledges
    #    H1_world = (25.3, 24.0), H2_world = (4.7, 24.0), Main_PCB bottom Z=26.2
    h_pts = [(25.3, 24.0, 28.2), (4.7, 24.0, 2.0)]
    for hx, hy, wx_wall in h_pts:
        body = body.union(world_cyl(hx, hy, 21.0, 26.2, 5.0))
        gx0, gx1 = min(hx, wx_wall), max(hx, wx_wall)
        body = body.union(world_box(gx0, gx1, hy - 1.5, hy + 1.5, 21.0, 26.2))
    body = body.union(world_box(1.9, 3.0, 1.3, 3.2, 24.3, 26.2))
    body = body.union(world_box(27.2, 28.3, 1.3, 3.2, 24.3, 26.2))

    # 6. Internal sensor support ribs & bosses (intersected with outer_solid)
    #    LD2410S back-stop ribs strictly on +u and -v edges (100% clear of J2 B2 at u in [-9.5, -6.5])
    ld_back_stop_u = local_box(ld_plane, 8.5, 11.5, -11.5, 11.5, -2.0, 0.2).intersect(outer_solid)
    ld_back_stop_v = local_box(ld_plane, -5.5, 11.5, -11.5, -8.5, -2.0, 0.2).intersect(outer_solid)
    body = body.union(ld_back_stop_u).union(ld_back_stop_v)

    #    JH-2009 2x internal M2x6 bosses fused solidly to the -3.8mm wall + side tie arms (single connected body!)
    for su in (-8.6, 8.6):
        body = body.union(local_cyl(jh_plane, su, 0.0, -7.8, -3.5, 4.8).intersect(outer_solid))
        arm_u0, arm_u1 = (su, 14.5) if su > 0 else (-14.5, su)
        body = body.union(local_box(jh_plane, arm_u0, arm_u1, -2.2, 2.2, -7.8, -3.5).intersect(outer_solid))

    #    Top-lid M2.5x8 self-tapping bosses (Ø5.0mm OD, tied to nearest wall)
    for bx, by, bz0 in LID_BOSSES:
        body = body.union(world_cyl(bx, by, bz0, LID_Z, 5.0))
        if bx > 15.0:
            body = body.union(world_box(bx, WX - 0.5, by - 1.8, by + 1.8, bz0, LID_Z))
        else:
            body = body.union(world_box(0.5, bx, by - 1.8, by + 1.8, bz0, LID_Z))
        if by < 10.0:
            body = body.union(world_box(bx - 1.8, bx + 1.8, 0.5, by, bz0, LID_Z))

    # 7. Surgical sensor pockets on both beveled walls
    #    HLK-LD2410S: J2 B2 rear clearance ONLY in J2 zone (verified X >= 7.19 mm, zero X=0 breach!)
    body = body.cut(local_box(ld_plane, -10.3, -5.8, -7.2, 7.2, -10.0, 0.05))
    #    PCB seat (verified X >= 6.26 mm)
    body = body.cut(local_box(ld_plane, -10.3, 10.3, -10.3, 10.3, -0.5, 1.35))
    #    Inner 16x16 -> 21.2x21.2 flare (leaves 1.0mm shelf lip around 23.2x23.2 radome)
    body = body.cut(local_frustum(ld_plane, 1.25, 8.4, 4.45, 10.6))
    #    Snug flush 1.00 mm radome rebate right on the beveled w_LD=5.4 face + 2 side pry notches
    body = body.cut(local_box(ld_plane, -11.75, 11.75, -11.75, 11.75, 4.4, 6.0))
    body = body.cut(local_box(ld_plane, -12.5, -11.5, -1.5, 1.5, 4.4, 6.0))
    body = body.cut(local_box(ld_plane, 11.5, 12.5, -1.5, 1.5, 4.4, 6.0))

    #    JH-2009: flush vertical lens aperture exiting the w_JH=0.0 beveled face
    body = body.cut(local_box(jh_plane, -6.1, 6.1, -11.8, 11.8, -4.2, 2.5))
    #    Internal 2.15 mm flange pocket (keeps solid 1.4mm front bezel at w=-1.4..0.0!)
    jh_flange_cut = local_box(jh_plane, -11.2, 11.2, -11.8, 11.8, -3.6, -1.4).intersect(
        world_box(2.2, 35.0, 20.0, 65.0, 23.0, 47.0)
    )
    body = body.cut(jh_flange_cut)
    #    Potted body cavity (10.0 mm depth + >=4mm wire-exit recess)
    body = body.cut(local_box(jh_plane, -6.6, 6.6, -12.0, 12.0, -14.5, -1.4))
    #    Wire relief channel exiting downward/inward at v=-11.8
    body = body.cut(local_box(jh_plane, -3.2, 3.2, -13.5, -9.0, -12.0, -3.6))

    # 8. Optional rear aluminum/copper foil shield pocket inside X=0 wall (preserves solid X=0..1.5mm)
    body = body.cut(world_box(1.5, 2.1, 26.0, 50.0, 2.0, 26.0))

    # 9. External cutouts & vents
    usb_cut = (
        cq.Workplane("XZ")
        .center(15.0, 41.4)
        .workplane(offset=-1.0)
        .slot2D(12.4, 9.0, 0)
        .extrude(4.5)
    )
    body = body.cut(usb_cut)

    # Bottom TW210 gas-intake louver grille (5 slots across X=[7.0, 26.0], Y=[4.8..19.2])
    for sy in (5.0, 8.5, 12.0, 15.5, 19.0):
        body = body.cut(world_box(7.0, 26.0, sy - 0.9, sy + 0.9, -1.0, 3.0))

    # Right-side TW210 exhaust vents (4 horizontal slots above PCB, below baffle)
    for sz in (13.0, 14.8, 16.6, 18.4):
        body = body.cut(world_box(27.0, 31.5, 4.5, 20.0, sz - 0.55, sz + 0.55))

    # 10. Drill ALL self-tapping ABS pilot holes LAST (guaranteed clear!)
    #     M2.5 self-tapping -> Ø2.1 mm pilot; M2 self-tapping -> Ø1.7 mm pilot
    for bx, by, _bz0 in LID_BOSSES:
        body = body.cut(world_cyl(bx, by, LID_Z - 6.5, LID_Z + 0.5, 2.1))
    body = body.cut(world_cyl(27.2, 12.0, 4.5, 11.6, 2.1))  # TW210 M2.5x6 clamp
    for hx, hy, _ in h_pts:
        body = body.cut(world_cyl(hx, hy, 21.2, 26.5, 1.7))  # Main_PCB M2x6 (5.0mm deep)
    for su in (-8.6, 8.6):
        body = body.cut(local_cyl(jh_plane, su, 0.0, -7.8, -3.4, 1.7))  # JH-2009 M2x6

    # Re-trim strictly to sculpted outer_solid envelope
    body = body.intersect(outer_solid)
    return body


def build_top_lid() -> cq.Workplane:
    lid = build_outer_envelope(LID_Z, WZ, r_right=2.0)

    # Inner alignment lip (Z=48.1..49.5, 0.25mm clearance inside walls)
    lip_outer = world_box(2.25, WX - 2.25, 1.65, WY - 2.25, LID_Z - 1.4, LID_Z + 0.05)
    lip_inner = world_box(3.55, WX - 3.55, 2.95, WY - 3.55, LID_Z - 1.6, LID_Z + 0.1)
    lip = lip_outer.cut(lip_inner)
    # Notch alignment lip generously around all 3 screw bosses
    for bx, by, _bz0 in LID_BOSSES:
        lip = lip.cut(world_cyl(bx, by, LID_Z - 2.0, LID_Z + 0.2, 6.2))
    lid = lid.union(lip)

    # 3x M2.5x8 countersunk holes (Ø2.9mm shank, Ø5.2mm x 90° top chamfer)
    for bx, by, _bz0 in LID_BOSSES:
        lid = lid.cut(world_cyl(bx, by, LID_Z - 2.0, WZ + 1.0, 2.9))
        cs = (
            cq.Workplane("XY")
            .center(bx, by)
            .workplane(offset=WZ - 1.15)
            .circle(2.9 / 2.0)
            .workplane(offset=1.18)
            .circle(5.2 / 2.0)
            .loft(combine=True)
        )
        lid = lid.cut(cs)

    # Ø2.5mm GPIO8 blue status LED peephole above ESP32-C3 SuperMini
    lid = lid.cut(world_cyl(15.0, 17.7, LID_Z - 2.0, WZ + 1.0, 2.5))
    return lid


def build_radome_world_and_flat() -> tuple[cq.Workplane, cq.Workplane]:
    ld_plane, _c, _n, _jhp, _jhc, _jhn = sensor_frames()
    # Exact 23.2 x 23.2 x 1.00 mm pure solid ABS flat plate (zero screws/ribs inside +/-60° cone)
    rad_world = (
        cq.Workplane(ld_plane)
        .workplane(offset=4.4)
        .rect(23.2, 23.2)
        .extrude(1.0)
    )
    rad_flat = (
        cq.Workplane("XY")
        .rect(23.2, 23.2)
        .extrude(1.0)
    )
    try:
        rad_flat = rad_flat.edges("|Z").chamfer(0.5)
    except Exception:
        pass
    return rad_world, rad_flat


def build_assembly(body, lid, rad_world) -> cq.Assembly:
    ld_plane, _c, _n, jh_plane, _jhc, _jhn = sensor_frames()
    assy = cq.Assembly(name="PawSense_W1H")
    assy.add(body, name="body_abs", color=cq.Color(0.28, 0.31, 0.36, 1.0))
    assy.add(lid, name="top_lid_abs", color=cq.Color(0.45, 0.49, 0.56, 1.0))
    assy.add(rad_world, name="radome_1mm_abs", color=cq.Color(0.92, 0.72, 0.25, 0.90))

    # Reference dummy electronics (for STEP visual fit inspection)
    main_pcb = world_box(2.5, 27.5, 1.2, 26.2, 26.2, 27.8)
    esp32 = world_box(6.0, 24.0, 1.2, 23.7, 38.8, 40.4)
    usbc = world_box(10.5, 19.5, -0.4, 6.2, 40.0, 43.2)
    tw_pcb = world_box(2.6, 26.6, 2.0, 22.0, 9.6, 11.2)
    tw_probe = world_cyl(19.0, 12.0, 2.0, 9.6, 8.0)
    tw_xh = world_box(2.6, 8.6, 5.5, 18.5, 11.2, 23.7)
    ld_pcb = local_box(ld_plane, -10.0, 10.0, -10.0, 10.0, 0.0, 1.2)
    ld_j2 = local_box(ld_plane, -9.5, -6.5, -6.5, 6.5, -9.5, 0.0)
    jh_body = local_box(jh_plane, -5.8, 5.8, -11.5, 11.5, -10.0, 0.0)
    jh_flange = local_box(jh_plane, -10.9, 10.9, -11.5, 11.5, -2.15, 0.0)

    assy.add(main_pcb, name="ref_main_pcb", color=cq.Color(0.10, 0.48, 0.25, 1.0))
    assy.add(esp32, name="ref_esp32c3", color=cq.Color(0.10, 0.10, 0.12, 1.0))
    assy.add(usbc, name="ref_usbc", color=cq.Color(0.75, 0.78, 0.82, 1.0))
    assy.add(tw_pcb, name="ref_tw210_pcb", color=cq.Color(0.12, 0.35, 0.65, 1.0))
    assy.add(tw_probe, name="ref_tw210_probe", color=cq.Color(0.72, 0.72, 0.76, 1.0))
    assy.add(tw_xh, name="ref_tw210_xh4p", color=cq.Color(0.95, 0.94, 0.90, 1.0))
    assy.add(ld_pcb, name="ref_ld2410s_pcb", color=cq.Color(0.10, 0.28, 0.58, 1.0))
    assy.add(ld_j2, name="ref_ld2410s_j2_b2", color=cq.Color(0.18, 0.18, 0.20, 1.0))
    assy.add(jh_body, name="ref_jh2009_body", color=cq.Color(0.15, 0.15, 0.17, 1.0))
    assy.add(jh_flange, name="ref_jh2009_flange", color=cq.Color(0.22, 0.22, 0.25, 1.0))
    return assy


def export_oriented_stl(shape: cq.Workplane, path: pathlib.Path) -> None:
    cq.exporters.export(shape, str(path), tolerance=STL_TOL, angularTolerance=0.1)


def check_stl(path: pathlib.Path) -> dict:
    mesh = trimesh.load_mesh(str(path))
    bb = mesh.bounds
    dims = bb[1] - bb[0]
    components = len(mesh.split(only_watertight=False))
    info = {
        "file": path.name,
        "watertight": bool(mesh.is_watertight),
        "is_volume": bool(mesh.is_volume),
        "components": int(components),
        "triangles": int(len(mesh.faces)),
        "volume_cm3": round(float(mesh.volume) / 1000.0, 3),
        "bbox_min": [round(float(x), 3) for x in bb[0]],
        "bbox_max": [round(float(x), 3) for x in bb[1]],
        "dims_mm": [round(float(x), 3) for x in dims],
        "size_bytes": path.stat().st_size,
    }
    print(
        f"STL {path.name}: watertight={info['watertight']} is_volume={info['is_volume']} "
        f"components={info['components']} tris={info['triangles']} vol={info['volume_cm3']}cm3 dims={info['dims_mm']}"
    )
    assert components == 1, f"{path.name} has {components} disconnected components (expected 1)"
    return info


def plot_mesh_ax(ax, mesh: trimesh.Trimesh, color, alpha=1.0, edge_color=None, elev=24, azim=-48, title=""):
    tris = mesh.triangles
    normals = mesh.face_normals
    light = norm([0.45, 0.35, 0.82])
    shade = np.clip(0.35 + 0.65 * np.abs(normals @ light), 0.25, 1.0)
    base = np.array(color[:3])
    fcols = np.column_stack([base[None, :] * shade[:, None], np.full(len(shade), alpha)])
    poly = Poly3DCollection(tris, facecolors=fcols, edgecolors=edge_color or "none", linewidths=0.05)
    ax.add_collection3d(poly)
    bb = mesh.bounds
    mid = 0.5 * (bb[0] + bb[1])
    span = 0.56 * float((bb[1] - bb[0]).max())
    ax.set_xlim(mid[0] - span, mid[0] + span)
    ax.set_ylim(mid[1] - span, mid[1] + span)
    ax.set_zlim(mid[2] - span, mid[2] + span)
    ax.set_box_aspect((1, 1, 1))
    ax.view_init(elev=elev, azim=azim)
    ax.set_xlabel("X (R)", fontsize=8)
    ax.set_ylabel("Y (Rear)", fontsize=8)
    ax.set_zlabel("Z (Up)", fontsize=8)
    ax.tick_params(labelsize=7)
    ax.set_title(title, fontsize=10, fontweight="bold", pad=6)


def render_previews(body_step_mesh: trimesh.Trimesh, lid_world_mesh: trimesh.Trimesh, rad_world_mesh: trimesh.Trimesh) -> None:
    RENDER_DIR.mkdir(parents=True, exist_ok=True)
    plt.rcParams["figure.facecolor"] = "#0f172a"
    plt.rcParams["axes.facecolor"] = "#1e293b"
    plt.rcParams["text.color"] = "#e2e8f0"
    plt.rcParams["axes.labelcolor"] = "#cbd5e1"
    plt.rcParams["xtick.color"] = "#94a3b8"
    plt.rcParams["ytick.color"] = "#94a3b8"

    # 1. Isometric Front-Right & Rear-Right overview (opaque body + radome, translucent lid)
    fig = plt.figure(figsize=(12, 5.8), dpi=130)
    combined = trimesh.util.concatenate([body_step_mesh, lid_world_mesh, rad_world_mesh])
    for idx, (elev, azim, ttl) in enumerate([
        (22, -38, "Front-Right Isometric (USB-C + Exhaust Vents)"),
        (20, 48, "Rear-Right Isometric (LD2410S 1mm Radome + JH-2009)"),
    ], start=1):
        ax = fig.add_subplot(1, 2, idx, projection="3d")
        plot_mesh_ax(ax, body_step_mesh, (0.45, 0.54, 0.68), alpha=1.0, elev=elev, azim=azim, title=ttl)
        for m, c, a in [(lid_world_mesh, (0.68, 0.75, 0.85), 0.85), (rad_world_mesh, (0.98, 0.76, 0.22), 1.0)]:
            ns = m.face_normals
            sh = np.clip(0.35 + 0.65 * np.abs(ns @ norm([0.45, 0.35, 0.82])), 0.25, 1.0)
            fc = np.column_stack([np.array(c)[None, :] * sh[:, None], np.full(len(sh), a)])
            ax.add_collection3d(Poly3DCollection(m.triangles, facecolors=fc, edgecolors="none"))
        bb = combined.bounds
        mid = 0.5 * (bb[0] + bb[1])
        sp = 0.58 * float((bb[1] - bb[0]).max())
        ax.set_xlim(mid[0] - sp, mid[0] + sp)
        ax.set_ylim(mid[1] - sp, mid[1] + sp)
        ax.set_zlim(mid[2] - sp, mid[2] + sp)
    fig.suptitle("PawSense AI W1-H Pure ABS Enclosure (55.0 x 30.2 x 51.3 mm)", fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(RENDER_DIR / "w1h_enclosure_iso.png", facecolor=fig.get_facecolor())
    plt.close(fig)

    # 2. Body interior (open top looking in + bottom intake grille + flat left wall)
    fig = plt.figure(figsize=(14, 4.8), dpi=130)
    views = [
        (68, -20, "Open-Top Cavity (Baffle, Bosses, Cradles)"),
        (-78, -90, "Bottom Face (TW210 Intake Louver Grille)"),
        (14, -145, "Flat Left Backplane (X=0 for 3M VHB)"),
    ]
    for idx, (elev, azim, ttl) in enumerate(views, start=1):
        ax = fig.add_subplot(1, 3, idx, projection="3d")
        plot_mesh_ax(ax, body_step_mesh, (0.48, 0.58, 0.72), alpha=1.0, elev=elev, azim=azim, title=ttl)
    fig.suptitle("PawSense AI W1-H Body — Interior, Grille & Mounting Face", fontsize=12, fontweight="bold")
    fig.tight_layout()
    fig.savefig(RENDER_DIR / "w1h_body_views.png", facecolor=fig.get_facecolor())
    plt.close(fig)

    # 3. Print orientation preview (3 STLs lying flat on build plate Z=0)
    m_body_p = trimesh.load_mesh(str(OUT_DIR / "pawsense_w1h_body.stl"))
    m_lid_p = trimesh.load_mesh(str(OUT_DIR / "pawsense_w1h_top_lid.stl"))
    m_rad_p = trimesh.load_mesh(str(OUT_DIR / "pawsense_w1h_radome_1mm.stl"))
    fig = plt.figure(figsize=(13, 4.6), dpi=130)
    for idx, (m, col, ttl) in enumerate([
        (m_body_p, (0.46, 0.57, 0.72), f"Body Print (Z={m_body_p.extents[2]:.1f}mm)"),
        (m_lid_p, (0.64, 0.74, 0.86), f"Top Lid Print (Z={m_lid_p.extents[2]:.1f}mm)"),
        (m_rad_p, (0.98, 0.76, 0.22), f"Radome Print (Z={m_rad_p.extents[2]:.2f}mm)"),
    ], start=1):
        ax = fig.add_subplot(1, 3, idx, projection="3d")
        plot_mesh_ax(ax, m, col, alpha=1.0, elev=28, azim=-45, title=ttl)
    fig.suptitle("Recommended ABS Build-Plate Print Orientations (Z=0 Base)", fontsize=12, fontweight="bold")
    fig.tight_layout()
    fig.savefig(RENDER_DIR / "w1h_print_orientations.png", facecolor=fig.get_facecolor())
    plt.close(fig)
    print(f"Saved 3 preview PNGs to {RENDER_DIR}")


def check_left_wall_solid(body_shape: cq.Workplane) -> tuple[bool, int]:
    """Sample a 1.5 mm grid across X=0.75 mm via exact OCCT B-Rep isInside() to prove zero X=0 breaches."""
    solid = body_shape.val()
    ys = np.arange(1.5, 53.51, 1.5)
    zs = np.arange(1.5, 48.01, 1.5)
    breaches = 0
    total = 0
    for y in ys:
        for z in zs:
            total += 1
            if not solid.isInside((0.75, float(y), float(z))):
                breaches += 1
    ok = breaches == 0
    print(f"Left backplane (X=0.75mm) solid check: {total} samples, breaches={breaches}, ok={ok}")
    return ok, breaches


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print("Building W1-H body...")
    body = build_body()
    print("Building W1-H top lid...")
    lid = build_top_lid()
    print("Building W1-H 1.0mm flat ABS radome...")
    rad_world, rad_flat = build_radome_world_and_flat()

    # Export world-frame STEPs + assembly STEP
    cq.exporters.export(body, str(OUT_DIR / "pawsense_w1h_body.step"))
    cq.exporters.export(lid, str(OUT_DIR / "pawsense_w1h_top_lid.step"))
    cq.exporters.export(rad_world, str(OUT_DIR / "pawsense_w1h_radome_1mm.step"))
    assy = build_assembly(body, lid, rad_world)
    assy_path = str(OUT_DIR / "pawsense_w1h_assembly.step")
    if hasattr(assy, "export"):
        assy.export(assy_path)
    else:
        assy.save(assy_path)
    print("Exported STEPs + pawsense_w1h_assembly.step")

    # Export STLs in recommended ABS print orientations (base resting strictly on Z=0)
    body_print = body.rotate((0, 0, 0), (0, 1, 0), -90.0)
    bb_b = body_print.val().BoundingBox()
    body_print = body_print.translate((-bb_b.xmin, -bb_b.ymin, -bb_b.zmin))
    export_oriented_stl(body_print, OUT_DIR / "pawsense_w1h_body.stl")

    lid_print = lid.rotate((0, 0, 0), (1, 0, 0), 180.0)
    bb_l = lid_print.val().BoundingBox()
    lid_print = lid_print.translate((-bb_l.xmin, -bb_l.ymin, -bb_l.zmin))
    export_oriented_stl(lid_print, OUT_DIR / "pawsense_w1h_top_lid.stl")

    export_oriented_stl(rad_flat, OUT_DIR / "pawsense_w1h_radome_1mm.stl")

    # World-frame temp STLs for previews + exact X=0 backplane solid check
    tmp_dir = OUT_DIR / "_tmp_render"
    tmp_dir.mkdir(exist_ok=True)
    export_oriented_stl(body, tmp_dir / "body_w.stl")
    export_oriented_stl(lid, tmp_dir / "lid_w.stl")
    export_oriented_stl(rad_world, tmp_dir / "rad_w.stl")
    body_w_mesh = trimesh.load_mesh(str(tmp_dir / "body_w.stl"))
    lid_w_mesh = trimesh.load_mesh(str(tmp_dir / "lid_w.stl"))
    rad_w_mesh = trimesh.load_mesh(str(tmp_dir / "rad_w.stl"))
    render_previews(body_w_mesh, lid_w_mesh, rad_w_mesh)
    left_ok, left_breaches = check_left_wall_solid(body)
    for p in tmp_dir.glob("*"):
        p.unlink()
    tmp_dir.rmdir()

    # Validate STLs via trimesh
    stats = [
        check_stl(OUT_DIR / "pawsense_w1h_body.stl"),
        check_stl(OUT_DIR / "pawsense_w1h_top_lid.stl"),
        check_stl(OUT_DIR / "pawsense_w1h_radome_1mm.stl"),
    ]
    all_ok = (
        left_ok
        and all(
            s["watertight"] and s["is_volume"] and s["components"] == 1 and s["volume_cm3"] > 0
            for s in stats
        )
    )
    rad_dz = stats[2]["dims_mm"][2]
    assert abs(rad_dz - 1.0) <= 0.01, f"Radome thickness={rad_dz} != 1.00mm"
    body_dz = stats[0]["dims_mm"][2]
    assert abs(body_dz - WX) <= 0.05, f"Body print Z={body_dz} != {WX}mm"
    assert left_ok, f"X=0 backplane solid check failed ({left_breaches} breaches)"

    report = {
        "envelope_mm": [WX, WY, WZ],
        "all_watertight_and_valid_volume": all_ok,
        "left_wall_solid_ok": left_ok,
        "left_wall_breaches": left_breaches,
        "radome_thickness_mm": rad_dz,
        "parts": stats,
        "fasteners": {
            "top_lid": "3x M2.5x8 countersunk self-tapping (2.1mm pilot)",
            "tw210_clamp": "1x M2.5x6 self-tapping (2.1mm pilot)",
            "main_pcb": "2x M2x6 self-tapping (1.7mm pilot)",
            "jh2009_flange": "2x M2x6 self-tapping (1.7mm pilot)",
            "radome": "snap/slide slot outside +/-60 deg cone (zero metal screws)",
        },
    }
    (OUT_DIR / "enclosure_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())

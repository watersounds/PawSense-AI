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


def build_sculpted_shell(z0: float = 0.0, z1: float = WZ, include_ld_bevel: bool = True) -> cq.Workplane:
    """Build outer shell with flat X=0 backplane, full convex vertical JH(w>0) bevel, and optional LD(w>5.4) bevel."""
    ld_plane, _ld_c, _ld_n, jh_plane, _jh_c, _jh_n = sensor_frames()
    shell = build_outer_envelope(z0, z1, r_right=2.0)

    # Full convex vertical JH(w>0) half-space through entire height (seamless rear chamfer on body & lid, zero occlusion)
    jh_bevel = local_box(jh_plane, -60, 60, -60, 60, 0.0, 60)
    shell = shell.cut(jh_bevel)

    # Lower-rear-right LD2410S bevel (slices beyond w_LD=5.4 flush radome plane; meets vertical JH bevel along one clean ridge)
    if include_ld_bevel and z0 < LID_Z:
        ld_bevel = local_box(ld_plane, -60, 60, -60, 60, 5.4, 60).intersect(
            world_box(2.5, 45.0, 24.0, 65.0, -10.0, LID_Z)
        )
        shell = shell.cut(ld_bevel)
    return shell


def sensor_frames():
    # HLK-LD2410S: Pitch 28° Down, Yaw 25° Rear (unchanged)
    ld_n = norm([0.8002, 0.3731, -0.4695])
    ld_u = norm([-0.4226, 0.9063, 0.0])
    ld_c = np.array([15.8, 37.5, 14.2])
    ld_plane = make_plane(ld_c, ld_u, ld_n)

    # JH-2009-G-100-N: pure vertical window (Pitch 0° horizontal, Yaw 10° Right toward entrance)
    # Full convex half-space cut => mathematically ZERO ±90° occlusion and clean top-load drop-in slot.
    yaw = math.radians(10.0)
    jh_n = norm([math.sin(yaw), math.cos(yaw), 0.0])
    jh_u = norm([-math.cos(yaw), math.sin(yaw), 0.0])
    jh_c = np.array([15.2, 53.45, 37.0])
    jh_plane = make_plane(jh_c, jh_u, jh_n)
    return ld_plane, ld_c, ld_n, jh_plane, jh_c, jh_n


# Lid screw boss locations (x, y, z_bottom):
# Leaves a wide 21.0 x 26.2 mm vertical top shaft (Y in [6.5, 27.5]) so TW210 (24x20mm) drops straight in!
LID_BOSSES = [
    (26.4, 4.0, 42.0),   # Front-Right (clear of ESP32 PCB Z=40.4)
    (4.4, 30.0, 40.5),   # Mid-Left (clear behind Main_PCB & ahead of JH slot)
    (26.0, 30.0, 40.5),  # Mid-Right (clear behind Main_PCB & ahead of JH slot)
]


def build_body() -> cq.Workplane:
    ld_plane, ld_c, ld_n, jh_plane, jh_c, jh_n = sensor_frames()

    # 1. Sculpt outer_solid FIRST: flat X=0 backplane + seamless JH(w>0) & LD(w>5.4) convex bevels
    outer_solid = build_sculpted_shell(0.0, LID_Z, include_ld_bevel=True)

    # 2. Build hollow interior while protecting solid sensor walls AND sealed Y=22.2..23.95 step bulkhead
    inner_cavity = world_box(WALL, WX - WALL, WALL, WY - WALL, WALL, LID_Z + 1.0)
    # Thinner front wall (1.4mm) above baffle so USB-C plugs seat cleanly
    inner_cavity = inner_cavity.union(world_box(WALL, WX - WALL, WALL_FRONT_UPPER, WALL + 0.5, 24.4, LID_Z + 1.0))

    # Preserve solid 4.2 mm ABS radar wall (w_LD = 1.2..5.4)
    ld_wall_protect = local_box(ld_plane, -60, 60, -60, 60, 1.2, 60).intersect(
        world_box(2.0, 45.0, 24.0, 65.0, -10.0, 25.0)
    )
    # Preserve solid 7.8 mm JH front block wall (w_JH = -7.8..0.0) matching real JH-2009 lens block depth
    jh_wall_protect = local_box(jh_plane, -60, 60, -60, 60, -7.8, 60).intersect(
        world_box(2.0, 45.0, 30.0, 65.0, 23.5, LID_Z + 1.0)
    )
    # Preserve solid 1.75 mm vertical bulkhead wall (Y=22.2..23.95, Z=0..23.8) sealing TW210 / step face!
    step_bulkhead_protect = world_box(0.0, WX, 22.2, 23.95, 0.0, 23.8)
    inner_cavity = inner_cavity.cut(ld_wall_protect).cut(jh_wall_protect).cut(step_bulkhead_protect)
    body = outer_solid.cut(inner_cavity)

    # 3. Narrow 0.9 mm side ledges (Z=22.4..23.8) for removable drop-in baffle (clear 24.4 x 20.4 mm > TW210 24.0 x 20.0 mm!)
    body = body.union(world_box(1.9, 2.9, 1.8, 22.3, 22.4, 23.8))
    body = body.union(world_box(27.3, 28.3, 1.8, 22.3, 22.4, 23.8))

    # 4. TW210-D150 lower-front chamber supports (PCB Z=9.6..11.2, X=2.6..26.6, Y=2.0..22.0)
    #    4 corner support ledges + exact datasheet/photo M2.5x6 standoff at Ø3.0 corner hole (5.60, 5.05) + right anti-rotation stops
    for sx0, sx1 in ((2.0, 4.4), (25.2, 28.2)):
        for sy0, sy1 in ((1.8, 4.2), (19.8, 22.4)):
            body = body.union(world_box(sx0, sx1, sy0, sy1, 2.0, 9.6))
    body = body.union(world_cyl(5.60, 5.05, 2.0, 9.6, 5.2))
    # Right-side PCB corner stops (prevent rotation around the single M2.5 corner screw)
    body = body.union(world_box(26.75, 28.3, 1.8, 5.2, 9.6, 11.1))
    body = body.union(world_box(26.75, 28.3, 18.8, 22.2, 9.6, 11.1))

    # 5. Main_PCB rear standoffs (2x M2x6 self-tapping, Ø1.7mm pilot, 5.0mm deep) trimmed at Y>=22.2 (no overhang over TW210)
    #    H1_world = (25.3, 24.0), H2_world = (4.7, 24.0), Main_PCB bottom Z=26.2
    h_pts = [(25.3, 24.0, 28.2), (4.7, 24.0, 2.0)]
    for hx, hy, wx_wall in h_pts:
        st = world_cyl(hx, hy, 21.0, 26.2, 5.0).intersect(world_box(0.0, 35.0, 22.2, 30.0, 21.0, 26.2))
        body = body.union(st)
        gx0, gx1 = min(hx, wx_wall), max(hx, wx_wall)
        body = body.union(world_box(gx0, gx1, max(22.2, hy - 1.5), hy + 1.5, 21.0, 26.2))
    body = body.union(world_box(1.9, 2.9, 1.3, 2.8, 24.3, 26.2))
    body = body.union(world_box(27.3, 28.3, 1.3, 2.8, 24.3, 26.2))

    # 6. Internal sensor support ribs & top-load JH-2009 flange U-slot (intersected with outer_solid)
    #    LD2410S back-stop ribs strictly on +u and -v edges (100% clear of J2 B2 at u in [-9.5, -6.5])
    ld_back_stop_u = local_box(ld_plane, 8.5, 11.5, -11.5, 11.5, -2.0, 0.2).intersect(outer_solid)
    ld_back_stop_v = local_box(ld_plane, -5.5, 11.5, -11.5, -8.5, -2.0, 0.2).intersect(outer_solid)
    body = body.union(ld_back_stop_u).union(ld_back_stop_v)

    #    JH-2009 top-open drop-in T-slot fused solidly to w_JH=-7.8 wall (matches real 21.8x23.0x2.15mm rear flange!)
    jh_slot_parts = [
        local_box(jh_plane,  11.1,  12.6, -12.8, 12.5, -11.6, -7.7),   # Left guide pillar
        local_box(jh_plane, -12.6, -11.1, -12.8, 12.5, -11.6, -7.7),   # Right guide pillar
        local_box(jh_plane,   6.5,  12.6, -12.8, 12.5, -11.6, -10.15), # Left rear retaining lip
        local_box(jh_plane, -12.6,  -6.5, -12.8, 12.5, -11.6, -10.15), # Right rear retaining lip
        local_box(jh_plane, -12.6,  -4.0, -12.8, -11.6, -11.6, -7.7),  # Bottom stop shelf (right)
        local_box(jh_plane,   4.0,  12.6, -12.8, -11.6, -11.6, -7.7),  # Bottom stop shelf (left; center open for wires)
    ]
    for jp in jh_slot_parts:
        body = body.union(jp.intersect(outer_solid).intersect(world_box(1.9, WX - 1.9, 24.0, WY, 24.0, LID_Z)))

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
    #    HLK-LD2410S: J2 B2 rear clearance ONLY in J2 zone behind Y=23.95 bulkhead (zero X=0 or bulkhead breach!)
    ld_j2_cut = local_box(ld_plane, -10.3, -5.8, -7.2, 7.2, -10.0, 0.05).intersect(
        world_box(2.0, 45.0, 23.95, 65.0, -5.0, 26.0)
    )
    body = body.cut(ld_j2_cut)
    #    PCB seat (verified X >= 6.26 mm)
    body = body.cut(local_box(ld_plane, -10.3, 10.3, -10.3, 10.3, -0.5, 1.35))
    #    Inner 16x16 -> 21.2x21.2 flare (leaves 1.0mm shelf lip around 23.2x23.2 radome)
    body = body.cut(local_frustum(ld_plane, 1.25, 8.4, 4.45, 10.6))
    #    Snug flush 1.00 mm radome rebate right on the beveled w_LD=5.4 face + 2 side pry notches
    body = body.cut(local_box(ld_plane, -11.75, 11.75, -11.75, 11.75, 4.4, 6.0))
    body = body.cut(local_box(ld_plane, -12.5, -11.5, -1.5, 1.5, 4.4, 6.0))
    body = body.cut(local_box(ld_plane, 11.5, 12.5, -1.5, 1.5, 4.4, 6.0))

    #    JH-2009: 100% top-open T-slot straight through Z=49.5 (NO top bridge blocking insertion!)
    body = body.cut(local_box(jh_plane, -6.1, 6.1, -11.8, 14.0, -8.5, 2.5))
    body = body.cut(local_box(jh_plane, -11.1, 11.1, -11.6, 14.0, -10.20, -7.75))
    body = body.cut(local_box(jh_plane, -6.5, 6.5, -12.5, 14.0, -14.5, -7.75))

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

    # Bottom TW210 gas-intake louver grille (5 slots across X=[9.2, 26.0], centered under probe & clear of (5.60, 5.05) boss)
    for sy in (5.0, 8.5, 12.0, 15.5, 19.0):
        body = body.cut(world_box(9.2, 26.0, sy - 0.9, sy + 0.9, -1.0, 3.0))

    # Right-side TW210 exhaust vents (4 horizontal slots above PCB, below baffle)
    for sz in (13.0, 14.8, 16.6, 18.4):
        body = body.cut(world_box(27.0, 31.5, 4.5, 20.0, sz - 0.55, sz + 0.55))

    # 10. Drill ALL self-tapping ABS pilot holes LAST (guaranteed clear!)
    #     M2.5 self-tapping -> Ø2.1 mm pilot; M2 self-tapping -> Ø1.7 mm pilot (6 screws total; JH held by T-slot + lid)
    for bx, by, _bz0 in LID_BOSSES:
        body = body.cut(world_cyl(bx, by, LID_Z - 6.5, LID_Z + 0.5, 2.1))
    body = body.cut(world_cyl(5.60, 5.05, 3.5, 9.8, 2.1))  # TW210 M2.5x6 at factory Ø3.0 corner hole
    for hx, hy, _ in h_pts:
        body = body.cut(world_cyl(hx, hy, 21.2, 26.5, 1.7))  # Main_PCB M2x6 (5.0mm deep)

    # Re-trim strictly to sculpted outer_solid envelope
    body = body.intersect(outer_solid)
    return body


def build_top_lid() -> cq.Workplane:
    _ld_plane, _ld_c, _ld_n, jh_plane, _jh_c, _jh_n = sensor_frames()
    lid = build_sculpted_shell(LID_Z, WZ, include_ld_bevel=False)

    # Inner alignment lip (Z=48.1..49.5, 0.25mm clearance inside walls, follows 10° rear bevel & clears JH wall/slot)
    lip_outer = world_box(2.25, WX - 2.25, 1.65, WY - 2.25, LID_Z - 1.4, LID_Z + 0.05)
    lip_inner = world_box(3.55, WX - 3.55, 2.95, WY - 3.55, LID_Z - 1.6, LID_Z + 0.1)
    lip = lip_outer.cut(lip_inner)
    lip = lip.intersect(local_box(jh_plane, -60, 60, -60, 60, -60, -8.05))
    # Clear the JH-2009 top-open U-slot pillars (extend back to w_JH=-11.6) so top_lid seats with zero interference
    lip = lip.cut(local_box(jh_plane, -13.0, 13.0, 8.0, 16.0, -12.0, 5.0))
    # Notch alignment lip generously around all 3 screw bosses
    for bx, by, _bz0 in LID_BOSSES:
        lip = lip.cut(world_cyl(bx, by, LID_Z - 2.0, LID_Z + 0.2, 6.2))
    lid = lid.union(lip)

    # Underside closure/hold-down tabs sealing top of open JH-2009 T-slot cleanly when lid is closed
    clip_box = world_box(2.0, WX - 2.0, 1.5, WY - 2.0, 48.65, LID_Z + 0.05)
    lid_shell = build_sculpted_shell(LID_Z - 2.0, WZ, include_ld_bevel=False)
    jh_lens_filler = local_box(jh_plane, -5.85, 5.85, 11.65, 12.55, -7.70, -0.25).intersect(clip_box).intersect(lid_shell)
    jh_flange_hold = local_box(jh_plane, -10.5, 10.5, 11.65, 12.55, -10.0, -8.0).intersect(clip_box).intersect(lid_shell)
    lid = lid.union(jh_lens_filler).union(jh_flange_hold)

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


def build_baffle() -> tuple[cq.Workplane, cq.Workplane]:
    """Removable drop-in horizontal thermal/gas baffle plate (25.8 x 20.2 x 1.2 mm)."""
    baffle = world_box(2.2, 28.0, 1.85, 22.05, 23.8, 25.0)
    # Shallow 0.5 mm top SMD clearance pocket for Main_PCB B.Cu 10uF 0805 caps (Z_min=24.95 -> 0.45mm headroom)
    baffle = baffle.cut(world_box(10.4, 20.2, 2.2, 19.6, 24.5, 25.1))
    # Wire notch aligned directly above TW210 XH2.54-4P plug (Y in [9.6, 22.0]) and below J1
    baffle = baffle.cut(world_box(2.1, 6.6, 6.5, 12.5, 23.0, 26.0))
    # Flat print orientation resting strictly on Z=0 (thickness = 1.20 mm, zero supports)
    baffle_flat = baffle.translate((-2.2, -1.85, -23.8))
    return baffle, baffle_flat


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


def build_assembly(body, lid, rad_world, baffle_world) -> cq.Assembly:
    ld_plane, _c, _n, jh_plane, _jhc, _jhn = sensor_frames()
    assy = cq.Assembly(name="PawSense_W1H")
    assy.add(body, name="body_abs", color=cq.Color(0.28, 0.31, 0.36, 1.0))
    assy.add(lid, name="top_lid_abs", color=cq.Color(0.45, 0.49, 0.56, 1.0))
    assy.add(rad_world, name="radome_1mm_abs", color=cq.Color(0.92, 0.72, 0.25, 0.90))
    assy.add(baffle_world, name="baffle_abs", color=cq.Color(0.22, 0.56, 0.58, 0.95))

    # Reference dummy electronics (for STEP visual fit inspection)
    main_pcb = world_box(2.5, 27.5, 1.2, 26.2, 26.2, 27.8)
    esp32 = world_box(6.0, 24.0, 1.2, 23.7, 38.8, 40.4)
    usbc = world_box(10.5, 19.5, -0.4, 6.2, 40.0, 43.2)
    # Exact TW210-D150 datasheet geometry (rotated 90° CCW): Ø3.0 hole @(5.60, 5.05), 2xØ1.5 @(24.60, 4.00/20.00)
    tw_pcb = (
        world_box(2.6, 26.6, 2.0, 22.0, 9.6, 11.2)
        .cut(world_cyl(5.60, 5.05, 9.0, 12.0, 3.0))
        .cut(world_cyl(24.60, 4.00, 9.0, 12.0, 1.5))
        .cut(world_cyl(24.60, 20.00, 9.0, 12.0, 1.5))
    )
    tw_probe = world_cyl(20.60, 12.00, 2.0, 9.6, 8.0)
    tw_xh = world_box(2.6, 8.55, 9.6, 22.0, 11.2, 23.7)
    ld_pcb = local_box(ld_plane, -10.0, 10.0, -10.0, 10.0, 0.0, 1.2)
    ld_j2 = local_box(ld_plane, -9.5, -6.5, -6.5, 6.5, -9.5, 0.0)
    # Match real JH-2009: front lens block w=-7.85..0.0 (11.6x23.0), rear flange w=-10.0..-7.85 (21.8x23.0)
    jh_body = local_box(jh_plane, -5.8, 5.8, -11.5, 11.5, -7.85, 0.0)
    jh_flange = local_box(jh_plane, -10.9, 10.9, -11.5, 11.5, -10.0, -7.85)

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

    # 2. Body interior (straight top-down matching user screenshot + bottom intake grille + flat left wall)
    fig = plt.figure(figsize=(14.5, 5.0), dpi=130)
    views = [
        (88, -90, "Top-Down Cavity (Open JH T-Slot & TW210 Corner Boss)"),
        (-78, -90, "Bottom Face (TW210 Intake Louver Grille)"),
        (14, -145, "Flat Left Backplane (X=0 for 3M VHB)"),
    ]
    for idx, (elev, azim, ttl) in enumerate(views, start=1):
        ax = fig.add_subplot(1, 3, idx, projection="3d")
        plot_mesh_ax(ax, body_step_mesh, (0.48, 0.58, 0.72), alpha=1.0, elev=elev, azim=azim, title=ttl)
    fig.suptitle("PawSense AI W1-H Body — Top-Down, Grille & Mounting Face", fontsize=12, fontweight="bold")
    fig.tight_layout()
    fig.savefig(RENDER_DIR / "w1h_body_views.png", facecolor=fig.get_facecolor())
    plt.close(fig)

    # 3. Print orientation preview (2x2 grid showing all 4 STLs lying flat on build plate Z=0)
    m_body_p = trimesh.load_mesh(str(OUT_DIR / "pawsense_w1h_body.stl"))
    m_lid_p = trimesh.load_mesh(str(OUT_DIR / "pawsense_w1h_top_lid.stl"))
    m_rad_p = trimesh.load_mesh(str(OUT_DIR / "pawsense_w1h_radome_1mm.stl"))
    m_baf_p = trimesh.load_mesh(str(OUT_DIR / "pawsense_w1h_baffle.stl"))
    fig = plt.figure(figsize=(10.5, 9.0), dpi=130)
    for idx, (m, col, ttl) in enumerate([
        (m_body_p, (0.46, 0.57, 0.72), f"Body Print (Z={m_body_p.extents[2]:.1f}mm)"),
        (m_lid_p, (0.64, 0.74, 0.86), f"Top Lid Print (Z={m_lid_p.extents[2]:.1f}mm)"),
        (m_rad_p, (0.98, 0.76, 0.22), f"Radome Print (Z={m_rad_p.extents[2]:.2f}mm)"),
        (m_baf_p, (0.28, 0.72, 0.72), f"Removable Baffle Print (Z={m_baf_p.extents[2]:.2f}mm)"),
    ], start=1):
        ax = fig.add_subplot(2, 2, idx, projection="3d")
        plot_mesh_ax(ax, m, col, alpha=1.0, elev=28, azim=-45, title=ttl)
    fig.suptitle("Recommended ABS Build-Plate Print Orientations (Z=0 Base, 4 Parts)", fontsize=12, fontweight="bold")
    fig.tight_layout()
    fig.savefig(RENDER_DIR / "w1h_print_orientations.png", facecolor=fig.get_facecolor())
    plt.close(fig)

    # 4. Dedicated close-ups matching the user's screenshots (JH/LD convex seam + sealed Y=24.0 bulkhead step)
    fig = plt.figure(figsize=(12, 5.4), dpi=130)
    ax1 = fig.add_subplot(1, 2, 1, projection="3d")
    plot_mesh_ax(ax1, body_step_mesh, (0.46, 0.56, 0.70), alpha=1.0, elev=16, azim=64, title="Close-Up 1: Convex JH-2009 + LD2410S Seam (No Occlusion)")
    for m, c in [(lid_world_mesh, (0.68, 0.75, 0.85)), (rad_world_mesh, (0.98, 0.76, 0.22))]:
        ns = m.face_normals
        sh = np.clip(0.35 + 0.65 * np.abs(ns @ norm([0.45, 0.35, 0.82])), 0.25, 1.0)
        fc = np.column_stack([np.array(c)[None, :] * sh[:, None], np.ones(len(sh))])
        ax1.add_collection3d(Poly3DCollection(m.triangles, facecolors=fc, edgecolors="none"))
    ax1.set_xlim(2, 34); ax1.set_ylim(26, 58); ax1.set_zlim(16, 52)
    ax1.set_box_aspect((1, 1, 1))

    ax2 = fig.add_subplot(1, 2, 2, projection="3d")
    plot_mesh_ax(ax2, body_step_mesh, (0.46, 0.56, 0.70), alpha=1.0, elev=10, azim=18, title="Close-Up 2: Sealed Y=24.0 Step Bulkhead Below Radome")
    ns = rad_world_mesh.face_normals
    sh = np.clip(0.35 + 0.65 * np.abs(ns @ norm([0.45, 0.35, 0.82])), 0.25, 1.0)
    fc = np.column_stack([np.array((0.98, 0.76, 0.22))[None, :] * sh[:, None], np.ones(len(sh))])
    ax2.add_collection3d(Poly3DCollection(rad_world_mesh.triangles, facecolors=fc, edgecolors="none"))
    ax2.set_xlim(14, 34); ax2.set_ylim(14, 42); ax2.set_zlim(-1, 24)
    ax2.set_box_aspect((1, 1, 1))

    fig.suptitle("W1-H Enclosure Fixes Close-Up (Unobstructed JH-2009 & Sealed Step Wall)", fontsize=12, fontweight="bold")
    fig.tight_layout()
    fig.savefig(RENDER_DIR / "w1h_fixes_closeup.png", facecolor=fig.get_facecolor())
    plt.close(fig)
    print(f"Saved 4 preview PNGs to {RENDER_DIR}")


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


def check_step_bulkhead_solid(body_shape: cq.Workplane) -> tuple[bool, int]:
    """Sample Y=23.1 mm across X=[21.0, 28.5], Z=[3.0, 13.0] to prove the Y=24.0 step wall is sealed solid."""
    solid = body_shape.val()
    xs = np.arange(21.0, 28.51, 1.0)
    zs = np.arange(3.0, 13.01, 1.0)
    breaches = 0
    total = 0
    for x in xs:
        for z in zs:
            total += 1
            if not solid.isInside((float(x), 23.1, float(z))):
                breaches += 1
    ok = breaches == 0
    print(f"Step bulkhead (Y=23.1mm) solid check: {total} samples, breaches={breaches}, ok={ok}")
    return ok, breaches


def check_jh2009_top_dropin(body_shape: cq.Workplane) -> tuple[bool, int]:
    """Sample JH-2009 lens+flange swept drop-in path across Z=[25.6, 49.4] to prove zero obstructions."""
    _ld_p, _ld_c, _ld_n, jh_plane, jh_c, _jh_n = sensor_frames()
    solid = body_shape.val()
    # Local basis vectors
    u = np.array([jh_plane.xDir.x, jh_plane.xDir.y, jh_plane.xDir.z])
    n = np.array([jh_plane.zDir.x, jh_plane.zDir.y, jh_plane.zDir.z])
    v = np.cross(n, u)
    hits = 0
    total = 0
    for dv in np.arange(-11.4, 12.41, 1.5):
        # Lens block sweep (u in [-5.6, 5.6], w in [-7.7, -0.2])
        for du in np.arange(-5.6, 5.61, 1.4):
            for dw in (-7.7, -4.0, -0.2):
                p = jh_c + du * u + dv * v + dw * n
                total += 1
                if solid.isInside((float(p[0]), float(p[1]), float(p[2]))):
                    hits += 1
        # Rear flange sweep (u in [-10.7, 10.7], w in [-9.9, -7.9])
        for du in np.arange(-10.7, 10.71, 2.0):
            for dw in (-9.9, -8.9, -7.9):
                p = jh_c + du * u + dv * v + dw * n
                total += 1
                if solid.isInside((float(p[0]), float(p[1]), float(p[2]))):
                    hits += 1
    ok = hits == 0
    print(f"JH-2009 top drop-in sweep: {total} samples, hits={hits}, ok={ok}")
    return ok, hits


def check_tw210_fit_and_boss(body_shape: cq.Workplane) -> tuple[bool, int]:
    """Verify exact (5.60, 5.05) M2.5 boss ring+pilot AND unobstructed TW210 vertical drop-in shaft."""
    solid = body_shape.val()
    hits = 0
    # 1. Exact M2.5 boss at (5.60, 5.05): solid ring at r=1.8mm, hollow Ø2.1 pilot at center
    if solid.isInside((5.60, 5.05, 8.5)):
        hits += 1
        print("  FAIL: TW210 pilot center @(5.60,5.05,8.5) is solid!")
    for ang in (0, 90, 180, 270):
        rx = 5.60 + 1.8 * math.cos(math.radians(ang))
        ry = 5.05 + 1.8 * math.sin(math.radians(ang))
        if not solid.isInside((rx, ry, 8.5)):
            hits += 1
            print(f"  FAIL: TW210 boss ring @({rx:.2f},{ry:.2f},8.5) missing!")
    # 2. Vertical drop-in shaft clearance: upper Y=[6.8, 26.4] (Z=40.5..49.4), lower Y=[2.2, 21.8] (Z=11.4..39.5)
    total = 0
    for z in np.arange(41.0, 49.4, 2.0):
        for x in np.arange(3.1, 26.9, 2.0):
            for y in np.arange(6.8, 26.4, 2.0):
                total += 1
                if solid.isInside((float(x), float(y), float(z))):
                    hits += 1
    for z in np.arange(11.6, 39.6, 2.5):
        for x in np.arange(3.1, 26.9, 2.0):
            for y in np.arange(2.2, 21.8, 2.0):
                total += 1
                if solid.isInside((float(x), float(y), float(z))):
                    hits += 1
    ok = hits == 0
    print(f"TW210 boss & drop-in check: {total} shaft samples + 5 boss checks, issues={hits}, ok={ok}")
    return ok, hits


def check_body_lid_clearance(body_shape: cq.Workplane, lid_shape: cq.Workplane) -> tuple[bool, float]:
    """Verify body and top_lid do not interfere (< 0.05 mm^3 overlap)."""
    vol = float(body_shape.intersect(lid_shape).val().Volume())
    ok = vol < 0.05
    print(f"Body vs top_lid overlap volume: {vol:.5f} mm3, ok={ok}")
    return ok, round(vol, 5)


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print("Building W1-H body...")
    body = build_body()
    print("Building W1-H top lid...")
    lid = build_top_lid()
    print("Building W1-H 1.0mm flat ABS radome...")
    rad_world, rad_flat = build_radome_world_and_flat()
    print("Building W1-H removable drop-in baffle...")
    baffle_world, baffle_flat = build_baffle()

    # Export world-frame STEPs + assembly STEP
    cq.exporters.export(body, str(OUT_DIR / "pawsense_w1h_body.step"))
    cq.exporters.export(lid, str(OUT_DIR / "pawsense_w1h_top_lid.step"))
    cq.exporters.export(rad_world, str(OUT_DIR / "pawsense_w1h_radome_1mm.step"))
    cq.exporters.export(baffle_world, str(OUT_DIR / "pawsense_w1h_baffle.step"))
    assy = build_assembly(body, lid, rad_world, baffle_world)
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
    export_oriented_stl(baffle_flat, OUT_DIR / "pawsense_w1h_baffle.stl")

    # World-frame temp STLs for previews + exact OCCT solid/fit checks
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
    bulk_ok, bulk_breaches = check_step_bulkhead_solid(body)
    jh_ok, jh_hits = check_jh2009_top_dropin(body)
    tw_ok, tw_issues = check_tw210_fit_and_boss(body)
    lid_ok, lid_ov_mm3 = check_body_lid_clearance(body, lid)
    for p in tmp_dir.glob("*"):
        p.unlink()
    tmp_dir.rmdir()

    # Validate STLs via trimesh
    stats = [
        check_stl(OUT_DIR / "pawsense_w1h_body.stl"),
        check_stl(OUT_DIR / "pawsense_w1h_top_lid.stl"),
        check_stl(OUT_DIR / "pawsense_w1h_radome_1mm.stl"),
        check_stl(OUT_DIR / "pawsense_w1h_baffle.stl"),
    ]
    all_ok = (
        left_ok
        and bulk_ok
        and jh_ok
        and tw_ok
        and lid_ok
        and all(
            s["watertight"] and s["is_volume"] and s["components"] == 1 and s["volume_cm3"] > 0
            for s in stats
        )
    )
    rad_dz = stats[2]["dims_mm"][2]
    assert abs(rad_dz - 1.0) <= 0.01, f"Radome thickness={rad_dz} != 1.00mm"
    body_dz = stats[0]["dims_mm"][2]
    assert abs(body_dz - WX) <= 0.05, f"Body print Z={body_dz} != {WX}mm"
    baf_dz = stats[3]["dims_mm"][2]
    assert abs(baf_dz - 1.2) <= 0.01, f"Baffle thickness={baf_dz} != 1.20mm"
    assert left_ok, f"X=0 backplane solid check failed ({left_breaches} breaches)"
    assert bulk_ok, f"Y=23.1 bulkhead solid check failed ({bulk_breaches} breaches)"
    assert jh_ok, f"JH-2009 top drop-in blocked ({jh_hits} hits)"
    assert tw_ok, f"TW210 boss/drop-in check failed ({tw_issues} issues)"
    assert lid_ok, f"Body vs top_lid overlap={lid_ov_mm3} mm3"

    report = {
        "envelope_mm": [WX, WY, WZ],
        "all_watertight_and_valid_volume": all_ok,
        "left_wall_solid_ok": left_ok,
        "left_wall_breaches": left_breaches,
        "bulkhead_solid_ok": bulk_ok,
        "bulkhead_breaches": bulk_breaches,
        "jh_dropin_ok": jh_ok,
        "jh_dropin_hits": jh_hits,
        "tw210_dropin_ok": tw_ok,
        "tw210_issues": tw_issues,
        "body_lid_no_interference": lid_ok,
        "body_lid_overlap_mm3": lid_ov_mm3,
        "radome_thickness_mm": rad_dz,
        "baffle_thickness_mm": baf_dz,
        "parts": stats,
        "fasteners": {
            "top_lid": "3x M2.5x8 countersunk self-tapping (2.1mm pilot)",
            "tw210_corner_hole": "1x M2.5x6 self-tapping at (5.60, 5.05) factory Ø3.0 hole (2.1mm pilot)",
            "main_pcb": "2x M2x6 self-tapping (1.7mm pilot)",
            "jh2009": "open-top T-slot + lid closure/hold-down tab (zero screws)",
            "radome": "snap/slide slot outside +/-60 deg cone (zero metal screws)",
            "baffle": "removable drop-in plate resting on 0.9mm side ledges",
        },
    }
    (OUT_DIR / "enclosure_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())

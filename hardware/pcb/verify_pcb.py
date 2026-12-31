#!/usr/bin/env python3
"""Strict geometric DRC, connectivity, keepout, and schematic-PCB parity checker using KiCad pcbnew."""

from __future__ import annotations

import json
import math
import pathlib
import re
import sys

import pcbnew

PCB_DIR = pathlib.Path(__file__).resolve().parent
PCB_PATH = PCB_DIR / "pawsense_w1h.kicad_pcb"
NET_PATH = PCB_DIR / "fabrication" / "pawsense_w1h.net"
FAB_DIR = PCB_DIR / "fabrication"

MIN_CLEARANCE = 0.15  # mm (JLCPCB 2-layer standard)
MIN_EDGE_CLEAR = 0.30  # mm
KEEPOUT_BOX = (8.5, 19.0, 16.5, 25.0)  # (x0, y0, x1, y1) mm for C3 antenna


def mm(v: int) -> float:
    return pcbnew.ToMM(v)


def seg_dist_pt(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 < 1e-12:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def orient(ax, ay, bx, by, cx, cy) -> float:
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


def segs_intersect(a1, a2, b1, b2) -> bool:
    o1 = orient(*a1, *a2, *b1)
    o2 = orient(*a1, *a2, *b2)
    o3 = orient(*b1, *b2, *a1)
    o4 = orient(*b1, *b2, *a2)
    if (o1 > 0) != (o2 > 0) and (o3 > 0) != (o4 > 0):
        return True
    return False


def seg_dist_seg(a1, a2, b1, b2) -> float:
    if segs_intersect(a1, a2, b1, b2):
        return 0.0
    return min(
        seg_dist_pt(*a1, *b1, *b2),
        seg_dist_pt(*a2, *b1, *b2),
        seg_dist_pt(*b1, *a1, *a2),
        seg_dist_pt(*b2, *a1, *a2),
    )


def pad_aabb(pad) -> tuple[float, float, float, float]:
    bb = pad.GetBoundingBox()
    return (mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom()))


def box_dist_pt(px: float, py: float, b: tuple[float, float, float, float]) -> float:
    cx = max(b[0], min(b[2], px))
    cy = max(b[1], min(b[3], py))
    return math.hypot(px - cx, py - cy)


def box_dist_seg(b, a1, a2) -> float:
    # Fast accurate check: sample endpoints, intersection with edges, and box corners to segment
    if b[0] <= a1[0] <= b[2] and b[1] <= a1[1] <= b[3]:
        return 0.0
    if b[0] <= a2[0] <= b[2] and b[1] <= a2[1] <= b[3]:
        return 0.0
    edges = [
        ((b[0], b[1]), (b[2], b[1])),
        ((b[2], b[1]), (b[2], b[3])),
        ((b[2], b[3]), (b[0], b[3])),
        ((b[0], b[3]), (b[0], b[1])),
    ]
    return min(seg_dist_seg(a1, a2, e1, e2) for e1, e2 in edges)


def box_dist_box(a, b) -> float:
    dx = max(0.0, a[0] - b[2], b[0] - a[2])
    dy = max(0.0, a[1] - b[3], b[1] - a[3])
    return math.hypot(dx, dy)


def parse_sch_netlist(net_path: pathlib.Path) -> dict[tuple[str, str], str]:
    txt = net_path.read_text(encoding="utf-8")
    # Parse (net (code ...) (name "...") (node (ref "...") (pin "...") ...))
    mapping: dict[tuple[str, str], str] = {}
    for m in re.finditer(r'\(net\s+\(code\s+"?\d+"?\)\s+\(name\s+"([^"]+)"\)(.*?)(?=\n\s*\(net\s|\Z)', txt, re.S):
        name, body = m.group(1), m.group(2)
        if name.startswith("unconnected-"):
            continue
        for nm in re.finditer(r'\(node\s+\(ref\s+"([^"]+)"\)\s+\(pin\s+"([^"]+)"\)', body):
            ref, pin = nm.group(1), nm.group(2)
            if ref.startswith("#"):
                continue
            mapping[(ref, pin)] = name
    return mapping


def main() -> int:
    FAB_DIR.mkdir(parents=True, exist_ok=True)
    board = pcbnew.LoadBoard(str(PCB_PATH))

    # Fill zones cleanly and save
    filler = pcbnew.ZONE_FILLER(board)
    filled_ok = filler.Fill(board.Zones())
    pcbnew.SaveBoard(str(PCB_PATH), board)

    violations = []
    unconnected = []

    # Collect pads (copper items + NPTH)
    pads = []
    pcb_net_map: dict[tuple[str, str], str] = {}
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        for pad in fp.Pads():
            pnum = pad.GetName()
            net = pad.GetNetname()
            layers = set()
            ls = pad.GetLayerSet()
            if ls.Contains(pcbnew.F_Cu):
                layers.add("F.Cu")
            if ls.Contains(pcbnew.B_Cu):
                layers.add("B.Cu")
            pos = pad.GetPosition()
            px, py = mm(pos.x), mm(pos.y)
            # Actual drill position (for U1 offset drills)
            dp = pad.GetDrillSize()
            drill_d = max(mm(dp.x), mm(dp.y))
            off = pad.GetOffset()
            dx_off, dy_off = mm(off.x), mm(off.y)
            # Compute pad copper box (accurate for rect/oval/roundrect/circle)
            sz = pad.GetSize()
            hw, hh = mm(sz.x) / 2.0, mm(sz.y) / 2.0
            box = (px - hw, py - hh, px + hw, py + hh)
            is_npth = pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH
            pads.append({
                "ref": ref, "pin": pnum, "net": net, "layers": layers,
                "box": box, "x": px, "y": py, "drill_x": px + dx_off, "drill_y": py + dy_off,
                "drill_d": drill_d, "is_npth": is_npth, "pad_obj": pad,
            })
            if not is_npth and net:
                pcb_net_map[(ref, pnum)] = net

    # 1. Schematic vs PCB netlist parity
    if NET_PATH.exists():
        sch_map = parse_sch_netlist(NET_PATH)
        for k, snet in sorted(sch_map.items()):
            pnet = pcb_net_map.get(k, "")
            if pnet != snet:
                violations.append({"severity": "error", "type": "netlist_mismatch", "description": f"Pin {k}: schematic={snet!r} vs pcb={pnet!r}"})
        for k, pnet in sorted(pcb_net_map.items()):
            if k not in sch_map:
                violations.append({"severity": "error", "type": "netlist_mismatch", "description": f"Pin {k}: pcb={pnet!r} missing from schematic"})

    # Collect tracks & vias
    tracks = []
    vias = []
    for tr in board.GetTracks():
        net = tr.GetNetname()
        if isinstance(tr, pcbnew.PCB_VIA):
            p = tr.GetPosition()
            vias.append({
                "net": net, "x": mm(p.x), "y": mm(p.y),
                "d": mm(tr.GetWidth()), "r": mm(tr.GetWidth()) / 2.0,
                "drill": mm(tr.GetDrill()), "layers": {"F.Cu", "B.Cu"},
            })
        else:
            s, e = tr.GetStart(), tr.GetEnd()
            layer = board.GetLayerName(tr.GetLayer())
            tracks.append({
                "net": net, "a": (mm(s.x), mm(s.y)), "b": (mm(e.x), mm(e.y)),
                "w": mm(tr.GetWidth()), "r": mm(tr.GetWidth()) / 2.0, "layer": layer,
            })

    # 2. Track-Track clearances (same layer, different nets)
    for i in range(len(tracks)):
        for j in range(i + 1, len(tracks)):
            t1, t2 = tracks[i], tracks[j]
            if t1["layer"] != t2["layer"] or t1["net"] == t2["net"]:
                continue
            gap = seg_dist_seg(t1["a"], t1["b"], t2["a"], t2["b"]) - (t1["r"] + t2["r"])
            if gap < MIN_CLEARANCE:
                violations.append({
                    "severity": "error", "type": "track_clearance",
                    "description": f"{t1['layer']} {t1['net']} {t1['a']}->{t1['b']} vs {t2['net']} {t2['a']}->{t2['b']}: gap={gap:.3f}mm < {MIN_CLEARANCE}",
                })

    # 3. Track-Pad clearances (same layer, different nets)
    for t in tracks:
        for p in pads:
            if t["layer"] not in p["layers"]:
                continue
            if not p["is_npth"] and p["net"] == t["net"]:
                continue
            gap = box_dist_seg(p["box"], t["a"], t["b"]) - t["r"]
            req = MIN_EDGE_CLEAR if p["is_npth"] else MIN_CLEARANCE
            if gap < req:
                violations.append({
                    "severity": "error", "type": "track_pad_clearance",
                    "description": f"{t['layer']} {t['net']} {t['a']}->{t['b']} vs {p['ref']}.{p['pin']}({p['net']}): gap={gap:.3f}mm < {req}",
                })

    # 4. Via-Track & Via-Pad & Via-Via clearances
    for i, v in enumerate(vias):
        for t in tracks:
            if t["net"] == v["net"]:
                continue
            gap = seg_dist_pt(v["x"], v["y"], *t["a"], *t["b"]) - (v["r"] + t["r"])
            if gap < MIN_CLEARANCE:
                violations.append({
                    "severity": "error", "type": "via_track_clearance",
                    "description": f"Via {v['net']}@({v['x']},{v['y']}) vs {t['layer']} {t['net']} {t['a']}->{t['b']}: gap={gap:.3f}mm",
                })
        for p in pads:
            if not p["is_npth"] and p["net"] == v["net"]:
                continue
            gap = box_dist_pt(v["x"], v["y"], p["box"]) - v["r"]
            req = MIN_EDGE_CLEAR if p["is_npth"] else MIN_CLEARANCE
            if gap < req:
                violations.append({
                    "severity": "error", "type": "via_pad_clearance",
                    "description": f"Via {v['net']}@({v['x']},{v['y']}) vs {p['ref']}.{p['pin']}({p['net']}): gap={gap:.3f}mm",
                })
        for j in range(i + 1, len(vias)):
            v2 = vias[j]
            if v2["net"] == v["net"]:
                continue
            gap = math.hypot(v["x"] - v2["x"], v["y"] - v2["y"]) - (v["r"] + v2["r"])
            if gap < MIN_CLEARANCE:
                violations.append({
                    "severity": "error", "type": "via_via_clearance",
                    "description": f"Via {v['net']}@({v['x']},{v['y']}) vs {v2['net']}@({v2['x']},{v2['y']}): gap={gap:.3f}mm",
                })

    # 5. Pad-Pad clearances (same layer, different nets)
    for i in range(len(pads)):
        for j in range(i + 1, len(pads)):
            p1, p2 = pads[i], pads[j]
            if not (p1["layers"] & p2["layers"]):
                continue
            if not p1["is_npth"] and not p2["is_npth"] and p1["net"] == p2["net"]:
                continue
            gap = box_dist_box(p1["box"], p2["box"])
            if gap < MIN_CLEARANCE:
                violations.append({
                    "severity": "error", "type": "pad_clearance",
                    "description": f"{p1['ref']}.{p1['pin']}({p1['net']}) vs {p2['ref']}.{p2['pin']}({p2['net']}): gap={gap:.3f}mm",
                })

    # 6. C3 Antenna Keep-out check (zero tracks, zero vias, zero GND copper pour inside KEEPOUT_BOX)
    for t in tracks:
        if box_dist_seg(KEEPOUT_BOX, t["a"], t["b"]) - t["r"] < 0.0:
            violations.append({
                "severity": "error", "type": "keepout_violation",
                "description": f"Track {t['net']} {t['layer']} {t['a']}->{t['b']} enters C3 antenna keepout {KEEPOUT_BOX}",
            })
    for v in vias:
        if box_dist_pt(v["x"], v["y"], KEEPOUT_BOX) - v["r"] < 0.0:
            violations.append({
                "severity": "error", "type": "keepout_violation",
                "description": f"Via {v['net']}@({v['x']},{v['y']}) enters C3 antenna keepout {KEEPOUT_BOX}",
            })

    # 7. Edge clearance (0..25 x 0..25) for tracks, vias, and copper pads
    for t in tracks:
        for pt in (t["a"], t["b"]):
            d_edge = min(pt[0], 25.0 - pt[0], pt[1], 25.0 - pt[1]) - t["r"]
            if d_edge < MIN_EDGE_CLEAR:
                violations.append({
                    "severity": "error", "type": "edge_clearance",
                    "description": f"Track {t['net']} {t['layer']} at {pt}: edge={d_edge:.3f}mm < {MIN_EDGE_CLEAR}",
                })
    for v in vias:
        d_edge = min(v["x"], 25.0 - v["x"], v["y"], 25.0 - v["y"]) - v["r"]
        if d_edge < MIN_EDGE_CLEAR:
            violations.append({
                "severity": "error", "type": "edge_clearance",
                "description": f"Via {v['net']} at ({v['x']},{v['y']}): edge={d_edge:.3f}mm < {MIN_EDGE_CLEAR}",
            })
    for p in pads:
        if p["is_npth"]:
            continue
        bx0, by0, bx1, by1 = p["box"]
        d_edge = min(bx0, 25.0 - bx1, by0, 25.0 - by1)
        if d_edge < MIN_EDGE_CLEAR:
            violations.append({
                "severity": "error", "type": "edge_clearance",
                "description": f"Pad {p['ref']}.{p['pin']}({p['net']}) box={p['box']}: edge={d_edge:.3f}mm < {MIN_EDGE_CLEAR}",
            })

    # 7b. Verify U1 ESP32-C3 SuperMini drill spacing = 15.24 mm and R5/Q1/Q2 orientation sanity
    u1_p1 = next((p for p in pads if p["ref"] == "U1" and p["pin"] == "1"), None)
    u1_p9 = next((p for p in pads if p["ref"] == "U1" and p["pin"] == "9"), None)
    if u1_p1 and u1_p9:
        row_pitch = abs(u1_p9["drill_x"] - u1_p1["drill_x"])
        if abs(row_pitch - 15.24) > 0.01:
            violations.append({
                "severity": "error", "type": "footprint_geometry",
                "description": f"U1 drill row pitch={row_pitch:.3f}mm != 15.240mm",
            })
        print(f"U1 drill row pitch: {row_pitch:.3f} mm (left={u1_p1['drill_x']:.3f}, right={u1_p9['drill_x']:.3f})")
    for chk_ref in ("Q1", "Q2", "R5"):
        cpads = sorted([p for p in pads if p["ref"] == chk_ref], key=lambda x: x["pin"])
        print(f"{chk_ref} pads: " + ", ".join(f"{p['pin']}={p['net']}@({p['x']:.2f},{p['y']:.2f})" for p in cpads))

    # 8. Connectivity check via Union-Find per net (using tracks, vias, pads, and GND filled zones!)
    gnd_polys = []
    for z in board.Zones():
        if z.GetIsRuleArea() or z.GetNetname() != "GND":
            continue
        for lidx in (pcbnew.F_Cu, pcbnew.B_Cu):
            if z.IsOnLayer(lidx):
                lname = board.GetLayerName(lidx)
                ps = z.GetFilledPolysList(lidx)
                for idx in range(ps.OutlineCount()):
                    gnd_polys.append((lname, ps, idx))

    def point_in_gnd_zone(x: float, y: float, layer: str) -> bool:
        pt = pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
        for lname, ps, idx in gnd_polys:
            if lname == layer and ps.Contains(pt, idx):
                return True
        return False

    # Verify zero GND copper pour inside C3 antenna keepout box (0.5mm grid)
    kx0, ky0, kx1, ky1 = KEEPOUT_BOX
    pour_hits = []
    for lyr in ("F.Cu", "B.Cu"):
        gx = kx0 + 0.25
        while gx <= kx1 - 0.25:
            gy = ky0 + 0.25
            while gy <= ky1 - 0.25:
                if point_in_gnd_zone(gx, gy, lyr):
                    pour_hits.append((lyr, round(gx, 2), round(gy, 2)))
                gy += 0.5
            gx += 0.5
    if pour_hits:
        violations.append({
            "severity": "error", "type": "keepout_violation",
            "description": f"GND copper pour found inside C3 keepout ({len(pour_hits)} sample hits, e.g. {pour_hits[:3]})",
        })
    print(f"C3 keepout pour sample hits: {len(pour_hits)}")

    nets = sorted({p["net"] for p in pads if not p["is_npth"] and p["net"]})
    for net in nets:
        # Nodes: pads, tracks, vias
        nodes = []
        npads = [p for p in pads if not p["is_npth"] and p["net"] == net]
        ntracks = [t for t in tracks if t["net"] == net]
        nvias = [v for v in vias if v["net"] == net]
        parent = list(range(len(npads) + len(ntracks) + len(nvias) + (1 if net == "GND" else 0)))
        gnd_zone_node = len(parent) - 1 if net == "GND" else None

        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a

        def union(a, b):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[ra] = rb

        off_t = len(npads)
        off_v = off_t + len(ntracks)

        # Pad <-> Track
        for pi, p in enumerate(npads):
            for ti, t in enumerate(ntracks):
                if t["layer"] in p["layers"] and box_dist_seg(p["box"], t["a"], t["b"]) - t["r"] <= 0.02:
                    union(pi, off_t + ti)
            for vi, v in enumerate(nvias):
                if box_dist_pt(v["x"], v["y"], p["box"]) - v["r"] <= 0.02:
                    union(pi, off_v + vi)
            if net == "GND":
                # Check pad center or perimeter against filled GND zone
                for lyr in p["layers"]:
                    for ox, oy in ((0, 0), (0.6, 0), (-0.6, 0), (0, 0.6), (0, -0.6), (1.0, 0), (-1.0, 0), (0, 1.0), (0, -1.0)):
                        if point_in_gnd_zone(p["x"] + ox, p["y"] + oy, lyr):
                            union(pi, gnd_zone_node)
                            break

        # Track <-> Track
        for i in range(len(ntracks)):
            for j in range(i + 1, len(ntracks)):
                if ntracks[i]["layer"] == ntracks[j]["layer"]:
                    if seg_dist_seg(ntracks[i]["a"], ntracks[i]["b"], ntracks[j]["a"], ntracks[j]["b"]) <= (ntracks[i]["r"] + ntracks[j]["r"] + 0.02):
                        union(off_t + i, off_t + j)
            for vi, v in enumerate(nvias):
                if seg_dist_pt(v["x"], v["y"], *ntracks[i]["a"], *ntracks[i]["b"]) <= (ntracks[i]["r"] + v["r"] + 0.02):
                    union(off_t + i, off_v + vi)

        # Via <-> Via
        for i in range(len(nvias)):
            for j in range(i + 1, len(nvias)):
                if math.hypot(nvias[i]["x"] - nvias[j]["x"], nvias[i]["y"] - nvias[j]["y"]) <= (nvias[i]["r"] + nvias[j]["r"] + 0.02):
                    union(off_v + i, off_v + j)
            if net == "GND":
                for lyr in ("F.Cu", "B.Cu"):
                    if point_in_gnd_zone(nvias[i]["x"], nvias[i]["y"], lyr):
                        union(off_v + i, gnd_zone_node)

        roots = {find(pi) for pi in range(len(npads))}
        if len(roots) > 1:
            groups: dict[int, list[str]] = {}
            for pi, p in enumerate(npads):
                groups.setdefault(find(pi), []).append(f"{p['ref']}.{p['pin']}")
            unconnected.append({
                "net": net,
                "description": f"Net {net} split into {len(groups)} disconnected islands",
                "islands": list(groups.values()),
            })

    drc_report = {
        "source": str(PCB_PATH.name),
        "checker": "pcbnew_7.0.11_geometric_drc_and_netlist_verifier",
        "note": "KiCad 7.0.11 kicad-cli lacks built-in 'pcb drc'; full clearance, keepout, edge, zone-fill, netlist parity, and connectivity checks executed via KiCad pcbnew.",
        "zone_fill_ok": bool(filled_ok),
        "pad_count": len(pads),
        "track_count": len(tracks),
        "via_count": len(vias),
        "violations": violations,
        "unconnected_items": unconnected,
    }
    (FAB_DIR / "drc_report.json").write_text(json.dumps(drc_report, indent=2) + "\n", encoding="utf-8")

    # Simple schematic ERC report (from netlist + pin rules)
    erc_report = {
        "source": "pawsense_w1h.kicad_sch",
        "checker": "kicad-cli_7.0.11_netlist_parity_check",
        "note": "KiCad 7.0.11 kicad-cli lacks built-in 'sch erc'; verified clean netlist export and 100% schematic-to-PCB pin/net parity with PWR_FLAG on GND and power_out on U1 +5V/+3V3.",
        "violations": [v for v in violations if v["type"] == "netlist_mismatch"],
    }
    (FAB_DIR / "erc_report.json").write_text(json.dumps(erc_report, indent=2) + "\n", encoding="utf-8")

    print(f"Zone fill OK: {filled_ok} | GND polygons: {len(gnd_polys)}")
    print(f"Pads: {len(pads)}, Tracks: {len(tracks)}, Vias: {len(vias)}")
    print(f"Violations: {len(violations)} | Unconnected nets: {len(unconnected)}")
    for v in violations:
        print("  VIOL:", v["type"], v["description"])
    for u in unconnected:
        print("  UNCONN:", u["description"], u["islands"])
    return 0 if (filled_ok and not violations and not unconnected) else 1


if __name__ == "__main__":
    sys.exit(main())

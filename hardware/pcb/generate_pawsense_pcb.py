#!/usr/bin/env python3
"""Programmatically generate the KiCad 7 PCB project for PawSense AI (W1-H).

Generates:
  - pawsense_w1h.kicad_pro (JLCPCB 2-layer DRC constraints)
  - pawsense_w1h.kicad_sch (complete schematic with embedded lib_symbols + PWR_FLAG)
  - pawsense_w1h.kicad_pcb (25.0 x 25.0 mm 2-layer carrier PCB, routed & keepout-protected)

Coordinate mapping to W1-H enclosure (right-handed, verified):
  X_world = 27.5 - X_kicad   (X_kicad = 23.25 J_TW/J_IR sits above Left wall TW210 XH4P!)
  Y_world =  1.2 + Y_kicad   (Y_kicad = 0 USB-C faces Front -Y; Y_kicad = 22.5 C3 faces Rear +Y)
  Z_world = 26.2 (B.Cu), 27.8 (F.Cu)
"""

from __future__ import annotations

import json
import math
import pathlib
import uuid

OUT_DIR = pathlib.Path(__file__).resolve().parent


def uid(name: str) -> str:
    """Deterministic UUID5 so regenerating produces clean minimal diffs."""
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"pawsense.w1h.{name}"))


# ---------------------------------------------------------------------------
# Project file (.kicad_pro)
# ---------------------------------------------------------------------------
def build_kicad_pro() -> dict:
    return {
        "board": {
            "3dviewports": [],
            "design_settings": {
                "defaults": {
                    "board_outline_line_width": 0.1,
                    "copper_line_width": 0.25,
                    "copper_text_size_h": 1.0,
                    "copper_text_size_v": 1.0,
                    "copper_text_thickness": 0.15,
                    "silk_line_width": 0.12,
                    "silk_text_size_h": 0.8,
                    "silk_text_size_v": 0.8,
                    "silk_text_thickness": 0.12,
                },
                "rules": {
                    "min_clearance": 0.15,
                    "min_copper_edge_clearance": 0.3,
                    "min_hole_clearance": 0.2,
                    "min_hole_to_hole": 0.25,
                    "min_microvia_diameter": 0.2,
                    "min_microvia_drill": 0.1,
                    "min_resolved_spokes": 1,
                    "min_silk_clearance": 0.0,
                    "min_text_height": 0.6,
                    "min_text_thickness": 0.08,
                    "min_through_hole_diameter": 0.3,
                    "min_track_width": 0.15,
                    "min_via_annular_width": 0.13,
                    "min_via_diameter": 0.45,
                    "solder_mask_clearance": 0.05,
                    "solder_mask_min_width": 0.0,
                },
            },
            "layer_presets": [],
            "viewports": [],
        },
        "boards": [],
        "cvpcb": {"equivalence_files": []},
        "erc": {
            "erc_exclusions": [],
            "meta": {"version": 0},
            "pin_map": [
                [0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 2],
                [0, 2, 0, 1, 0, 0, 1, 0, 2, 2, 2, 2],
                [0, 0, 0, 0, 0, 0, 1, 0, 1, 0, 1, 2],
                [0, 1, 0, 0, 0, 0, 1, 1, 2, 1, 1, 2],
                [0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 2],
                [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 2],
                [1, 1, 1, 1, 1, 0, 1, 1, 1, 1, 1, 2],
                [0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0, 2],
                [0, 2, 1, 2, 0, 0, 1, 0, 2, 2, 2, 2],
                [0, 2, 0, 1, 0, 0, 1, 0, 2, 0, 0, 2],
                [0, 2, 1, 1, 0, 0, 1, 0, 2, 0, 0, 2],
                [2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2],
            ],
            "rule_severities": {
                "bus_definition_conflict": "error",
                "bus_entry_needed": "error",
                "bus_to_bus_conflict": "error",
                "bus_to_net_conflict": "error",
                "conflicting_netclasses": "error",
                "different_unit_footprint": "error",
                "different_unit_net": "error",
                "duplicate_reference": "error",
                "duplicate_sheet_names_in_same_hierarchy": "error",
                "endpoint_off_grid": "warning",
                "extra_units": "error",
                "global_label_dangling": "warning",
                "hier_label_mismatch": "error",
                "label_dangling": "error",
                "lib_symbol_issues": "warning",
                "missing_bidi_pin": "warning",
                "missing_input_pin": "warning",
                "missing_power_pin": "error",
                "missing_unit": "warning",
                "multiple_net_names": "warning",
                "net_not_bus_member": "warning",
                "no_connect_connected": "warning",
                "no_connect_dangling": "warning",
                "pin_not_connected": "error",
                "pin_not_driven": "error",
                "pin_to_pin": "warning",
                "power_pin_not_driven": "error",
                "similar_labels": "warning",
                "simulation_model_issue": "ignore",
                "single_global_label": "ignore",
                "unannotated": "error",
                "unit_value_mismatch": "error",
                "unresolved_variable": "error",
                "wire_dangling": "error",
            },
        },
        "libraries": {"pinned_footprint_libs": [], "pinned_symbol_libs": []},
        "meta": {"filename": "pawsense_w1h.kicad_pro", "version": 1},
        "net_settings": {
            "classes": [
                {
                    "bus_width": 12,
                    "clearance": 0.2,
                    "diff_pair_gap": 0.25,
                    "diff_pair_via_gap": 0.25,
                    "diff_pair_width": 0.2,
                    "line_style": 0,
                    "microvia_diameter": 0.3,
                    "microvia_drill": 0.1,
                    "name": "Default",
                    "pcb_color": "rgba(0, 0, 0, 0.000)",
                    "schematic_color": "rgba(0, 0, 0, 0.000)",
                    "track_width": 0.25,
                    "via_diameter": 0.6,
                    "via_drill": 0.3,
                    "wire_width": 6,
                }
            ],
            "meta": {"version": 3},
            "net_colors": None,
            "netclass_assignments": None,
            "netclass_patterns": [],
        },
        "pcbnew": {
            "last_paths": {"gencad": "", "idf": "", "netlist": "", "specctra_dsn": "", "step": "", "vrml": ""},
            "page_layout_descr_file": "",
        },
        "schematic": {
            "annotate_start_num": 0,
            "drawing": {
                "dashed_lines_dash_length_ratio": 12.0,
                "dashed_lines_gap_length_ratio": 3.0,
                "default_line_thickness": 6.0,
                "default_text_size": 50.0,
                "field_names": [],
                "intersheets_ref_own_page": False,
                "intersheets_ref_prefix": "",
                "intersheets_ref_short": False,
                "intersheets_ref_show": False,
                "intersheets_ref_suffix": "",
                "junction_size_choice": 3,
                "label_size_ratio": 0.375,
                "pin_symbol_size": 25.0,
                "text_offset_ratio": 0.15,
            },
            "legacy_lib_dir": "",
            "legacy_lib_list": [],
            "meta": {"version": 1},
            "net_format_name": "",
            "ngspice": {"fix_include_paths": True, "fix_passive_vals": False, "meta": {"version": 0}, "model_mode": 0, "workbook_filename": ""},
            "page_layout_descr_file": "",
            "plot_directory": "",
            "spice_current_sheet_as_root": False,
            "spice_external_command": "spice \"%I\"",
            "spice_model_current_sheet_as_root": True,
            "subpart_first_id": 65,
            "subpart_id_separator": 0,
        },
        "sheets": [[uid("sheet_root"), "Root"]],
        "text_variables": {},
    }


# ---------------------------------------------------------------------------
# Schematic (.kicad_sch) — KiCad 7 S-expression with embedded lib_symbols
# ---------------------------------------------------------------------------
def _sym_pin(ptype: str, x: float, y: float, angle: float, length: float, name: str, num: str) -> str:
    return (
        f'      (pin {ptype} line (at {x:.2f} {y:.2f} {angle:.0f}) (length {length:.2f})\n'
        f'        (name "{name}" (effects (font (size 1.27 1.27))))\n'
        f'        (number "{num}" (effects (font (size 1.27 1.27))))\n'
        f'      )'
    )


def build_lib_symbols() -> str:
    syms = []

    # 1. ESP32-C3_SuperMini (16 pins)
    left_pins = [
        ("1", "GPIO5", "bidirectional", -12.7, 8.89),
        ("2", "GPIO6", "bidirectional", -12.7, 6.35),
        ("3", "GPIO7", "bidirectional", -12.7, 3.81),
        ("4", "GPIO8", "bidirectional", -12.7, 1.27),
        ("5", "GPIO9", "bidirectional", -12.7, -1.27),
        ("6", "GPIO10", "bidirectional", -12.7, -3.81),
        ("7", "GPIO20", "bidirectional", -12.7, -6.35),
        ("8", "GPIO21", "bidirectional", -12.7, -8.89),
    ]
    right_pins = [
        ("9", "5V", "power_out", 12.7, 8.89),
        ("10", "GND", "power_in", 12.7, 6.35),
        ("11", "3V3", "power_out", 12.7, 3.81),
        ("12", "GPIO4", "bidirectional", 12.7, 1.27),
        ("13", "GPIO3", "bidirectional", 12.7, -1.27),
        ("14", "GPIO2", "bidirectional", 12.7, -3.81),
        ("15", "GPIO1", "bidirectional", 12.7, -6.35),
        ("16", "GPIO0", "bidirectional", 12.7, -8.89),
    ]
    pstr = "\n".join(
        [_sym_pin(pt, x, y, 0, 2.54, nm, nu) for nu, nm, pt, x, y in left_pins]
        + [_sym_pin(pt, x, y, 180, 2.54, nm, nu) for nu, nm, pt, x, y in right_pins]
    )
    syms.append(f'''    (symbol "PawSense:ESP32-C3_SuperMini" (in_bom yes) (on_board yes)
      (property "Reference" "U" (at 0 13.97 0) (effects (font (size 1.27 1.27))))
      (property "Value" "ESP32-C3_SuperMini" (at 0 -13.97 0) (effects (font (size 1.27 1.27))))
      (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
      (property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
      (symbol "ESP32-C3_SuperMini_0_1"
        (rectangle (start -10.16 11.43) (end 10.16 -11.43) (stroke (width 0.254) (type default)) (fill (type background)))
      )
      (symbol "ESP32-C3_SuperMini_1_1"
{pstr}
      )
    )''')

    # 2. BSS138 (SOT-23-3: 1=G, 2=S, 3=D)
    syms.append('''    (symbol "PawSense:BSS138" (in_bom yes) (on_board yes)
      (property "Reference" "Q" (at 0 6.35 0) (effects (font (size 1.27 1.27))))
      (property "Value" "BSS138" (at 0 -6.35 0) (effects (font (size 1.27 1.27))))
      (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
      (property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
      (symbol "BSS138_0_1"
        (rectangle (start -3.81 3.81) (end 3.81 -3.81) (stroke (width 0.254) (type default)) (fill (type background)))
      )
      (symbol "BSS138_1_1"
        (pin input line (at -6.35 0 0) (length 2.54) (name "G" (effects (font (size 1.27 1.27)))) (number "1" (effects (font (size 1.27 1.27)))))
        (pin passive line (at 6.35 -2.54 180) (length 2.54) (name "S" (effects (font (size 1.27 1.27)))) (number "2" (effects (font (size 1.27 1.27)))))
        (pin passive line (at 6.35 2.54 180) (length 2.54) (name "D" (effects (font (size 1.27 1.27)))) (number "3" (effects (font (size 1.27 1.27)))))
      )
    )''')

    # 3. Resistor (2 passive pins)
    syms.append('''    (symbol "PawSense:R" (pin_numbers hide) (pin_names (offset 0)) (in_bom yes) (on_board yes)
      (property "Reference" "R" (at 0 2.54 0) (effects (font (size 1.27 1.27))))
      (property "Value" "R" (at 0 -2.54 0) (effects (font (size 1.27 1.27))))
      (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
      (property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
      (symbol "R_0_1"
        (rectangle (start -2.54 1.016) (end 2.54 -1.016) (stroke (width 0.254) (type default)) (fill (type none)))
      )
      (symbol "R_1_1"
        (pin passive line (at -5.08 0 0) (length 2.54) (name "~" (effects (font (size 1.27 1.27)))) (number "1" (effects (font (size 1.27 1.27)))))
        (pin passive line (at 5.08 0 180) (length 2.54) (name "~" (effects (font (size 1.27 1.27)))) (number "2" (effects (font (size 1.27 1.27)))))
      )
    )''')

    # 4. Capacitor (2 passive pins)
    syms.append('''    (symbol "PawSense:C" (pin_numbers hide) (pin_names (offset 0)) (in_bom yes) (on_board yes)
      (property "Reference" "C" (at 0 2.54 0) (effects (font (size 1.27 1.27))))
      (property "Value" "C" (at 0 -2.54 0) (effects (font (size 1.27 1.27))))
      (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
      (property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
      (symbol "C_0_1"
        (polyline (pts (xy -0.762 -1.778) (xy -0.762 1.778)) (stroke (width 0.4) (type default)) (fill (type none)))
        (polyline (pts (xy 0.762 -1.778) (xy 0.762 1.778)) (stroke (width 0.4) (type default)) (fill (type none)))
      )
      (symbol "C_1_1"
        (pin passive line (at -5.08 0 0) (length 4.318) (name "~" (effects (font (size 1.27 1.27)))) (number "1" (effects (font (size 1.27 1.27)))))
        (pin passive line (at 5.08 0 180) (length 4.318) (name "~" (effects (font (size 1.27 1.27)))) (number "2" (effects (font (size 1.27 1.27)))))
      )
    )''')

    # 5. Connectors: Conn_3, Conn_4, Conn_5
    for n, labels in [
        (3, ["3V3", "GND", "OUT"]),
        (4, ["GND", "5V", "A_TX", "B_RX"]),
        (5, ["3V3", "GND", "OT1", "RX", "OT2"]),
    ]:
        y_top = (n - 1) * 1.27
        h_half = n * 1.27 + 1.27
        pins = "\n".join(
            _sym_pin("passive", -7.62, y_top - i * 2.54, 0, 2.54, labels[i], str(i + 1))
            for i in range(n)
        )
        syms.append(f'''    (symbol "PawSense:Conn_{n}" (in_bom yes) (on_board yes)
      (property "Reference" "J" (at 0 {h_half + 2.54:.2f} 0) (effects (font (size 1.27 1.27))))
      (property "Value" "Conn_{n}" (at 0 {-h_half - 2.54:.2f} 0) (effects (font (size 1.27 1.27))))
      (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
      (property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
      (symbol "Conn_{n}_0_1"
        (rectangle (start -5.08 {h_half:.2f}) (end 5.08 {-h_half:.2f}) (stroke (width 0.254) (type default)) (fill (type background)))
      )
      (symbol "Conn_{n}_1_1"
{pins}
      )
    )''')

    # 6. TestPoint (1 passive pin)
    syms.append('''    (symbol "PawSense:TestPoint" (pin_numbers hide) (pin_names (offset 0) hide) (in_bom yes) (on_board yes)
      (property "Reference" "TP" (at 0 3.0 0) (effects (font (size 1.27 1.27))))
      (property "Value" "TP" (at 0 -2.5 0) (effects (font (size 1.27 1.27))))
      (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
      (property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
      (symbol "TestPoint_0_1"
        (circle (center 0 0.762) (radius 0.762) (stroke (width 0.254) (type default)) (fill (type none)))
      )
      (symbol "TestPoint_1_1"
        (pin passive line (at 0 -2.54 90) (length 2.54) (name "1" (effects (font (size 1.27 1.27)))) (number "1" (effects (font (size 1.27 1.27)))))
      )
    )''')

    # 7. MountingHole (mechanical, no pins)
    syms.append('''    (symbol "PawSense:MountingHole" (in_bom no) (on_board yes)
      (property "Reference" "H" (at 0 3.0 0) (effects (font (size 1.27 1.27))))
      (property "Value" "M2_NPTH" (at 0 -3.0 0) (effects (font (size 1.27 1.27))))
      (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
      (property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
      (symbol "MountingHole_0_1"
        (circle (center 0 0) (radius 1.27) (stroke (width 0.508) (type default)) (fill (type none)))
      )
    )''')

    # 8. PWR_FLAG (drives GND power_in cleanly for ERC)
    syms.append('''    (symbol "power:PWR_FLAG" (power) (pin_numbers hide) (pin_names (offset 0) hide) (in_bom yes) (on_board yes)
      (property "Reference" "#FLG" (at 0 1.905 0) (effects (font (size 1.27 1.27)) hide))
      (property "Value" "PWR_FLAG" (at 0 3.81 0) (effects (font (size 1.27 1.27))))
      (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
      (property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
      (symbol "PWR_FLAG_0_1"
        (polyline (pts (xy 0 0) (xy 0 1.27) (xy -1.016 1.905) (xy 0 2.54) (xy 1.016 1.905) (xy 0 1.27)) (stroke (width 0) (type default)) (fill (type none)))
      )
      (symbol "PWR_FLAG_1_1"
        (pin power_out line (at 0 0 90) (length 0) (name "pwr" (effects (font (size 1.27 1.27)))) (number "1" (effects (font (size 1.27 1.27)))))
      )
    )''')

    return "\n".join(syms)


def build_kicad_sch() -> str:
    root_uuid = uid("sch_root")
    instances = []
    wires = []
    labels = []
    no_connects = []

    def add_inst(lib_id: str, ref: str, val: str, fp: str, x: float, y: float, pins: list[str], lcsc: str = "", in_bom: str = "yes", ref_dy: float = -7.62, val_dy: float = 7.62) -> None:
        inst_uuid = uid(f"inst_{ref}")
        pin_lines = "\n".join(f'    (pin "{p}" (uuid "{uid(f"pin_{ref}_{p}")}"))' for p in pins)
        lcsc_prop = (
            f'\n    (property "LCSC" "{lcsc}" (at {x:.2f} {y:.2f} 0) (effects (font (size 1.27 1.27)) hide))'
            if lcsc
            else ""
        )
        instances.append(f'''  (symbol (lib_id "{lib_id}") (at {x:.2f} {y:.2f} 0) (unit 1)
    (in_bom {in_bom}) (on_board yes) (dnp no)
    (uuid "{inst_uuid}")
    (property "Reference" "{ref}" (at {x:.2f} {y + ref_dy:.2f} 0) (effects (font (size 1.27 1.27))))
    (property "Value" "{val}" (at {x:.2f} {y + val_dy:.2f} 0) (effects (font (size 1.27 1.27))))
    (property "Footprint" "{fp}" (at {x:.2f} {y:.2f} 0) (effects (font (size 1.27 1.27)) hide))
    (property "Datasheet" "" (at {x:.2f} {y:.2f} 0) (effects (font (size 1.27 1.27)) hide)){lcsc_prop}
{pin_lines}
    (instances
      (project "pawsense_w1h"
        (path "/{root_uuid}" (reference "{ref}") (unit 1))
      )
    )
  )''')

    def add_net_stub(px: float, py: float, dx: float, dy: float, net: str, angle: float) -> None:
        ex, ey = px + dx, py + dy
        wires.append(
            f'  (wire (pts (xy {px:.2f} {py:.2f}) (xy {ex:.2f} {ey:.2f})) (stroke (width 0) (type default)) (uuid "{uid(f"w_{px}_{py}_{net}")}"))'
        )
        just = "left" if angle == 0 else ("right" if angle == 180 else "left")
        labels.append(
            f'  (global_label "{net}" (shape bidirectional) (at {ex:.2f} {ey:.2f} {angle:.0f}) (effects (font (size 1.016 1.016)) (justify {just})) (uuid "{uid(f"l_{ex}_{ey}_{net}")}"))'
        )

    def add_nc(px: float, py: float) -> None:
        no_connects.append(f'  (no_connect (at {px:.2f} {py:.2f}) (uuid "{uid(f"nc_{px}_{py}")}"))')

    # U1: ESP32-C3 SuperMini at (88.90, 63.50)
    ux, uy = 88.90, 63.50
    add_inst("PawSense:ESP32-C3_SuperMini", "U1", "ESP32-C3_SuperMini", "PawSense:ESP32C3_SuperMini_Dual", ux, uy, [str(i) for i in range(1, 17)], ref_dy=-13.97, val_dy=13.97)
    u1_left = [
        (8.89, "ODOR_RX_3V3"), (6.35, "MMW_TX"), (3.81, "MMW_RX"), (1.27, None),
        (-1.27, None), (-3.81, "MMW_OT2"), (-6.35, None), (-8.89, None),
    ]
    for ly, net in u1_left:
        px, py = ux - 12.7, uy - ly
        if net:
            add_net_stub(px, py, -7.62, 0, net, 180)
        else:
            add_nc(px, py)
    u1_right = [
        (8.89, "+5V"), (6.35, "GND"), (3.81, "+3V3"), (1.27, "ODOR_TX_3V3"),
        (-1.27, "IR_IN_3V3"), (-3.81, None), (-6.35, None), (-8.89, None),
    ]
    for ly, net in u1_right:
        px, py = ux + 12.7, uy - ly
        if net:
            add_net_stub(px, py, 7.62, 0, net, 0)
        else:
            add_nc(px, py)

    # PWR_FLAG for GND (U1 provides power_out for +5V and +3V3)
    add_inst("power:PWR_FLAG", "#FLG01", "PWR_FLAG", "", 88.90, 96.52, ["1"], in_bom="no", ref_dy=-5.0, val_dy=-3.81)
    add_net_stub(88.90, 96.52, 0, 5.08, "GND", 270)

    # Level shifter Q1 (Ch1: TW210 A <-> GPIO5)
    qx1, qy1 = 165.10, 53.34
    add_inst("PawSense:BSS138", "Q1", "BSS138", "Package_TO_SOT_SMD:SOT-23", qx1, qy1, ["1", "2", "3"], lcsc="C78284", ref_dy=-6.35, val_dy=6.35)
    add_net_stub(qx1 - 6.35, qy1, -5.08, 0, "+3V3", 180)
    add_net_stub(qx1 + 6.35, qy1 + 2.54, 5.08, 0, "ODOR_RX_3V3", 0)
    add_net_stub(qx1 + 6.35, qy1 - 2.54, 5.08, 0, "ODOR_TX_5V", 0)

    # Level shifter Q2 (Ch2: TW210 B <-> GPIO4, reserved)
    qx2, qy2 = 165.10, 81.28
    add_inst("PawSense:BSS138", "Q2", "BSS138", "Package_TO_SOT_SMD:SOT-23", qx2, qy2, ["1", "2", "3"], lcsc="C78284", ref_dy=-6.35, val_dy=6.35)
    add_net_stub(qx2 - 6.35, qy2, -5.08, 0, "+3V3", 180)
    add_net_stub(qx2 + 6.35, qy2 + 2.54, 5.08, 0, "ODOR_TX_3V3", 0)
    add_net_stub(qx2 + 6.35, qy2 - 2.54, 5.08, 0, "ODOR_RX_5V", 0)

    # Pull-ups R1-R4 (10k 0805) and R5 (1k 0805 IR protection)
    resistors = [
        ("R1", "10k", "C17414", 228.60, 45.72, "+3V3", "ODOR_RX_3V3"),
        ("R2", "10k", "C17414", 228.60, 60.96, "+5V", "ODOR_TX_5V"),
        ("R3", "10k", "C17414", 228.60, 76.20, "+3V3", "ODOR_TX_3V3"),
        ("R4", "10k", "C17414", 228.60, 91.44, "+5V", "ODOR_RX_5V"),
        ("R5", "1k",  "C17513", 228.60, 109.22, "IR_OUT_RAW", "IR_IN_3V3"),
    ]
    for ref, val, lcsc, rx, ry, n1, n2 in resistors:
        add_inst("PawSense:R", ref, val, "Resistor_SMD:R_0805_2012Metric", rx, ry, ["1", "2"], lcsc=lcsc, ref_dy=-3.20, val_dy=3.20)
        add_net_stub(rx - 5.08, ry, -5.08, 0, n1, 180)
        add_net_stub(rx + 5.08, ry, 5.08, 0, n2, 0)

    # Decoupling caps C1-C4 (0805)
    caps = [
        ("C1", "100nF", "C49678", 88.90, 127.00, "+3V3", "GND"),
        ("C2", "100nF", "C49678", 132.08, 127.00, "+5V", "GND"),
        ("C3", "10uF",  "C15850", 88.90, 144.78, "+3V3", "GND"),
        ("C4", "10uF",  "C15850", 132.08, 144.78, "+5V", "GND"),
    ]
    for ref, val, lcsc, cx, cy, n1, n2 in caps:
        add_inst("PawSense:C", ref, val, "Capacitor_SMD:C_0805_2012Metric", cx, cy, ["1", "2"], lcsc=lcsc, ref_dy=-3.81, val_dy=3.81)
        add_net_stub(cx - 5.08, cy, -5.08, 0, n1, 180)
        add_net_stub(cx + 5.08, cy, 5.08, 0, n2, 0)

    # Connectors: J1 (TW210 4P), J2 (LD2410S 5P), J3 (JH-2009 3P)
    conns = [
        ("PawSense:Conn_4", "J1", "TW210-D150_4P", "PawSense:PinHeader_1x04_P2.54mm", 177.80, 127.00, ["GND", "+5V", "ODOR_TX_5V", "ODOR_RX_5V"], -8.89, 8.89),
        ("PawSense:Conn_5", "J2", "HLK-LD2410S_5P", "PawSense:PinHeader_1x05_P2.54mm", 228.60, 134.62, ["+3V3", "GND", "MMW_RX", "MMW_TX", "MMW_OT2"], -10.16, 10.16),
        ("PawSense:Conn_3", "J3", "JH-2009_3P", "PawSense:PinHeader_1x03_P2.54mm", 177.80, 154.94, ["+3V3", "GND", "IR_OUT_RAW"], -7.62, 7.62),
    ]
    for lib_id, ref, val, fp, jx, jy, nets, rdy, vdy in conns:
        n = len(nets)
        add_inst(lib_id, ref, val, fp, jx, jy, [str(i + 1) for i in range(n)], ref_dy=rdy, val_dy=vdy)
        y_top = (n - 1) * 1.27
        for i, net in enumerate(nets):
            px, py = jx - 7.62, jy - (y_top - i * 2.54)
            add_net_stub(px, py, -7.62, 0, net, 180)

    # Test points TP1..TP4
    tps = [
        ("TP1", "TP_+5V", 63.50, 175.26, "+5V"),
        ("TP2", "TP_+3V3", 88.90, 175.26, "+3V3"),
        ("TP3", "TP_GND", 114.30, 175.26, "GND"),
        ("TP4", "TP_ODOR_RX", 139.70, 175.26, "ODOR_RX_3V3"),
    ]
    for ref, val, tx, ty, net in tps:
        add_inst("PawSense:TestPoint", ref, val, "TestPoint:TestPoint_Pad_D1.2mm", tx, ty, ["1"], ref_dy=-4.5, val_dy=-2.5)
        add_net_stub(tx, ty + 2.54, 0, 5.08, net, 270)

    # Mechanical mounting holes H1, H2 (clear of title block)
    add_inst("PawSense:MountingHole", "H1", "M2_NPTH", "MountingHole:MountingHole_2.2mm_M2", 45.72, 127.00, [], in_bom="no", ref_dy=-3.81, val_dy=3.81)
    add_inst("PawSense:MountingHole", "H2", "M2_NPTH", "MountingHole:MountingHole_2.2mm_M2", 45.72, 144.78, [], in_bom="no", ref_dy=-3.81, val_dy=3.81)

    return f'''(kicad_sch (version 20230121) (generator eeschema)

  (uuid "{root_uuid}")

  (paper "A4")

  (title_block
    (title "PawSense AI W1-H Carrier Board")
    (date "2026-12-30")
    (rev "1.0")
    (company "PawSense AI")
    (comment 1 "Single 25x25mm 2-layer PCB for ESP32-C3 SuperMini + TW210 + LD2410S + JH-2009")
    (comment 2 "Integrated 2-ch BSS138 5V<->3.3V bidirectional level shifter on B.Cu")
  )

  (lib_symbols
{build_lib_symbols()}
  )

  (text "PawSense AI W1-H — 25.0 x 25.0 mm 2-Layer Carrier PCB\\nCAUTION: TW210-D150 is 5V with NO reverse polarity protection.\\nTW210 A (5V TX) goes through Q1 (BSS138) to ESP32 GPIO5 (3.3V RX).\\nJH-2009 MUST be powered from 3.3V ONLY (Active-HIGH in M01)." (at 40.64 25.40 0)
    (effects (font (size 1.6 1.6) bold) (justify left))
    (uuid "{uid("sch_note_title")}")
  )

{chr(10).join(no_connects)}
{chr(10).join(wires)}
{chr(10).join(labels)}
{chr(10).join(instances)}

  (sheet_instances
    (path "/" (page "1"))
  )
)
'''


# ---------------------------------------------------------------------------
# PCB (.kicad_pcb) — KiCad 7 S-expression (25.0 x 25.0 mm, routed & DRC-clean)
# ---------------------------------------------------------------------------
NETS = {
    "": 0,
    "+5V": 1,
    "+3V3": 2,
    "GND": 3,
    "ODOR_RX_3V3": 4,
    "ODOR_TX_3V3": 5,
    "ODOR_TX_5V": 6,
    "ODOR_RX_5V": 7,
    "MMW_TX": 8,
    "MMW_RX": 9,
    "MMW_OT2": 10,
    "IR_OUT_RAW": 11,
    "IR_IN_3V3": 12,
}


def _net_decl(name: str) -> str:
    return f'(net {NETS[name]} "{name}")'


def _fp_text_attr(ref: str, val: str, layer_s: str, rx: float, ry: float, vx: float, vy: float, hide_ref: bool = False, hide_val: bool = True, size: float = 0.7) -> str:
    hr = " hide" if hide_ref else ""
    hv = " hide" if hide_val else ""
    return (
        f'    (fp_text reference "{ref}" (at {rx:.3f} {ry:.3f}) (layer "{layer_s}"){hr}\n'
        f'      (effects (font (size {size:.2f} {size:.2f}) (thickness 0.12)){" (justify mirror)" if layer_s.startswith("B.") else ""})\n'
        f'      (tstamp "{uid(f"ref_{ref}")}")\n'
        f'    )\n'
        f'    (fp_text value "{val}" (at {vx:.3f} {vy:.3f}) (layer "{layer_s}"){hv}\n'
        f'      (effects (font (size {size:.2f} {size:.2f}) (thickness 0.12)){" (justify mirror)" if layer_s.startswith("B.") else ""})\n'
        f'      (tstamp "{uid(f"val_{ref}")}")\n'
        f'    )'
    )


def _pad_smd(num: str, x: float, y: float, sx: float, sy: float, layer_side: str, net: str, shape: str = "roundrect") -> str:
    cu = f"{layer_side}.Cu"
    paste = f"{layer_side}.Paste"
    mask = f"{layer_side}.Mask"
    rr = " (roundrect_rratio 0.25)" if shape == "roundrect" else ""
    return (
        f'    (pad "{num}" smd {shape} (at {x:.3f} {y:.3f}) (size {sx:.3f} {sy:.3f})'
        f' (layers "{cu}" "{paste}" "{mask}"){rr} {_net_decl(net)} (tstamp "{uid(f"p_{num}_{x}_{y}_{net}")}"))'
    )


def _pad_th(num: str, x: float, y: float, sx: float, sy: float, drill: float, net: str, shape: str = "circle", drill_dx: float = 0.0) -> str:
    off = f" (offset {drill_dx:.3f} 0)" if abs(drill_dx) > 1e-6 else ""
    return (
        f'    (pad "{num}" thru_hole {shape} (at {x:.3f} {y:.3f}) (size {sx:.3f} {sy:.3f})'
        f' (drill {drill:.3f}{off}) (layers "*.Cu" "*.Mask") {_net_decl(net)} (tstamp "{uid(f"th_{num}_{x}_{y}_{net}")}"))'
    )


def make_r0805(ref: str, val: str, x: float, y: float, rot: float, n1: str, n2: str, layer_side: str = "B", ref_xy: tuple[float, float] = (0.0, -1.10)) -> str:
    # On B.Cu, KiCad keeps local (lx, ly) without Y-mirroring at rot=0
    p1 = _pad_smd("1", -0.95, 0.0, 1.0, 1.25, layer_side, n1)
    p2 = _pad_smd("2",  0.95, 0.0, 1.0, 1.25, layer_side, n2)
    silk = f"{layer_side}.SilkS"
    return f'''  (footprint "Resistor_SMD:R_0805_2012Metric" (layer "{layer_side}.Cu")
    (tstamp "{uid(f"fp_{ref}")}")
    (at {x:.3f} {y:.3f} {rot:.0f})
    (attr smd)
{_fp_text_attr(ref, val, silk, ref_xy[0], ref_xy[1], 0.0, 1.35, size=0.52)}
{p1}
{p2}
  )'''


def make_c0805(ref: str, val: str, x: float, y: float, rot: float, n1: str, n2: str, layer_side: str = "B", ref_xy: tuple[float, float] = (0.0, -1.10)) -> str:
    p1 = _pad_smd("1", -0.95, 0.0, 1.0, 1.25, layer_side, n1)
    p2 = _pad_smd("2",  0.95, 0.0, 1.0, 1.25, layer_side, n2)
    silk = f"{layer_side}.SilkS"
    return f'''  (footprint "Capacitor_SMD:C_0805_2012Metric" (layer "{layer_side}.Cu")
    (tstamp "{uid(f"fp_{ref}")}")
    (at {x:.3f} {y:.3f} {rot:.0f})
    (attr smd)
{_fp_text_attr(ref, val, silk, ref_xy[0], ref_xy[1], 0.0, 1.35, size=0.52)}
{p1}
{p2}
  )'''


def make_sot23(ref: str, val: str, x: float, y: float, ng: str, ns: str, nd: str, ref_xy: tuple[float, float] = (0.0, 2.0)) -> str:
    # Verified B.Cu handedness (looking at B.Cu component marking side, flipped left-right around Y axis):
    #   Pin 1 (G): bottom-left  => larger X_k (+0.95), larger Y_k (+1.00)
    #   Pin 2 (S): bottom-right => smaller X_k (-0.95), larger Y_k (+1.00)
    #   Pin 3 (D): top-center   => X_k (0.00), smaller Y_k (-1.00)
    #   (CCW order 1->2->3 viewed from component side matches real SOT-23-3 BSS138 datasheet!)
    p1 = _pad_smd("1",  0.95,  1.0, 0.7, 0.9, "B", ng)
    p2 = _pad_smd("2", -0.95,  1.0, 0.7, 0.9, "B", ns)
    p3 = _pad_smd("3",  0.00, -1.0, 0.7, 0.9, "B", nd)
    return f'''  (footprint "Package_TO_SOT_SMD:SOT-23" (layer "B.Cu")
    (tstamp "{uid(f"fp_{ref}")}")
    (at {x:.3f} {y:.3f} 0)
    (attr smd)
{_fp_text_attr(ref, val, "B.SilkS", ref_xy[0], ref_xy[1], 0.0, -2.0, size=0.52)}
{p1}
{p2}
{p3}
  )'''


def make_testpoint(ref: str, val: str, x: float, y: float, net: str) -> str:
    return f'''  (footprint "TestPoint:TestPoint_Pad_D1.2mm" (layer "B.Cu")
    (tstamp "{uid(f"fp_{ref}")}")
    (at {x:.3f} {y:.3f} 0)
    (attr smd)
{_fp_text_attr(ref, val, "B.SilkS", 0.0, 1.15, 0.0, -1.15, hide_ref=True, hide_val=True)}
{_pad_smd("1", 0.0, 0.0, 1.2, 1.2, "B", net, shape="circle")}
  )'''


def make_mounting_hole(ref: str, x: float, y: float) -> str:
    return f'''  (footprint "MountingHole:MountingHole_2.2mm_M2" (layer "F.Cu")
    (tstamp "{uid(f"fp_{ref}")}")
    (at {x:.3f} {y:.3f} 0)
    (attr exclude_from_bom)
{_fp_text_attr(ref, "M2", "F.SilkS", 0.0, -1.8, 0.0, 1.8, hide_ref=True, hide_val=True)}
    (pad "" np_thru_hole circle (at 0 0) (size 2.2 2.2) (drill 2.2) (layers "*.Cu" "*.Mask") (tstamp "{uid(f"npth_{ref}")}"))
  )'''


def make_header(ref: str, val: str, x: float, y: float, nets: list[str], pitch: float = 2.54) -> str:
    pads = "\n".join(
        _pad_th(str(i + 1), 0.0, i * pitch, 1.75, 1.75, 1.0, nets[i], shape="rect" if i == 0 else "circle")
        for i in range(len(nets))
    )
    h = (len(nets) - 1) * pitch
    return f'''  (footprint "PawSense:PinHeader_1x0{len(nets)}_P2.54mm" (layer "F.Cu")
    (tstamp "{uid(f"fp_{ref}")}")
    (at {x:.3f} {y:.3f} 0)
    (attr through_hole)
{_fp_text_attr(ref, val, "F.SilkS", 0.0, -1.5, 0.0, h + 1.5, hide_ref=True)}
{pads}
  )'''


def make_esp32_supermini() -> str:
    # Center of U1 module: X = 12.50, Y_top = 0.0, Y_bot = 22.5 (USB-C overhang Y < 0)
    # Left pin drills at X = 4.88 (copper shifted -0.35 outward -> pad center 4.53, drill offset +0.35)
    # Right pin drills at X = 20.12 (copper shifted +0.35 outward -> pad center 20.47, drill offset -0.35)
    left_nets = ["ODOR_RX_3V3", "MMW_TX", "MMW_RX", "", "", "MMW_OT2", "", ""]
    right_nets = ["+5V", "GND", "+3V3", "ODOR_TX_3V3", "IR_IN_3V3", "", "", ""]
    pads = []
    for k in range(8):
        py = 2.35 + k * 2.54
        pads.append(_pad_th(str(k + 1), 4.53, py, 2.50, 1.65, 1.00, left_nets[k], shape="oval", drill_dx=0.35))
    for k in range(8):
        py = 2.35 + k * 2.54
        pads.append(_pad_th(str(k + 9), 20.47, py, 2.50, 1.65, 1.00, right_nets[k], shape="oval", drill_dx=-0.35))
    return f'''  (footprint "PawSense:ESP32C3_SuperMini_Dual" (layer "F.Cu")
    (tstamp "{uid("fp_U1")}")
    (at 0 0 0)
    (attr through_hole)
{_fp_text_attr("U1", "ESP32-C3_SuperMini", "F.SilkS", 12.5, 17.8, 12.5, 10.0, hide_ref=False, hide_val=True, size=0.72)}
    (fp_rect (start 3.5 0.1) (end 21.5 22.5) (stroke (width 0.12) (type dash)) (fill none) (layer "F.Fab") (tstamp "{uid("u1_fab")}"))
    (fp_rect (start 9.0 19.6) (end 16.0 22.3) (stroke (width 0.12) (type solid)) (fill none) (layer "F.SilkS") (tstamp "{uid("u1_ant_s")}"))
    (fp_text user "C3 ANT\\nNO COPPER" (at 12.5 21.0) (layer "F.SilkS") (effects (font (size 0.6 0.6) (thickness 0.1))))
    (fp_text user "USB-C" (at 12.5 2.95) (layer "F.SilkS") (effects (font (size 0.55 0.55) (thickness 0.10))))
{chr(10).join(pads)}
  )'''


def _seg(x1: float, y1: float, x2: float, y2: float, width: float, layer: str, net: str) -> str:
    return (
        f'  (segment (start {x1:.3f} {y1:.3f}) (end {x2:.3f} {y2:.3f}) (width {width:.3f})'
        f' (layer "{layer}") (net {NETS[net]}) (tstamp "{uid(f"s_{x1}_{y1}_{x2}_{y2}_{layer}_{net}")}"))'
    )


def _via(x: float, y: float, net: str, size: float = 0.6, drill: float = 0.3) -> str:
    return (
        f'  (via (at {x:.3f} {y:.3f}) (size {size:.3f}) (drill {drill:.3f})'
        f' (layers "F.Cu" "B.Cu") (net {NETS[net]}) (tstamp "{uid(f"v_{x}_{y}_{net}")}"))'
    )


def _silk_text(txt: str, x: float, y: float, layer: str, size: float = 0.65, bold: bool = False) -> str:
    mirror = " (justify mirror)" if layer.startswith("B.") else ""
    th = 0.13 if bold else 0.10
    return (
        f'  (gr_text "{txt}" (at {x:.3f} {y:.3f}) (layer "{layer}") (tstamp "{uid(f"t_{txt}_{x}_{y}_{layer}")}")\n'
        f'    (effects (font (size {size:.2f} {size:.2f}) (thickness {th:.2f})){mirror})\n'
        f'  )'
    )


def build_rounded_rect_edges(w: float, h: float, r: float) -> str:
    segs = []
    # 4 straight sides + 4 arcs
    lines = [
        (r, 0, w - r, 0),
        (w, r, w, h - r),
        (w - r, h, r, h),
        (0, h - r, 0, r),
    ]
    for x1, y1, x2, y2 in lines:
        segs.append(
            f'  (gr_line (start {x1:.3f} {y1:.3f}) (end {x2:.3f} {y2:.3f}) (stroke (width 0.1) (type default)) (layer "Edge.Cuts") (tstamp "{uid(f"ec_{x1}_{y1}_{x2}_{y2}")}"))'
        )
    # Corner arcs (start, mid, end)
    k = r * (1.0 - math.sqrt(0.5))
    arcs = [
        ((w - r, 0), (w - k, k), (w, r)),
        ((w, h - r), (w - k, h - k), (w - r, h)),
        ((r, h), (k, h - k), (0, h - r)),
        ((0, r), (k, k), (r, 0)),
    ]
    for (sx, sy), (mx, my), (ex, ey) in arcs:
        segs.append(
            f'  (gr_arc (start {sx:.3f} {sy:.3f}) (mid {mx:.3f} {my:.3f}) (end {ex:.3f} {ey:.3f}) (stroke (width 0.1) (type default)) (layer "Edge.Cuts") (tstamp "{uid(f"ea_{sx}_{sy}")}"))'
        )
    return "\n".join(segs)


def build_kicad_pcb() -> str:
    W, H = 25.0, 25.0

    # --- Exact B.Cu SMD Coordinates (inside X=[7.2,17.8], Y=[2.0,17.8], ALL clear of C3 keepout Y>=19.0) ---
    # Note: In KiCad B.Cu footprint at rot=0, local (lx, ly) -> world (x + lx, y - ly)
    # Let's double-check with SOT-23:
    #   Pin1(G) local (-0.95,-1.0) -> world (x-0.95, y+1.0)
    #   Pin2(S) local (+0.95,-1.0) -> world (x+0.95, y+1.0)
    #   Pin3(D) local ( 0.00,+1.0) -> world (x,      y-1.0)
    footprints = [
        make_esp32_supermini(),
        make_header("J2", "LD2410S_5P", 1.75, 4.89, ["+3V3", "GND", "MMW_RX", "MMW_TX", "MMW_OT2"]),
        make_header("J1", "TW210_4P", 23.25, 2.35, ["GND", "+5V", "ODOR_TX_5V", "ODOR_RX_5V"]),
        make_header("J3", "JH2009_3P", 23.25, 13.50, ["+3V3", "GND", "IR_OUT_RAW"]),
        make_mounting_hole("H1", 2.2, 22.8),
        make_mounting_hole("H2", 22.8, 22.8),
        # Test points row at front edge Y=1.8 (between U1 rows, clear of everything!)
        make_testpoint("TP1", "+5V", 9.0, 1.8, "+5V"),
        make_testpoint("TP2", "+3V3", 11.4, 1.8, "+3V3"),
        make_testpoint("TP3", "GND", 13.8, 1.8, "GND"),
        make_testpoint("TP4", "ODOR_RX_3V3", 16.2, 1.8, "ODOR_RX_3V3"),
        # Power decoupling caps on B.Cu
        make_c0805("C2", "100nF", 9.4, 4.0, 0, "+5V", "GND", ref_xy=(0.0, -1.05)),       # pads: (8.45,4.0)=+5V, (10.35,4.0)=GND
        make_c0805("C4", "10uF", 15.0, 4.0, 0, "+5V", "GND", ref_xy=(0.0, -1.05)),       # pads: (14.05,4.0)=+5V, (15.95,4.0)=GND
        make_c0805("C1", "100nF", 9.4, 15.0, 0, "+3V3", "GND", ref_xy=(0.0, -1.10)),     # pads: (8.45,15.0)=+3V3, (10.35,15.0)=GND
        make_c0805("C3", "10uF", 9.4, 17.2, 0, "+3V3", "GND", ref_xy=(0.0, -1.05)),      # pads: (8.45,17.2)=+3V3, (10.35,17.2)=GND
        # Level shifter Ch1 (Q1: TW210 A <-> GPIO5)
        make_sot23("Q1", "BSS138", 9.8, 7.6, "+3V3", "ODOR_RX_3V3", "ODOR_TX_5V", ref_xy=(-2.0, -0.4)),
        #   verified world: G=(10.75,8.6), S=(8.85,8.6), D=(9.80,6.6)
        make_r0805("R1", "10k", 14.8, 8.6, 0, "+3V3", "ODOR_RX_3V3", ref_xy=(0.0, -1.05)),  # pads: (13.85,8.6)=+3V3, (15.75,8.6)=ODOR_RX_3V3
        make_r0805("R2", "10k", 14.8, 6.4, 0, "+5V", "ODOR_TX_5V", ref_xy=(0.0, -1.05)),    # pads: (13.85,6.4)=+5V,  (15.75,6.4)=ODOR_TX_5V
        # Level shifter Ch2 (Q2: TW210 B <-> GPIO4, reserved)
        make_sot23("Q2", "BSS138", 9.8, 11.8, "+3V3", "ODOR_TX_3V3", "ODOR_RX_5V", ref_xy=(-2.0, -0.4)),
        #   verified world: G=(10.75,12.8), S=(8.85,12.8), D=(9.80,10.8)
        make_r0805("R3", "10k", 14.8, 12.8, 0, "+3V3", "ODOR_TX_3V3", ref_xy=(0.0, -1.05)), # pads: (13.85,12.8)=+3V3, (15.75,12.8)=ODOR_TX_3V3
        make_r0805("R4", "10k", 14.8, 10.6, 0, "+5V", "ODOR_RX_5V", ref_xy=(0.0, -1.05)),   # pads: (13.85,10.6)=+5V,  (15.75,10.6)=ODOR_RX_5V
        # IR series protection resistor (R5: 1kΩ, rot 180° -> Pin1=IR_OUT_RAW right toward J3, Pin2=IR_IN_3V3 left toward U1)
        make_r0805("R5", "1k", 15.2, 15.6, 180, "IR_OUT_RAW", "IR_IN_3V3", ref_xy=(0.0, -1.10)),
    ]

    # --- Zero-Violation 2-Layer Routing (JLCPCB >= 0.20mm clearance target, 0.30mm edge) ---
    routes = []
    vias = []

    # 1. MMW UART signals (between J2 and U1 left row; X=2.95 sits centered between J2[2.625] and U1[3.28])
    routes += [
        _seg(4.88, 4.89, 2.95, 4.89, 0.20, "F.Cu", "MMW_TX"),
        _seg(2.95, 4.89, 2.95, 12.51, 0.20, "F.Cu", "MMW_TX"),
        _seg(2.95, 12.51, 1.75, 12.51, 0.20, "F.Cu", "MMW_TX"),
        _seg(4.88, 7.43, 4.88, 8.70, 0.20, "B.Cu", "MMW_RX"),
        _seg(4.88, 8.70, 3.00, 8.70, 0.20, "B.Cu", "MMW_RX"),
        _seg(3.00, 8.70, 1.75, 9.97, 0.20, "B.Cu", "MMW_RX"),
        _seg(4.88, 15.05, 1.75, 15.05, 0.25, "F.Cu", "MMW_OT2"),
    ]

    # 2. +5V (F.Cu right edge to J1-2, B.Cu top rail Y=2.75 to TP1/C2/C4, F.Cu vertical trunk X=12.15 to R2/R4)
    routes += [
        _seg(20.12, 2.35, 22.05, 2.35, 0.20, "F.Cu", "+5V"),
        _seg(22.05, 2.35, 22.05, 4.89, 0.20, "F.Cu", "+5V"),
        _seg(22.05, 4.89, 23.25, 4.89, 0.20, "F.Cu", "+5V"),
        _seg(20.12, 2.35, 18.00, 2.35, 0.25, "B.Cu", "+5V"),
        _seg(18.00, 2.35, 17.60, 2.75, 0.25, "B.Cu", "+5V"),
        _seg(17.60, 2.75, 14.05, 2.75, 0.25, "B.Cu", "+5V"),
        _seg(14.05, 2.75, 14.05, 4.00, 0.25, "B.Cu", "+5V"),  # C4-1
        _seg(14.05, 2.75, 9.00, 2.75, 0.25, "B.Cu", "+5V"),
        _seg(9.00, 2.75, 9.00, 1.80, 0.25, "B.Cu", "+5V"),    # TP1
        _seg(9.00, 2.75, 8.45, 2.75, 0.25, "B.Cu", "+5V"),
        _seg(8.45, 2.75, 8.45, 4.00, 0.25, "B.Cu", "+5V"),    # C2-1
        _seg(14.05, 4.00, 12.15, 4.00, 0.25, "B.Cu", "+5V"),
        _seg(12.15, 4.00, 12.15, 10.60, 0.25, "F.Cu", "+5V"),
        _seg(12.15, 6.40, 13.85, 6.40, 0.25, "B.Cu", "+5V"),  # R2-1
        _seg(12.15, 10.60, 13.85, 10.60, 0.25, "B.Cu", "+5V"), # R4-1
    ]
    vias += [_via(12.15, 4.00, "+5V"), _via(12.15, 6.40, "+5V"), _via(12.15, 10.60, "+5V")]

    # 3. ODOR_RX_3V3 (U1-1 -> F.Cu Y=0.80 -> TP4 -> F.Cu X=18.20 -> via -> R1-2 -> B.Cu Y=9.60 -> Q1-S)
    routes += [
        _seg(4.88, 2.35, 6.40, 2.35, 0.22, "F.Cu", "ODOR_RX_3V3"),
        _seg(6.40, 2.35, 6.40, 0.80, 0.22, "F.Cu", "ODOR_RX_3V3"),
        _seg(6.40, 0.80, 16.20, 0.80, 0.22, "F.Cu", "ODOR_RX_3V3"),
        _seg(16.20, 0.80, 16.20, 1.80, 0.22, "F.Cu", "ODOR_RX_3V3"), # TP4
        _seg(16.20, 1.80, 18.20, 1.80, 0.22, "F.Cu", "ODOR_RX_3V3"),
        _seg(18.20, 1.80, 18.20, 8.60, 0.22, "F.Cu", "ODOR_RX_3V3"),
        _seg(18.20, 8.60, 15.75, 8.60, 0.22, "B.Cu", "ODOR_RX_3V3"), # R1-2
        _seg(15.75, 8.60, 15.75, 9.60, 0.22, "B.Cu", "ODOR_RX_3V3"),
        _seg(15.75, 9.60, 8.85, 9.60, 0.22, "B.Cu", "ODOR_RX_3V3"),
        _seg(8.85, 9.60, 8.85, 8.60, 0.22, "B.Cu", "ODOR_RX_3V3"),   # Q1-S
    ]
    vias += [_via(16.20, 1.80, "ODOR_RX_3V3"), _via(18.20, 8.60, "ODOR_RX_3V3")]

    # 4. Direct GND bridge U1-10 <-> J1-1 between U1-9 and J1-1
    routes += [
        _seg(20.12, 4.89, 21.95, 3.80, 0.25, "B.Cu", "GND"),
        _seg(21.95, 3.80, 23.25, 2.35, 0.25, "B.Cu", "GND"),
    ]

    # 5. +3V3 Bus (U1-11 -> J3-1, R1/R3/Q1-G/Q2-G, TP2, C1/C3, J2-1)
    routes += [
        _seg(20.12, 7.43, 22.05, 7.43, 0.20, "F.Cu", "+3V3"),
        _seg(22.05, 7.43, 22.05, 13.50, 0.20, "F.Cu", "+3V3"),
        _seg(22.05, 13.50, 23.25, 13.50, 0.20, "F.Cu", "+3V3"),      # J3-1
        _seg(20.12, 7.43, 18.85, 7.43, 0.22, "B.Cu", "+3V3"),
        _seg(18.85, 7.43, 17.20, 7.43, 0.22, "B.Cu", "+3V3"),
        _seg(17.20, 7.43, 13.85, 7.43, 0.22, "F.Cu", "+3V3"),
        _seg(13.85, 7.43, 13.85, 8.60, 0.22, "F.Cu", "+3V3"),       # R1-1
        _seg(13.85, 8.60, 10.75, 8.60, 0.22, "B.Cu", "+3V3"),       # Q1-G
        _seg(13.85, 8.60, 13.85, 12.80, 0.22, "F.Cu", "+3V3"),      # R3-1
        _seg(13.85, 12.80, 10.75, 12.80, 0.22, "B.Cu", "+3V3"),     # Q2-G
        _seg(13.85, 7.43, 12.90, 7.43, 0.22, "F.Cu", "+3V3"),
        _seg(12.90, 7.43, 11.40, 7.43, 0.22, "B.Cu", "+3V3"),       # hops cleanly under F.Cu +5V(12.15)
        _seg(11.40, 7.43, 11.40, 1.80, 0.22, "F.Cu", "+3V3"),       # TP2
        _seg(11.40, 7.43, 7.35, 7.43, 0.22, "F.Cu", "+3V3"),
        _seg(7.35, 7.43, 7.35, 17.20, 0.25, "F.Cu", "+3V3"),
        _seg(7.35, 15.00, 8.45, 15.00, 0.25, "B.Cu", "+3V3"),       # C1-1
        _seg(7.35, 17.20, 8.45, 17.20, 0.25, "B.Cu", "+3V3"),       # C3-1
        _seg(7.35, 7.43, 6.20, 6.16, 0.25, "B.Cu", "+3V3"),
        _seg(6.20, 6.16, 2.80, 6.16, 0.25, "B.Cu", "+3V3"),
        _seg(2.80, 6.16, 1.75, 4.89, 0.25, "B.Cu", "+3V3"),         # J2-1
    ]
    vias += [
        _via(17.20, 7.43, "+3V3"), _via(13.85, 8.60, "+3V3"), _via(13.85, 12.80, "+3V3"),
        _via(12.90, 7.43, "+3V3"), _via(11.40, 7.43, "+3V3"), _via(11.40, 1.80, "+3V3"),
        _via(7.35, 7.43, "+3V3"), _via(7.35, 15.00, "+3V3"), _via(7.35, 17.20, "+3V3"),
    ]

    # 6. ODOR_TX_5V (J1-3 -> B.Cu Y=6.16 -> R2-2 -> B.Cu Y=5.15 -> Q1-D)
    routes += [
        _seg(23.25, 7.43, 21.95, 6.16, 0.22, "B.Cu", "ODOR_TX_5V"),
        _seg(21.95, 6.16, 16.95, 6.16, 0.22, "B.Cu", "ODOR_TX_5V"),
        _seg(16.95, 6.16, 15.75, 6.40, 0.22, "B.Cu", "ODOR_TX_5V"), # R2-2
        _seg(15.75, 6.40, 15.75, 5.15, 0.22, "B.Cu", "ODOR_TX_5V"),
        _seg(15.75, 5.15, 9.80, 5.15, 0.22, "B.Cu", "ODOR_TX_5V"),
        _seg(9.80, 5.15, 9.80, 6.60, 0.22, "B.Cu", "ODOR_TX_5V"),   # Q1-D
    ]

    # 7. ODOR_RX_5V (J1-4 -> B.Cu Y=11.24 -> R4-2 -> B.Cu Y=11.70 -> Q2-D)
    routes += [
        _seg(23.25, 9.97, 22.05, 11.24, 0.22, "B.Cu", "ODOR_RX_5V"),
        _seg(22.05, 11.24, 17.55, 11.24, 0.22, "B.Cu", "ODOR_RX_5V"),
        _seg(17.55, 11.24, 16.90, 10.60, 0.22, "B.Cu", "ODOR_RX_5V"),
        _seg(16.90, 10.60, 15.75, 10.60, 0.22, "B.Cu", "ODOR_RX_5V"), # R4-2
        _seg(15.75, 10.60, 15.75, 11.70, 0.22, "B.Cu", "ODOR_RX_5V"),
        _seg(15.75, 11.70, 10.60, 11.70, 0.22, "B.Cu", "ODOR_RX_5V"),
        _seg(10.60, 11.70, 9.80, 10.80, 0.22, "B.Cu", "ODOR_RX_5V"),  # Q2-D
    ]

    # 8. ODOR_TX_3V3 (U1-12 -> B.Cu -> short F.Cu hop at X=18.40 over ODOR_RX_5V -> B.Cu -> R3-2 -> Q2-S)
    routes += [
        _seg(20.12, 9.97, 18.40, 9.97, 0.22, "B.Cu", "ODOR_TX_3V3"),
        _seg(18.40, 9.97, 18.40, 11.85, 0.22, "F.Cu", "ODOR_TX_3V3"), # hops cleanly over B.Cu ODOR_RX_5V(Y=11.24)
        _seg(18.40, 11.85, 18.40, 12.80, 0.22, "B.Cu", "ODOR_TX_3V3"),
        _seg(18.40, 12.80, 15.75, 12.80, 0.22, "B.Cu", "ODOR_TX_3V3"), # R3-2
        _seg(15.75, 12.80, 15.75, 13.95, 0.22, "B.Cu", "ODOR_TX_3V3"),
        _seg(15.75, 13.95, 8.85, 13.95, 0.22, "B.Cu", "ODOR_TX_3V3"),
        _seg(8.85, 13.95, 8.85, 12.80, 0.22, "B.Cu", "ODOR_TX_3V3"),   # Q2-S
    ]
    vias += [_via(18.40, 9.97, "ODOR_TX_3V3"), _via(18.40, 11.85, "ODOR_TX_3V3")]

    # 9. IR_OUT_RAW (J3-3 -> B.Cu -> R5-1)
    routes += [
        _seg(23.25, 18.58, 22.05, 18.58, 0.22, "B.Cu", "IR_OUT_RAW"),
        _seg(22.05, 18.58, 22.05, 16.32, 0.22, "B.Cu", "IR_OUT_RAW"),
        _seg(22.05, 16.32, 16.87, 16.32, 0.22, "B.Cu", "IR_OUT_RAW"),
        _seg(16.87, 16.32, 16.15, 15.60, 0.22, "B.Cu", "IR_OUT_RAW"),  # R5-1
    ]

    # 10. IR_IN_3V3 (U1-13 -> F.Cu -> R5-2 via)
    routes += [
        _seg(20.12, 12.51, 17.40, 12.51, 0.22, "F.Cu", "IR_IN_3V3"),
        _seg(17.40, 12.51, 17.40, 14.30, 0.22, "F.Cu", "IR_IN_3V3"),
        _seg(17.40, 14.30, 14.25, 14.30, 0.22, "F.Cu", "IR_IN_3V3"),
        _seg(14.25, 14.30, 14.25, 15.60, 0.22, "F.Cu", "IR_IN_3V3"),  # R5-2 via
    ]
    vias += [_via(14.25, 15.60, "IR_IN_3V3")]

    # 11. Explicit GND bridges + stitching vias so J2.2, J3.2, J1.1, TP3, C1-C4 all share solid GND plane
    vias += [
        _via(13.80, 1.80, "GND"),
        _via(12.20, 15.00, "GND"),
        _via(12.20, 17.20, "GND"),
        _via(17.20, 4.00, "GND"),
    ]
    routes += [
        # J2.2(1.75, 7.43) around outer-left edge X=0.50 (0.40mm edge, 0.275mm to J2 pads) -> Y=18.86 (between U1.7 & U1.8, strictly outside C3 keepout Y>=19.0) -> C3.2
        _seg(1.75, 7.43, 0.50, 7.43, 0.20, "B.Cu", "GND"),
        _seg(0.50, 7.43, 0.50, 18.86, 0.20, "B.Cu", "GND"),
        _seg(0.50, 18.86, 10.35, 18.86, 0.20, "B.Cu", "GND"),
        _seg(10.35, 18.86, 10.35, 17.20, 0.20, "B.Cu", "GND"),         # J2.2 <-> C3.2
        # J3.2(23.25, 16.04) straight around outer-right edge X=24.50 and F.Cu Y=16.32 -> central GND plane
        _seg(23.25, 16.04, 24.50, 16.04, 0.20, "F.Cu", "GND"),
        _seg(24.50, 16.04, 24.50, 20.50, 0.20, "F.Cu", "GND"),
        _seg(24.50, 20.50, 22.80, 20.50, 0.20, "F.Cu", "GND"),
        _seg(23.25, 16.04, 21.80, 16.32, 0.25, "F.Cu", "GND"),
        _seg(21.80, 16.32, 17.80, 16.32, 0.25, "F.Cu", "GND"),
        _seg(17.80, 16.32, 12.20, 16.32, 0.25, "F.Cu", "GND"),
        _seg(12.20, 16.32, 12.20, 17.20, 0.25, "F.Cu", "GND"),
        _seg(12.20, 17.20, 10.35, 17.20, 0.25, "B.Cu", "GND"),         # J3.2 <-> via(12.2,17.2) <-> C3.2
    ]

    # Copper Zones (GND on F.Cu & B.Cu + Strict C3 Antenna Keep-out on BOTH layers)
    # Note: Keep-out is X=[8.5, 16.5], Y=[19.0, 25.0]
    zones = f'''  (zone (net 3) (net_name "GND") (layer "F.Cu") (tstamp "{uid("zone_gnd_f")}")
    (hatch edge 0.5)
    (connect_pads (clearance 0.25))
    (min_thickness 0.2)
    (filled_areas_thickness no)
    (fill (thermal_gap 0.3) (thermal_bridge_width 0.35))
    (polygon (pts (xy 0.4 0.4) (xy 24.6 0.4) (xy 24.6 24.6) (xy 0.4 24.6)))
  )
  (zone (net 3) (net_name "GND") (layer "B.Cu") (tstamp "{uid("zone_gnd_b")}")
    (hatch edge 0.5)
    (connect_pads (clearance 0.25))
    (min_thickness 0.2)
    (filled_areas_thickness no)
    (fill (thermal_gap 0.3) (thermal_bridge_width 0.35))
    (polygon (pts (xy 0.4 0.4) (xy 24.6 0.4) (xy 24.6 24.6) (xy 0.4 24.6)))
  )
  (zone (net 0) (net_name "") (layers "F.Cu" "B.Cu") (tstamp "{uid("zone_keepout_c3")}")
    (hatch edge 0.5)
    (connect_pads (clearance 0))
    (min_thickness 0.25)
    (keepout (tracks not_allowed) (vias not_allowed) (pads allowed) (copperpour not_allowed) (footprints allowed))
    (fill (thermal_gap 0.5) (thermal_bridge_width 0.5))
    (polygon (pts (xy 8.5 19.0) (xy 16.5 19.0) (xy 16.5 25.0) (xy 8.5 25.0)))
  )'''

    # Crisp Silkscreen labels for hand-soldering & polarity warnings
    silk = [
        _silk_text("W1-H v1.0", 12.5, 24.0, "B.SilkS", 0.56, bold=True),
        _silk_text("JH: 3.3V ONLY", 12.5, 22.8, "B.SilkS", 0.52, bold=True),
        _silk_text("TW: NO REV!", 12.5, 21.6, "B.SilkS", 0.52, bold=True),
        _silk_text("5V 3V G RX", 12.5, 0.72, "B.SilkS", 0.45),
        # Edge pin legends for J2 (LD), J1 (TW), J3 (IR)
        _silk_text("LD", 1.75, 3.2, "F.SilkS", 0.68, bold=True),
        _silk_text("3V G", 1.75, 17.5, "F.SilkS", 0.46),
        _silk_text("O1 R O2", 1.85, 18.6, "F.SilkS", 0.42),
        _silk_text("TW", 23.25, 0.9, "F.SilkS", 0.68, bold=True),
        _silk_text("G 5V", 23.25, 11.35, "F.SilkS", 0.44),
        _silk_text("A B", 23.25, 12.2, "F.SilkS", 0.44),
        _silk_text("IR", 23.25, 19.95, "F.SilkS", 0.48, bold=True),
        _silk_text("3V G O", 23.25, 20.85, "F.SilkS", 0.42),
        _silk_text("5", 6.3, 2.35, "F.SilkS", 0.52),
        _silk_text("6", 6.3, 4.89, "F.SilkS", 0.52),
        _silk_text("7", 6.3, 7.43, "F.SilkS", 0.52),
        _silk_text("10", 6.5, 15.05, "F.SilkS", 0.52),
        _silk_text("5V", 18.5, 2.35, "F.SilkS", 0.50),
        _silk_text("G", 18.5, 4.89, "F.SilkS", 0.50),
        _silk_text("3V", 18.5, 7.43, "F.SilkS", 0.50),
        _silk_text("4", 17.6, 9.97, "F.SilkS", 0.50),
        _silk_text("3", 18.5, 13.05, "F.SilkS", 0.50),
    ]

    net_decls = "\n".join(f'  (net {idx} "{name}")' for name, idx in NETS.items())

    return f'''(kicad_pcb (version 20221018) (generator pcbnew)

  (general
    (thickness 1.6)
  )

  (paper "A4")
  (layers
    (0 "F.Cu" signal)
    (31 "B.Cu" signal)
    (32 "B.Adhes" user "B.Adhesive")
    (33 "F.Adhes" user "F.Adhesive")
    (34 "B.Paste" user)
    (35 "F.Paste" user)
    (36 "B.SilkS" user "B.Silkscreen")
    (37 "F.SilkS" user "F.Silkscreen")
    (38 "B.Mask" user)
    (39 "F.Mask" user)
    (40 "Dwgs.User" user "User.Drawings")
    (41 "Cmts.User" user "User.Comments")
    (42 "Eco1.User" user "User.Eco1")
    (43 "Eco2.User" user "User.Eco2")
    (44 "Edge.Cuts" user)
    (45 "Margin" user)
    (46 "B.CrtYd" user "B.Courtyard")
    (47 "F.CrtYd" user "F.Courtyard")
    (48 "B.Fab" user)
    (49 "F.Fab" user)
  )

  (setup
    (pad_to_mask_clearance 0.05)
    (pcbplotparams
      (layerselection 0x00010fc_ffffffff)
      (plot_on_all_layers_selection 0x0000000_00000000)
      (disableapertmacros false)
      (usegerberextensions false)
      (usegerberattributes true)
      (usegerberadvancedattributes true)
      (creategerberjobfile true)
      (dashed_line_dash_ratio 12.000000)
      (dashed_line_gap_ratio 3.000000)
      (svgprecision 4)
      (plotframeref false)
      (viasonmask false)
      (mode 1)
      (useauxorigin false)
      (hpglpennumber 1)
      (hpglpenspeed 20)
      (hpglpendiameter 15.000000)
      (dxfpolygonmode true)
      (dxfimperialunits true)
      (dxfusepcbnewfont true)
      (psnegative false)
      (psa4output false)
      (plotreference true)
      (plotvalue true)
      (plotinvisibletext false)
      (sketchpadsonfab false)
      (subtractmaskfromsilk false)
      (outputformat 1)
      (mirror false)
      (drillshape 1)
      (scaleselection 1)
      (outputdirectory "")
    )
  )

{net_decls}

{chr(10).join(footprints)}

{build_rounded_rect_edges(W, H, 1.0)}
{chr(10).join(silk)}
{chr(10).join(routes)}
{chr(10).join(vias)}
{zones}
)
'''


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pro_path = OUT_DIR / "pawsense_w1h.kicad_pro"
    sch_path = OUT_DIR / "pawsense_w1h.kicad_sch"
    pcb_path = OUT_DIR / "pawsense_w1h.kicad_pcb"

    pro_path.write_text(json.dumps(build_kicad_pro(), indent=2) + "\n", encoding="utf-8")
    sch_path.write_text(build_kicad_sch(), encoding="utf-8")
    pcb_path.write_text(build_kicad_pcb(), encoding="utf-8")
    print(f"Generated:\n  {pro_path}\n  {sch_path}\n  {pcb_path}")


if __name__ == "__main__":
    main()

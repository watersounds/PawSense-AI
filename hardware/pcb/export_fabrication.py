#!/usr/bin/env python3
"""Export JLCPCB manufacturing package, PDF schematic, and SVG/PNG previews for PawSense W1-H PCB."""

from __future__ import annotations

import csv
import pathlib
import subprocess
import zipfile

PCB_DIR = pathlib.Path(__file__).resolve().parent
FAB_DIR = PCB_DIR / "fabrication"
GERBER_DIR = FAB_DIR / "gerbers"

PRO_PATH = PCB_DIR / "pawsense_w1h.kicad_pro"
SCH_PATH = PCB_DIR / "pawsense_w1h.kicad_sch"
PCB_PATH = PCB_DIR / "pawsense_w1h.kicad_pcb"

BOM_ROWS = [
    # (Comment, Designator, Footprint, LCSC Part #, Note)
    ("BSS138", "Q1,Q2", "SOT-23", "C78284", "SMD Bottom (2-ch bidirectional 5V<->3.3V level shifter)"),
    ("10k", "R1,R2,R3,R4", "R_0805", "C17414", "SMD Bottom (level shifter pull-ups)"),
    ("1k", "R5", "R_0805", "C17513", "SMD Bottom (JH-2009 IR input series resistor)"),
    ("100nF", "C1,C2", "C_0805", "C49678", "SMD Bottom (3V3/5V decoupling)"),
    ("10uF", "C3,C4", "C_0805", "C15850", "SMD Bottom (3V3/5V bulk decoupling)"),
]

# Hand-solder reference (not in JLCPCB SMT CPL; listed in separate README table)
TH_MANUAL_ROWS = [
    ("ESP32-C3_SuperMini", "U1", "ESP32C3_SuperMini_Dual", "", "THT/Castellated Top (user-supplied, dual footprint)"),
    ("TW210-D150_4P", "J1", "PinHeader_1x04_P2.54mm", "", "THT Direct solder (XH2.54-4P pigtail cut & soldered)"),
    ("HLK-LD2410S_5P", "J2", "PinHeader_1x05_P2.54mm", "", "THT Direct solder (B2 flexible PTFE/PVC wires)"),
    ("JH-2009_3P", "J3", "PinHeader_1x03_P2.54mm", "", "THT Direct solder (trimmed factory 3-wire lead)"),
]


def run(cmd: list[str]) -> None:
    print(">", " ".join(cmd))
    subprocess.run(cmd, check=True)


def build_bom_and_cpl() -> None:
    # 1. JLCPCB BOM (SMD assembly parts only, clean LCSC IDs)
    bom_path = FAB_DIR / "jlcpcb_bom.csv"
    with bom_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for comment, desig, fp, lcsc, _note in BOM_ROWS:
            w.writerow([comment, desig, fp, lcsc])

    # Full BOM including manual THT parts for reference
    full_bom_path = FAB_DIR / "pawsense_w1h_bom_full.csv"
    with full_bom_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #", "Assembly"])
        for comment, desig, fp, lcsc, note in BOM_ROWS + TH_MANUAL_ROWS:
            w.writerow([comment, desig, fp, lcsc, note])

    # 2. Export raw KiCad position CSV for back side (all SMD parts are on B.Cu)
    raw_pos = FAB_DIR / "_raw_pos_back.csv"
    run([
        "kicad-cli", "pcb", "export", "pos",
        "--side", "back",
        "--format", "csv",
        "--units", "mm",
        "--smd-only",
        "--output", str(raw_pos),
        str(PCB_PATH),
    ])

    smd_refs = {"Q1", "Q2", "R1", "R2", "R3", "R4", "R5", "C1", "C2", "C3", "C4"}
    cpl_path = FAB_DIR / "jlcpcb_cpl.csv"
    with raw_pos.open("r", encoding="utf-8") as fin, cpl_path.open("w", newline="", encoding="utf-8") as fout:
        reader = csv.DictReader(fin)
        writer = csv.writer(fout)
        writer.writerow(["Designator", "Val", "Package", "Mid X", "Mid Y", "Rotation", "Layer"])
        for row in reader:
            ref = row["Ref"].strip()
            if ref not in smd_refs:
                continue
            # KiCad exports PosY negative-downward, matching Gerber Y=-25..0mm origin (keep sign as-is)
            px = float(row["PosX"])
            py = float(row["PosY"])
            rot = float(row["Rot"])
            side = "Bottom" if row["Side"].strip().lower() == "bottom" else "Top"
            writer.writerow([
                ref,
                row["Val"].strip(),
                row["Package"].strip(),
                f"{px:.4f}mm",
                f"{py:.4f}mm",
                f"{rot:.1f}",
                side,
            ])
    raw_pos.unlink(missing_ok=True)
    print(f"Wrote {bom_path.name}, {full_bom_path.name}, {cpl_path.name}")


def main() -> None:
    FAB_DIR.mkdir(parents=True, exist_ok=True)
    GERBER_DIR.mkdir(parents=True, exist_ok=True)

    # Clear old gerbers before exporting
    for old in GERBER_DIR.glob("*"):
        old.unlink()

    # 1. Gerbers + Drill
    run([
        "kicad-cli", "pcb", "export", "gerbers",
        "--layers", "F.Cu,B.Cu,F.Mask,B.Mask,F.SilkS,B.SilkS,Edge.Cuts",
        "--subtract-soldermask",
        "--output", str(GERBER_DIR),
        str(PCB_PATH),
    ])
    run([
        "kicad-cli", "pcb", "export", "drill",
        "--format", "excellon",
        "--excellon-units", "mm",
        "--generate-map",
        "--map-format", "gerberx2",
        "--output", str(GERBER_DIR) + "/",
        str(PCB_PATH),
    ])

    zip_path = FAB_DIR / "pawsense_w1h_gerbers.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(GERBER_DIR.iterdir()):
            if p.is_file():
                zf.write(p, arcname=p.name)
    print(f"Zipped {len(list(GERBER_DIR.iterdir()))} files -> {zip_path.name} ({zip_path.stat().st_size} bytes)")

    # 2. BOM & CPL
    build_bom_and_cpl()

    # 3. Schematic PDF + PNG preview
    sch_pdf = FAB_DIR / "pawsense_w1h_schematic.pdf"
    run(["kicad-cli", "sch", "export", "pdf", "--output", str(sch_pdf), str(SCH_PATH)])
    run(["pdftoppm", "-png", "-r", "150", "-singlefile", str(sch_pdf), str(FAB_DIR / "pawsense_w1h_schematic")])

    # 4. PCB Top & Bottom SVG + PNG previews (high DPI, crisp dark-on-light render via rsvg-convert)
    top_svg = FAB_DIR / "pawsense_w1h_pcb_top.svg"
    bot_svg = FAB_DIR / "pawsense_w1h_pcb_bottom.svg"
    run([
        "kicad-cli", "pcb", "export", "svg",
        "--layers", "F.Cu,F.Mask,F.SilkS,Edge.Cuts",
        "--exclude-drawing-sheet",
        "--page-size-mode", "2",
        "--output", str(top_svg),
        str(PCB_PATH),
    ])
    run([
        "kicad-cli", "pcb", "export", "svg",
        "--layers", "B.Cu,B.Mask,B.SilkS,Edge.Cuts",
        "--exclude-drawing-sheet",
        "--page-size-mode", "2",
        "--mirror",
        "--output", str(bot_svg),
        str(PCB_PATH),
    ])
    run(["rsvg-convert", "-b", "#111827", "-z", "12", str(top_svg), "-o", str(FAB_DIR / "pawsense_w1h_pcb_top.png")])
    run(["rsvg-convert", "-b", "#111827", "-z", "12", str(bot_svg), "-o", str(FAB_DIR / "pawsense_w1h_pcb_bottom.png")])

    # 5. Export PCB STEP (for mechanical assembly reference)
    pcb_step = FAB_DIR / "pawsense_w1h_pcb.step"
    try:
        run(["kicad-cli", "pcb", "export", "step", "--subst-models", "--output", str(pcb_step), str(PCB_PATH)])
    except subprocess.CalledProcessError as exc:
        print(f"WARN: PCB STEP export skipped ({exc})")

    print("Fabrication export complete.")


if __name__ == "__main__":
    main()

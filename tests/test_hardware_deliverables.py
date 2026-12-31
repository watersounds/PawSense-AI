"""Stdlib-only verification tests for PawSense AI W1-H hardware deliverables."""

from __future__ import annotations

import csv
import json
import pathlib
import struct
import zipfile

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
HW_DIR = REPO_ROOT / "hardware"
PCB_DIR = HW_DIR / "pcb"
FAB_DIR = PCB_DIR / "fabrication"
ENC_DIR = HW_DIR / "enclosure"


def _assert_non_empty(path: pathlib.Path) -> None:
    assert path.is_file(), f"Missing deliverable: {path}"
    assert path.stat().st_size > 0, f"Empty deliverable: {path}"


def test_kicad_project_files_exist() -> None:
    for name in (
        "pawsense_w1h.kicad_pro",
        "pawsense_w1h.kicad_sch",
        "pawsense_w1h.kicad_pcb",
        "generate_pawsense_pcb.py",
        "verify_pcb.py",
        "export_fabrication.py",
    ):
        _assert_non_empty(PCB_DIR / name)


def test_pcb_drc_and_erc_reports_clean() -> None:
    drc_path = FAB_DIR / "drc_report.json"
    erc_path = FAB_DIR / "erc_report.json"
    _assert_non_empty(drc_path)
    _assert_non_empty(erc_path)

    drc = json.loads(drc_path.read_text(encoding="utf-8"))
    assert drc["zone_fill_ok"] is True
    assert drc["violations"] == [], f"DRC violations: {drc['violations']}"
    assert drc["unconnected_items"] == [], f"Unconnected nets: {drc['unconnected_items']}"

    erc = json.loads(erc_path.read_text(encoding="utf-8"))
    assert erc["violations"] == [], f"ERC violations: {erc['violations']}"


def test_gerbers_zip_contains_required_layers() -> None:
    zip_path = FAB_DIR / "pawsense_w1h_gerbers.zip"
    _assert_non_empty(zip_path)
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = zf.namelist()
        assert len(names) >= 8
        exts = {pathlib.Path(n).suffix.lower() for n in names}
    required = {".gtl", ".gbl", ".gts", ".gbs", ".gto", ".gbo", ".gm1", ".drl"}
    missing = required - exts
    assert not missing, f"Missing Gerber/drill extensions in zip: {sorted(missing)}"


def test_jlcpcb_bom_and_cpl() -> None:
    bom_path = FAB_DIR / "jlcpcb_bom.csv"
    cpl_path = FAB_DIR / "jlcpcb_cpl.csv"
    _assert_non_empty(bom_path)
    _assert_non_empty(cpl_path)
    _assert_non_empty(FAB_DIR / "pawsense_w1h_bom_full.csv")
    _assert_non_empty(FAB_DIR / "pawsense_w1h_schematic.pdf")
    _assert_non_empty(FAB_DIR / "pawsense_w1h_pcb.step")

    with bom_path.open("r", encoding="utf-8") as f:
        bom_rows = list(csv.DictReader(f))
    lcsc_ids = {row["LCSC Part #"].strip() for row in bom_rows}
    expected_lcsc = {"C78284", "C17414", "C17513", "C49678", "C15850"}
    assert expected_lcsc.issubset(lcsc_ids), f"Missing LCSC IDs: {expected_lcsc - lcsc_ids}"

    with cpl_path.open("r", encoding="utf-8") as f:
        cpl_rows = list(csv.DictReader(f))
    assert len(cpl_rows) == 11, f"Expected 11 bottom SMD placements, got {len(cpl_rows)}"
    refs = {row["Designator"].strip() for row in cpl_rows}
    assert refs == {"Q1", "Q2", "R1", "R2", "R3", "R4", "R5", "C1", "C2", "C3", "C4"}
    assert all(row["Layer"].strip() == "Bottom" for row in cpl_rows)


def test_enclosure_deliverables_and_stl_integrity() -> None:
    stl_names = (
        "pawsense_w1h_body.stl",
        "pawsense_w1h_top_lid.stl",
        "pawsense_w1h_radome_1mm.stl",
        "pawsense_w1h_baffle.stl",
    )
    step_names = (
        "pawsense_w1h_body.step",
        "pawsense_w1h_top_lid.step",
        "pawsense_w1h_radome_1mm.step",
        "pawsense_w1h_baffle.step",
        "pawsense_w1h_assembly.step",
    )
    for name in (*stl_names, *step_names, "generate_w1h_enclosure.py", "enclosure_report.json"):
        _assert_non_empty(ENC_DIR / name)

    for stl_name in stl_names:
        data = (ENC_DIR / stl_name).read_bytes()
        assert len(data) >= 84, f"STL too short: {stl_name}"
        tri_count = struct.unpack("<I", data[80:84])[0]
        assert tri_count > 0, f"STL has 0 triangles: {stl_name}"
        expected_size = 84 + 50 * tri_count
        assert len(data) == expected_size, (
            f"Binary STL size mismatch for {stl_name}: {len(data)} != {expected_size}"
        )

    report = json.loads((ENC_DIR / "enclosure_report.json").read_text(encoding="utf-8"))
    assert report["all_watertight_and_valid_volume"] is True
    assert report["left_wall_solid_ok"] is True
    assert report["left_wall_breaches"] == 0
    assert report["bulkhead_solid_ok"] is True
    assert report["bulkhead_breaches"] == 0
    assert report["jh_dropin_ok"] is True
    assert report["jh_dropin_hits"] == 0
    assert report["tw210_dropin_ok"] is True
    assert report["tw210_issues"] == 0
    assert report["body_lid_no_interference"] is True
    assert float(report["body_lid_overlap_mm3"]) < 0.05
    assert abs(float(report["radome_thickness_mm"]) - 1.0) <= 0.01
    assert abs(float(report["baffle_thickness_mm"]) - 1.2) <= 0.01
    assert report["envelope_mm"] == [30.2, 55.0, 51.3]
    assert len(report["parts"]) == 4
    for part in report["parts"]:
        assert part["watertight"] is True
        assert part["is_volume"] is True
        assert part["components"] == 1, f"{part['file']} has {part['components']} components"


def test_hardware_readme_exists() -> None:
    _assert_non_empty(HW_DIR / "README.md")

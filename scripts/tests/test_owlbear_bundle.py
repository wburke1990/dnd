"""Tests for the Owlbear Rodeo pilot bundle builder."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from click.testing import CliRunner
from PIL import Image

from vtt.owlbear import bundle as ob

RUN_SHEET = """---
summary: test
status: next
---

# The satyrs

| | |
|---|---|
| **Satyr** | AC 14, 31 HP, Speed 40 on foot. |
| **Hound** | AC 13, 37 HP, **Speed 60**. |
| **Initiative** | Roll once for all five, at +3. |
"""


def _img(path: Path, w: int, h: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (w, h), (10, 20, 30)).save(path)


def _fake_repo(tmp_path: Path) -> Path:
    chars = tmp_path / "characters"
    chars.mkdir(parents=True)
    for slug, _player in ob.PCS:
        title = slug.replace("-", " ").title()
        body = f"---\nsummary: x\nstatus: reference\n---\n\n# {title} — character reference\n"
        if slug == "jasper":
            body += "\nAC 16, 38 HP, initiative +1.\n"
        (chars / f"{slug}.md").write_text(body, encoding="utf-8")
    _img(chars / "portraits" / "pax-verdant.png", 40, 50)
    _img(tmp_path / ob.MAP_FILE, 200, 200)
    _img(tmp_path / ob.MAP_PADDED_FILE, 340, 200)
    _img(tmp_path / ob.BATTLEMAP_FILE, 200, 150)
    enc = tmp_path / ob.ENCOUNTER_FILE
    enc.parent.mkdir(parents=True)
    enc.write_text(RUN_SHEET, encoding="utf-8")
    return tmp_path


def _items(bundle: dict[str, Any], scene: int) -> dict[str, dict[str, Any]]:
    return {item["name"]: item for item in bundle["scenes"][scene]["items"]}


def test_parse_run_sheet_reads_bold_rows() -> None:
    rows = ob.parse_run_sheet(RUN_SHEET)
    assert set(rows) == {"satyr", "hound", "initiative"}
    assert rows["hound"]["body"].startswith("AC 13")


def test_sheet_name_strips_subtitle() -> None:
    assert ob.sheet_name("# Blackacre — character reference\n", "blackacre") == "Blackacre"
    assert ob.sheet_name("no heading", "peach-boy") == "Peach Boy"


def test_stable_id_is_deterministic() -> None:
    assert ob.stable_id("Satyr 1") == ob.stable_id("Satyr 1")
    assert ob.stable_id("Satyr 1") != ob.stable_id("Satyr 2")


def test_bundle_monsters_carry_run_sheet_stats(tmp_path: Path) -> None:
    bundle = ob.build_bundle(_fake_repo(tmp_path))
    items = _items(bundle, 1)
    satyr = items["Satyr 3"]["metadata"][ob.STATS_KEY]
    hound = items["Hound 3"]["metadata"][ob.STATS_KEY]
    assert (satyr["hp"], satyr["ac"], satyr["initiativeMod"]) == (31, 14, 3)
    assert (hound["hp"], hound["ac"], hound["initiativeMod"]) == (37, 13, None)
    assert items["Satyr 1"]["metadata"][ob.STATS_KEY]["role"] == "leader"
    assert items["Satyr 3"]["metadata"][ob.STATS_KEY]["role"] == "piper"
    assert items["Hound 3"]["layer"] == "MOUNT"
    assert items["Hound 3"]["position"] == items["Satyr 3"]["position"]
    assert sum(1 for n in items if n.startswith("Satyr")) == 5
    assert sum(1 for n in items if n.startswith("Hound")) == 5


def test_battle_opens_150_feet_apart(tmp_path: Path) -> None:
    bundle = ob.build_bundle(_fake_repo(tmp_path))
    items = _items(bundle, 1)

    def feet(a: str, b: str) -> float:
        p, q = items[a]["position"], items[b]["position"]
        cells = max(abs(p["x"] - q["x"]), abs(p["y"] - q["y"])) / ob.SCENE_GRID_DPI
        return float(cells * 5)

    for n in range(1, 6):
        assert min(feet(f"Satyr {n}", pc) for pc in bundle["party"]) == 150


def test_bundle_pc_tokens_and_missing_list(tmp_path: Path) -> None:
    bundle = ob.build_bundle(_fake_repo(tmp_path))
    items = _items(bundle, 0)
    pax = items["Pax"]
    assert pax["type"] == "IMAGE"
    assert pax["image"]["local_path"] == "characters/portraits/pax-verdant.png"
    assert pax["image"]["url"] is None
    assert pax["grid"] == {"dpi": 40, "offset": {"x": 20, "y": 25}}
    assert items["Blackacre"]["type"] == "SHAPE"
    jasper = items["Jasper"]["metadata"][ob.STATS_KEY]
    assert (jasper["hp"], jasper["ac"], jasper["initiativeMod"]) == (38, 16, 1)
    missing = {(m["what"], m["who"]) for m in bundle["missing"]}
    assert ("portrait", "Blackacre") in missing
    assert ("portrait", "Pax") not in missing
    assert ("hp", "Jasper") not in missing
    assert ("hp", "Sarric") in missing


def test_bundle_map_items_and_scenes(tmp_path: Path) -> None:
    bundle = ob.build_bundle(_fake_repo(tmp_path))
    assert bundle["scenes"][0]["name"] == "Brauron"
    brauron = _items(bundle, 0)["Brauron"]
    assert brauron["layer"] == "MAP"
    assert brauron["locked"] is True
    assert brauron["image"]["padded_path"] == "maps/padded/Brauron.jpg"
    assert brauron["image"]["mime"] == "image/jpeg"
    assert len(bundle["scenes"][1]["partyArrival"]) == len(ob.PCS)
    for scene in bundle["scenes"]:
        for item in scene["items"]:
            assert all(key.startswith(f"{ob.NAMESPACE}/") for key in item["metadata"])


def test_cli_writes_json(tmp_path: Path) -> None:
    repo = _fake_repo(tmp_path / "repo")
    out = tmp_path / "out" / "bundle.json"
    result = CliRunner().invoke(ob.main, ["--out", str(out), "--repo", str(repo)])
    assert result.exit_code == 0, result.output
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["format"] == ob.BUNDLE_FORMAT
    assert "missing: portrait for Blackacre (Sam)" in result.output


def test_real_repo_bundle_builds(tmp_path: Path) -> None:
    """The real sheets parse. ``maps/`` is gitignored, so a fresh clone gets blank maps."""
    root = Path(__file__).resolve().parents[2]
    (tmp_path / "characters").symlink_to(root / "characters")
    for rel in (ob.ENCOUNTER_FILE, ob.MAP_FILE, ob.MAP_PADDED_FILE, ob.BATTLEMAP_FILE):
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if (root / rel).exists() or rel == ob.ENCOUNTER_FILE:
            target.symlink_to(root / rel)
        else:
            _img(target, 200, 200)
    bundle = ob.build_bundle(tmp_path)
    items = _items(bundle, 1)
    assert items["Satyr 1"]["metadata"][ob.STATS_KEY]["hp"] == 31
    assert bundle["party"][4] == "Pax Verdant"

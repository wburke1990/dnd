"""Tests for the Foundry pilot import data and the enemy turn plans."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner

from vtt.foundry import bundle as fb
from vtt.foundry import plans as fp

REPO = fb.REPO_ROOT


@pytest.fixture(scope="module")
def built() -> dict[str, Any]:
    return fb.build(REPO)


def _actor(built: dict[str, Any], name: str) -> dict[str, Any]:
    return next(a for a in built["actors"] if a["name"] == name)


def _scene(built: dict[str, Any], map_file: str) -> dict[str, Any]:
    return next(
        s for s in built["scenes"] if s["flags"][fb.FLAG_SCOPE]["source"] == f"maps/{map_file}"
    )


# --- Plans --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("plan", "role", "round_no", "flags", "expected"),
    [
        (fp.SATYRS, "piper", 1, set(), "r1-lullaby"),
        (fp.SATYRS, "rider", 1, set(), "r1-arrows"),
        (fp.SATYRS, "rider", 2, set(), "r2-same-target"),
        (fp.SATYRS, "piper", 2, set(), "r2-fear"),
        (fp.SATYRS, "rider", 4, set(), "r3-ring"),
        (fp.SATYRS, "rider", 4, {"hit_by_pc_last_round"}, "r3-ring-hit"),
        (fp.SATYRS, "rider", 3, {"hound_speed_zero"}, "hound-stuck"),
        (fp.SATYRS, "rider", 3, {"hound_speed_zero", "pc_within_5ft"}, "hound-stuck-melee"),
        (fp.SATYRS, "rider", 3, {"on_foot", "hound_speed_zero"}, "on-foot"),
        (fp.SATYRS, "rider", 3, {"on_foot", "three_down"}, "on-foot"),
        (fp.SATYRS, "rider", 3, {"hound_speed_zero", "three_down"}, "hound-stuck"),
        (fp.SATYRS, "piper", 5, {"three_down"}, "break-off"),
        (fp.SATYRS, "rider", 3, {"ally_on_foot_engaged"}, "cover-ally-on-foot"),
        (fp.SATYRS, "rider", 2, {"party_prone_in_grass"}, "party-prone"),
        (fp.SATYRS, "hound", 3, {"rider_dead"}, "hound-independent"),
        (fp.HUNTERS, "hunter", 1, set(), "r1-through"),
        (fp.HUNTERS, "hunter", 2, set(), "r2-weakest"),
        (fp.HUNTERS, "hunter", 3, {"target_prone"}, "r2-weakest-prone"),
        (fp.HUNTERS, "hunter", 3, {"on_foot"}, "on-foot"),
        (fp.HUNTERS, "hunter", 3, {"hound_speed_zero", "pc_within_5ft"}, "hound-stuck-melee"),
        (fp.HUNTERS, "hound", 2, {"rider_dead"}, "hound-independent"),
    ],
)
def test_select_step(
    plan: fp.Plan, role: str, round_no: int, flags: set[str], expected: str
) -> None:
    assert fp.select_step(plan, role, round_no, flags).id == expected


def test_ridden_hound_has_no_turn_of_its_own() -> None:
    with pytest.raises(fp.NoStepError):
        fp.select_step(fp.SATYRS, "hound", 2, set())


@pytest.mark.parametrize("plan", fp.PLANS)
def test_every_role_has_a_step_every_round(plan: fp.Plan) -> None:
    for role in plan.roles:
        flags = {"rider_dead"} if role == "hound" else set()
        for round_no in range(1, 8):
            assert fp.select_step(plan, role, round_no, flags)


@pytest.mark.parametrize("plan", fp.PLANS)
def test_plan_flags_are_defined(plan: fp.Plan) -> None:
    assert plan.flags_used() <= set(fp.FLAGS)
    data = plan.to_dict()
    assert set(data["flags"]) == plan.flags_used()
    json.dumps(data)


def test_downed_pc_step_waits_for_a_ruling() -> None:
    step = fp.select_step(fp.HUNTERS, "hunter", 3, {"pc_down_on_path"})
    assert step.id == "downed-pc"
    assert step.needs_ruling


def test_plans_quote_their_run_sheets() -> None:
    """Every step's ``sheet`` text is a sentence from its run sheet, word for word."""
    for plan in fp.PLANS:
        raw = (REPO / plan.source).read_text(encoding="utf-8").replace("*", "")
        text = " ".join(raw.split())
        for step in plan.steps:
            if step.id == "hound-independent":
                continue
            assert " ".join(step.sheet.split()) in text, (plan.id, step.id)


def test_run_sheets_still_give_the_plan_numbers() -> None:
    satyrs = " ".join((REPO / fp.SATYR_SHEET).read_text(encoding="utf-8").split())
    for phrase in (
        "AC 14, 31 HP",
        "+5 to hit, range 80/320",
        "DC 13 Wisdom save",
        "or 120 if it Dashes",
        "End every turn 80 feet",
        "Roll once for all eight, at +3",
    ):
        assert phrase in satyrs, phrase
    hunters = " ".join((REPO / fp.HUNTER_SHEET).read_text(encoding="utf-8").split())
    for phrase in (
        "AC 16, 39 HP",
        "End every turn 70 feet or more",
        "Roll once for all four, at +1",
        "DC 13 Strength save or is knocked prone",
    ):
        assert phrase in hunters, phrase


def test_standoff_path_feasible() -> None:
    path = fp.standoff_path((0, -200), (0, 0), [(0, 0)], 80, 80, 120)
    assert path["strike_at"] == [0, -80]
    assert path["inbound_ft"] == 120
    assert path["outbound_ft"] == 0
    assert path["feasible"]


def test_standoff_path_too_long() -> None:
    path = fp.standoff_path((0, -100), (0, 0), [(0, 0)], 10, 70, 120)
    assert path["total_ft"] == 150
    assert not path["feasible"]
    assert path["end_at"] == path["strike_at"]


def test_standoff_path_short_of_target() -> None:
    path = fp.standoff_path((0, -300), (0, 0), [(0, 0)], 80, 80, 120)
    assert path["strike_at"] == [0, -180]
    assert not path["feasible"]


# --- Actors -------------------------------------------------------------------


def test_hunt_creatures_read_from_run_sheets(built: dict[str, Any]) -> None:
    satyr = _actor(built, "Grove satyr")["system"]["attributes"]
    assert (satyr["ac"]["flat"], satyr["hp"]["max"], satyr["init"]["roll"]["bonus"]) == (
        14,
        31,
        "3",
    )
    assert satyr["movement"]["speeds"]["walk"] == "40"
    hound = _actor(built, "Great hound")
    assert hound["system"]["attributes"]["hp"]["max"] == 37
    assert hound["system"]["traits"]["size"] == "lg"
    assert hound["prototypeToken"]["width"] == 2
    hunter = _actor(built, "Maalm hunter")["system"]
    assert hunter["attributes"]["ac"]["flat"] == 16
    assert hunter["abilities"]["cha"]["value"] == 15


def test_attack_items_use_activities(built: dict[str, Any]) -> None:
    satyr = _actor(built, "Grove satyr")
    bow = next(i for i in satyr["items"] if i["name"] == "Shortbow")
    (activity,) = bow["system"]["activities"].values()
    assert activity["type"] == "attack"
    assert activity["attack"] == {
        "bonus": "5",
        "flat": True,
        "type": {"value": "ranged", "classification": "weapon"},
    }
    assert bow["system"]["damage"]["base"]["denomination"] == 6
    assert bow["system"]["range"]["value"] == 80
    charge = next(
        i for i in _actor(built, "Maalm hunter")["items"] if i["name"] == "Lance (charge)"
    )
    (act,) = charge["system"]["activities"].values()
    assert act["damage"]["parts"][0]["number"] == 2


def test_second_hand_parsed(built: dict[str, Any]) -> None:
    halvard = _actor(built, "Halvard Stone")
    attrs = halvard["system"]["attributes"]
    assert (attrs["ac"]["flat"], attrs["hp"]["max"], attrs["movement"]["speeds"]["walk"]) == (
        20,
        54,
        "25",
    )
    assert halvard["prototypeToken"]["disposition"] == 1
    names = {i["name"] for i in halvard["items"]}
    assert {"Warhammer", "Javelin"} <= names
    corvin = _actor(built, "Corvin Lark")
    bow = next(i for i in corvin["items"] if i["name"] == "Longbow")
    assert (bow["system"]["range"]["value"], bow["system"]["range"]["long"]) == (150, 600)


def test_pcs_are_linked_and_gaps_listed(built: dict[str, Any]) -> None:
    pcs = [a for a in built["actors"] if a["type"] == "character"]
    assert len(pcs) == 6
    assert all(a["prototypeToken"]["actorLink"] for a in pcs)
    pax = next(a for a in pcs if a["name"].startswith("Pax"))
    assert pax["img"] == "nila/characters/portraits/pax-verdant.png"
    names = {m["who"] for m in built["missing"] if m["what"] == "token image"}
    assert len(names) == 5
    assert any(c["from"] == "characters/portraits/pax-verdant.png" for c in built["copyFiles"])


def test_companions_present(built: dict[str, Any]) -> None:
    names = {a["name"] for a in built["actors"]}
    assert {"Batrick", "Jasper's owl", "Jubjub", "New Boat", "Ivan", "Vespera", "Gretzky"} <= names


def test_ids_unique_and_well_formed(built: dict[str, Any]) -> None:
    ids = [d["_id"] for d in built["actors"] + built["scenes"]]
    assert len(ids) == len(set(ids))
    assert all(len(i) == 16 and i.isalnum() for i in ids)


# --- Scenes -------------------------------------------------------------------


def test_scenes_use_v14_levels(built: dict[str, Any]) -> None:
    assert len(built["scenes"]) == len(fb.MAPS)
    for scene in built["scenes"]:
        assert "background" not in scene
        (level,) = scene["levels"]
        assert scene["initialLevel"] == level["_id"]
        assert level["background"]["src"].startswith("nila/maps/")
    campground = _scene(built, "Hunt_Campground_I.webp")
    assert campground["grid"]["size"] == 73
    assert campground["flags"][fb.FLAG_SCOPE]["gridDrawn"]
    overview = _scene(built, "the_hunt_map.png")
    assert overview["grid"]["type"] == fb.GRID_GRIDLESS


def test_satyr_scene_tokens(built: dict[str, Any]) -> None:
    scene = _scene(built, "Hunt_Battlefield_I.webp")
    names = [t["name"] for t in scene["tokens"]]
    assert sum(n.startswith("Grove satyr") for n in names) == 8
    assert sum(n.startswith("Great hound") for n in names) == 8
    assert "Halvard Stone" in names
    actor_ids = {a["_id"] for a in built["actors"]}
    assert all(t["actorId"] in actor_ids for t in scene["tokens"])
    level = scene["initialLevel"]
    assert all(t["level"] == level for t in scene["tokens"])
    width = scene["width"] * (1 + 2 * scene["padding"])
    assert all(0 <= t["x"] <= width for t in scene["tokens"])


def test_write_and_cli(tmp_path: Path) -> None:
    result = CliRunner().invoke(fb.main, ["--out", str(tmp_path)])
    assert result.exit_code == 0, result.output
    actor_files = list((tmp_path / "packs" / "actors").glob("*.json"))
    assert len(actor_files) == 20
    doc = json.loads(actor_files[0].read_text(encoding="utf-8"))
    assert doc["_key"] == f"!actors!{doc['_id']}"
    plans = json.loads((tmp_path / "plans.json").read_text(encoding="utf-8"))
    assert {p["id"] for p in plans} == {"satyrs", "mounted-hunters"}
    index = json.loads((tmp_path / "bundle.json").read_text(encoding="utf-8"))
    assert index["foundry"] == fb.FOUNDRY_CORE

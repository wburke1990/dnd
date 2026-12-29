"""Tests for the Foundry pilot import data and the enemy turn plans."""

from __future__ import annotations

import json
import math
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
        (fp.SATYRS, "druid", 0, set(), "r0-pass-without-trace"),
        (fp.SATYRS, "leader", 1, set(), "r1-ambush"),
        (fp.SATYRS, "archer", 1, set(), "r1-ambush"),
        (fp.SATYRS, "piper", 1, set(), "r1-piper-readies"),
        (fp.SATYRS, "leader", 2, set(), "r2-same-two"),
        (fp.SATYRS, "druid", 2, set(), "r2-same-two"),
        (fp.SATYRS, "leader", 2, {"pc_within_90ft"}, "leader-marks"),
        (fp.SATYRS, "leader", 4, {"pc_within_90ft", "mark_up"}, "r3-ring"),
        (fp.SATYRS, "leader", 4, {"pc_within_90ft", "mark_lost"}, "r3-ring"),
        (fp.SATYRS, "archer", 2, {"pc_within_90ft"}, "r2-same-two"),
        (fp.SATYRS, "piper", 2, set(), "r2-piper-fear"),
        (fp.SATYRS, "piper", 3, {"piper_played_last_turn"}, "piper-rides-out"),
        (fp.SATYRS, "piper", 4, set(), "r3-piper-readies"),
        (fp.SATYRS, "leader", 3, {"mark_target_down"}, "r3-ring"),
        (
            fp.SATYRS,
            "leader",
            3,
            {"mark_up", "mark_target_down", "pc_within_90ft"},
            "leader-moves-mark",
        ),
        (fp.SATYRS, "leader", 3, {"mark_target_down", "mark_lost"}, "r3-ring"),
        (fp.SATYRS, "archer", 4, set(), "r3-ring"),
        (fp.SATYRS, "archer", 4, {"hit_by_pc_last_round"}, "r3-ring-hit"),
        (fp.SATYRS, "archer", 3, {"pc_riding_out"}, "bola"),
        (fp.SATYRS, "druid", 3, {"pc_riding_out"}, "r3-ring"),
        (fp.SATYRS, "archer", 3, {"hound_speed_zero"}, "hound-stuck"),
        (fp.SATYRS, "druid", 3, {"hound_speed_zero", "pc_within_5ft"}, "hound-stuck-melee"),
        (fp.SATYRS, "archer", 3, {"on_foot", "hound_speed_zero"}, "on-foot"),
        (fp.SATYRS, "leader", 3, {"on_foot", "two_down"}, "on-foot"),
        (fp.SATYRS, "archer", 3, {"hound_speed_zero", "two_down"}, "hound-stuck"),
        (fp.SATYRS, "piper", 5, {"two_down"}, "break-off"),
        (fp.SATYRS, "archer", 3, {"ally_on_foot_engaged"}, "cover-ally-on-foot"),
        (fp.SATYRS, "druid", 2, {"party_prone_in_grass"}, "party-prone"),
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


def test_satyr_shots_are_capped_and_skip_downed_pcs() -> None:
    """Every bow step caps arrows at four a target and never shoots a PC on 0 HP or a deer."""
    bow_steps = [s for s in fp.SATYRS.steps if s.action.item == fp.BOW]
    assert len(bow_steps) >= 8
    for step in bow_steps:
        assert step.action.attacks == 2, step.id
        assert step.target.max_arrows == 4, step.id
        assert {"unconscious", "deer"} <= set(step.target.skip), step.id
    triggers = {t.id: t for t in fp.SATYRS.triggers}
    assert "mark_target_down" in triggers["target-drops"].sets_flags
    assert "arrow-cap" in triggers


def test_satyrs_keep_150_feet() -> None:
    """No round-by-round step rides closer than 150 ft; the leader marks from where he is."""
    for step in fp.SATYRS.steps:
        if step.rounds[0] < 1 or step.when:
            continue
        move = step.move
        if move.kind == "standoff":
            assert move.approach_ft == 150, step.id
            assert move.end_min_ft == 150, step.id
    for step_id in ("leader-marks", "leader-moves-mark"):
        (step,) = [s for s in fp.SATYRS.steps if s.id == step_id]
        assert step.move.kind == "retreat"
        assert step.move.dash
        assert step.move.end_min_ft == 150
        assert "pc_within_90ft" in step.when


def test_piper_never_shoots() -> None:
    for step in fp.SATYRS.steps:
        if "piper" in step.roles and step.id not in {
            "hound-stuck-melee",
            "hound-stuck",
            "on-foot-melee",
            "on-foot",
        }:
            assert step.action.kind in {"ready", "none"}, step.id


def test_hunters_mark_and_concentration() -> None:
    mark = fp.select_step(fp.SATYRS, "leader", 3, {"pc_within_90ft"})
    assert mark.action.bonus_action == "Hunter's Mark"
    assert fp.select_step(fp.SATYRS, "leader", 3, set()).action.bonus_action == ""
    triggers = {t.id: t for t in fp.SATYRS.triggers}
    assert triggers["concentration-leader"].sets_flags == ("mark_lost",)
    assert "DC 10 or half the damage" in triggers["concentration-leader"].rolls[0]
    assert "DC 10 or half the damage" in triggers["concentration-druid"].rolls[0]
    assert fp.select_step(fp.SATYRS, "leader", 4, {"mark_target_down", "mark_lost"}).id == (
        "r3-ring"
    )


def test_plans_quote_their_run_sheets() -> None:
    """Every step's ``sheet`` text is a sentence from its run sheet, word for word."""
    for plan in fp.PLANS:
        raw = (REPO / plan.source).read_text(encoding="utf-8").replace("*", "")
        text = " ".join(raw.split())
        for step in plan.steps:
            if step.id == "hound-independent":
                continue
            assert " ".join(step.sheet.split()) in text, (plan.id, step.id)
        for trig in plan.triggers:
            if trig.sheet:
                assert " ".join(trig.sheet.split()) in text, (plan.id, trig.id)


def test_run_sheets_still_give_the_plan_numbers() -> None:
    satyrs = " ".join((REPO / fp.SATYR_SHEET).read_text(encoding="utf-8").replace("*", "").split())
    for phrase in (
        "AC 14, 31 HP",
        "+5 to hit, range 150/600",
        "range 30/60, +5 to hit",
        "only on a character who comes within 90 feet of him",
        "keep the distances between them",
        "DC 14 Wisdom save",
        "or 120 if it Dashes",
        "End every turn 150 feet or more from the nearest character",
        "No character takes more than four arrows in a turn",
        "the other four shoot eight arrows a turn",
        "he plays on the first character who comes within 60 feet of him",
        "DC 10 or half the damage",
        "When two of the five satyrs are dead or off their hounds",
        "on round 5 the Second Hand join the party",
        "Roll once for all five, at +3",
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
    satyr = _actor(built, "Grove satyr leader")["system"]["attributes"]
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
    satyr = _actor(built, "Grove satyr archer")
    bow = next(i for i in satyr["items"] if i["name"] == "Composite bow")
    (activity,) = bow["system"]["activities"].values()
    assert activity["type"] == "attack"
    assert activity["attack"] == {
        "bonus": "5",
        "flat": True,
        "type": {"value": "ranged", "classification": "weapon"},
    }
    assert bow["system"]["damage"]["base"]["denomination"] == 6
    assert (bow["system"]["range"]["value"], bow["system"]["range"]["long"]) == (150, 600)
    bola = next(i for i in satyr["items"] if i["name"] == "Bola")
    assert bola["system"]["range"]["value"] == 30
    assert bola["system"]["damage"]["base"]["number"] is None
    (bola_act,) = bola["system"]["activities"].values()
    assert not bola_act["damage"]["includeBase"]
    charge = next(
        i for i in _actor(built, "Maalm hunter")["items"] if i["name"] == "Lance (charge)"
    )
    (act,) = charge["system"]["activities"].values()
    assert act["damage"]["parts"][0]["number"] == 2


def test_satyr_variants_carry_their_spells(built: dict[str, Any]) -> None:
    leader = _actor(built, "Grove satyr leader")
    (mark,) = [i for i in leader["items"] if i["type"] == "spell"]
    assert mark["name"] == "Hunter's Mark"
    assert mark["system"]["activation"]["type"] == "bonus"
    assert mark["system"]["range"]["value"] == "90"
    assert "concentration" in mark["system"]["properties"]
    druid = _actor(built, "Grove satyr druid")
    assert [i["name"] for i in druid["items"] if i["type"] == "spell"] == ["Pass without Trace"]
    piper = _actor(built, "Grove satyr piper")
    assert any(i["name"] == "The pipes" for i in piper["items"])
    assert not any(i["name"] == "Bola" for i in piper["items"])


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
    assert sum(n.startswith("Grove satyr") for n in names) == 5
    assert sum(n.startswith("Great hound") for n in names) == 5
    assert {"Grove satyr leader 1", "Grove satyr druid 2", "Grove satyr piper 3"} <= set(names)
    assert {"Grove satyr archer 4", "Grove satyr archer 5"} <= set(names)
    assert "Halvard Stone" in names
    actor_ids = {a["_id"] for a in built["actors"]}
    assert all(t["actorId"] in actor_ids for t in scene["tokens"])
    level = scene["initialLevel"]
    assert all(t["level"] == level for t in scene["tokens"])
    # The party stand on the map image; the satyrs may stand in the padding past its
    # edge, but every token stays inside the scene's padded canvas.
    g = scene["grid"]["size"]
    ox = round(scene["width"] * scene["padding"] / g) * g
    oy = round(scene["height"] * scene["padding"] / g) * g
    for t in scene["tokens"]:
        assert t["x"] >= 0 and t["x"] + t["width"] * g <= 2 * ox + scene["width"], t["name"]
        assert t["y"] >= 0 and t["y"] + t["height"] * g <= 2 * oy + scene["height"], t["name"]
        if t["disposition"] == 1:
            assert ox <= t["x"] and t["x"] + t["width"] * g <= ox + scene["width"], t["name"]
            assert oy <= t["y"] and t["y"] + t["height"] * g <= oy + scene["height"], t["name"]


def test_satyrs_start_150_ft_out(built: dict[str, Any]) -> None:
    scene = _scene(built, "Hunt_Battlefield_I.webp")
    g = scene["grid"]["size"]

    def centre(t: dict[str, Any]) -> tuple[float, float]:
        return (t["x"] + t["width"] * g / 2, t["y"] + t["height"] * g / 2)

    party = [centre(t) for t in scene["tokens"] if t["disposition"] == 1]
    px = sum(p[0] for p in party) / len(party)
    satyrs = [centre(t) for t in scene["tokens"] if t["name"].startswith("Grove satyr")]
    py = sum(p[1] for p in party) / len(party)
    for x, y in satyrs:
        assert abs(math.hypot(x - px, y - py) - 150 / 5 * g) < g


def test_loot_on_the_actors(built: dict[str, Any]) -> None:
    for name in ("Grove satyr leader", "Grove satyr druid", "Grove satyr piper"):
        actor = _actor(built, name)
        items = {i["name"]: i for i in actor["items"]}
        assert {"Composite bow", "Shortsword", "Arrows"} <= set(items), name
        assert items["Arrows"]["system"]["quantity"] == 20
        assert actor["system"]["currency"] == {"gp": 40}
    archer = {i["name"]: i for i in _actor(built, "Grove satyr archer")["items"]}
    assert archer["Bola"]["system"]["quantity"] == 2
    piper = {i["name"]: i for i in _actor(built, "Grove satyr piper")["items"]}
    assert piper["Pipes"]["type"] == "loot"
    hunter = _actor(built, "Maalm hunter")
    items = {i["name"]: i for i in hunter["items"]}
    assert {"Lance", "Hunting sword", "Scale mail", "Shield"} <= set(items)
    assert items["Scale mail"]["system"]["type"] == {"value": "medium"}
    assert hunter["system"]["currency"] == {"gp": 40}
    hound = {i["name"] for i in _actor(built, "Great hound")["items"]}
    assert "Riding harness" in hound


def test_run_sheets_give_the_loot() -> None:
    satyrs = " ".join((REPO / fp.SATYR_SHEET).read_text(encoding="utf-8").split())
    for phrase in ("a quiver of 20 arrows, a shortsword and a purse of 40 gp", "two bolas each"):
        assert phrase in satyrs, phrase
    hunters = " ".join((REPO / fp.HUNTER_SHEET).read_text(encoding="utf-8").split())
    assert "a lance, a hunting sword (a longsword), scale mail, a shield and a purse of 40 gp" in (
        hunters
    )


def test_write_and_cli(tmp_path: Path) -> None:
    result = CliRunner().invoke(fb.main, ["--out", str(tmp_path)])
    assert result.exit_code == 0, result.output
    actor_files = list((tmp_path / "packs" / "actors").glob("*.json"))
    assert len(actor_files) == 23
    doc = json.loads(actor_files[0].read_text(encoding="utf-8"))
    assert doc["_key"] == f"!actors!{doc['_id']}"
    plans = json.loads((tmp_path / "plans.json").read_text(encoding="utf-8"))
    assert {p["id"] for p in plans} == {"satyrs", "mounted-hunters"}
    index = json.loads((tmp_path / "bundle.json").read_text(encoding="utf-8"))
    assert index["foundry"] == fb.FOUNDRY_CORE

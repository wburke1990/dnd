"""Build Foundry VTT import data for the Brauron hunt fights from the campaign repo.

Targets Foundry core 14.371 with the dnd5e system 6.1.2 (the release current on
29 Dec 2026). Field names come from the dnd5e source at tag ``release-6.1.2``
(``module/data/actor/npc.mjs``, ``templates/attributes.mjs``,
``activity/attack-data.mjs``) and from the Foundry v14 API docs
(``SceneData``, ``LevelData``, ``TokenData``). Two v14/6.x changes shape the
output:

- A v14 Scene has no ``background``; the image sits on a Level
  (``levels[].background.src``) and the scene names it in ``initialLevel``.
- dnd5e 6.x moved speeds to ``attributes.movement.speeds.walk`` and the
  initiative bonus to ``attributes.init.roll.bonus``.

Output, under ``out/`` by default:

- ``packs/actors/*.json`` and ``packs/scenes/*.json``: one document per file
  with ``_id`` and ``_key``, the source format the official ``foundryvtt-cli``
  packs into a compendium (``fvtt package pack``). Each file also loads alone
  through a sidebar document's *Import Data*.
- ``plans.json``: the enemy turn plans from ``plans.py``.
- ``bundle.json``: an index: what was built, the image files to copy into
  Foundry's Data folder, the grid estimates, and what the repo is missing.

Everything is read offline from the markdown and the map files.

Run: ``uv --directory scripts run python -m vtt.foundry.bundle``
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import click
from PIL import Image

from vtt.foundry.plans import HUNTER_SHEET, PLANS, PRESERVE_FILE, SATYR_SHEET

REPO_ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = Path(__file__).resolve().parent / "out"

FOUNDRY_CORE = "14.371"
DND5E_VERSION = "6.1.2"
BUNDLE_FORMAT = "nila-foundry-pilot/1"
FLAG_SCOPE = "nila-pilot"

# Images are copied into Foundry's Data folder under this prefix.
ASSET_PREFIX = "nila"
DEFAULT_TOKEN = "icons/svg/mystery-man.svg"

SECOND_HAND_FILE = Path("characters/the-second-hand.md")
BAT_FILE = Path("characters/the-psychic-bat.md")
SESSION_17 = Path("sessions/session-17.md")
SESSION_19 = Path("sessions/session-19.md")

# CONST values from the v14 API docs.
DISPOSITION = {"friendly": 1, "neutral": 0, "hostile": -1}
DISPLAY_BARS_OWNER = 40
GRID_SQUARE = 1
GRID_GRIDLESS = 0
FOG_OFF = 0  # No walls drawn round the tree stands yet, so token vision is off too.

PCS: tuple[tuple[str, str, str], ...] = (
    ("blackacre", "Sam", "Druid"),
    ("aniess", "Greg", "Rogue 1 / Cleric"),
    ("sarric", "Jeremy", "Ranger"),
    ("jasper", "Doug", "Fighter"),
    ("pax", "Andrew", "Monk"),
    ("peach-boy", "David", "Sorcerer (Wild Magic)"),
)
PARTY_LEVEL = 4  # the-game-preserve.md: "The party come into the preserve at level 4."

# --- Maps --------------------------------------------------------------------

# Hunt_Campground_I/II and The_Hunt_Battlemap_II have a grid drawn on them:
# 28 x 21 squares on a 2048 x 1536 image, so 73.14 px a square (found by
# autocorrelation of the image edges and checked by eye). The four
# Hunt_Battlefield maps and The_Hunt_Battlemap_I are the same art set with no
# grid drawn, so they get the same size as an estimate. Foundry wants a whole
# number of pixels; 73 drifts 4 px across the map.
DRAWN_GRID_PX = 73
GRID_EST_NOTE = "Estimate: same art set as the gridded campground maps (73 px a square)"


@dataclass(frozen=True)
class MapSpec:
    file: str
    title: str
    grid_px: int | None
    grid_drawn: bool
    fight: str
    padding: float = 0.25
    note: str = ""


MAPS: tuple[MapSpec, ...] = (
    MapSpec(
        "Hunt_Battlefield_I.webp",
        "Hunt: grass and woods (dry)",
        DRAWN_GRID_PX,
        False,
        "satyrs",
        note="The driest of the set and the most open grass. The map is 140 x 105 ft, so the "
        "satyrs' 150 ft standoff runs past its edge: the fight moves on to the next hunt map "
        "(the plan's map-edge trigger).",
    ),
    MapSpec(
        "Hunt_Battlefield_II.webp",
        "Hunt: grass and woods (flooded east)",
        DRAWN_GRID_PX,
        False,
        "mounted-hunters",
        padding=0.5,
    ),
    MapSpec(
        "Hunt_Battlefield_III.webp",
        "Hunt: river crossing",
        DRAWN_GRID_PX,
        False,
        "ford",
        note="A single river across the map; fits the ford run sheet (played in sessions 18-19).",
    ),
    MapSpec(
        "Hunt_Battlefield_IV.webp",
        "Hunt: grass and woods (flooded)",
        DRAWN_GRID_PX,
        False,
        "",
    ),
    MapSpec("Hunt_Campground_I.webp", "Hunt: campground", DRAWN_GRID_PX, True, "camp"),
    MapSpec("Hunt_Campground_II.webp", "Hunt: campground II", DRAWN_GRID_PX, True, "camp"),
    MapSpec(
        "The_Hunt_Battlemap_I.jpg",
        "Hunt battlemap I (flooded, jpg)",
        DRAWN_GRID_PX,
        False,
        "",
        note="Looks the same as Hunt_Battlefield_IV, saved as jpg.",
    ),
    MapSpec(
        "The_Hunt_Battlemap_II.jpg",
        "Hunt battlemap II (campground, jpg)",
        DRAWN_GRID_PX,
        True,
        "camp",
        note="Looks the same as the campground maps, saved as jpg.",
    ),
    MapSpec(
        "the_hunt_map.png",
        "The hunt: overview",
        None,
        False,
        "",
        note="A 437 x 448 overview of the preserve with a faint grid; gridless, not a battle map.",
    ),
)


# --- Ids -----------------------------------------------------------------------


def doc_id(kind: str, name: str) -> str:
    """A 16-character id that stays the same across runs, so re-imports update in place."""
    return hashlib.sha1(f"{FLAG_SCOPE}/{kind}/{name}".encode()).hexdigest()[:16]


def asset_path(rel: str) -> str:
    return f"{ASSET_PREFIX}/{rel}"


# --- Reading the repo ------------------------------------------------------------

_TABLE_ROW = re.compile(r"^\|\s*\*\*(?P<name>[^*]+)\*\*\s*\|(?P<body>.*)\|\s*$", re.MULTILINE)
_AC = re.compile(r"\bAC\s+(\d+)\b")
_HP = re.compile(r"\b(\d+)\s+HP\b")
_SPEED = re.compile(r"Speed\s+(\d+)")
_AT_MOD = re.compile(r"\bat\s+([+\-]\d+)")


def table_rows(text: str) -> dict[str, str]:
    """The bold-named rows of a run sheet's stat table, keyed by lower-cased name."""
    return {m.group("name").strip().lower(): m.group("body") for m in _TABLE_ROW.finditer(text)}


def first_int(pattern: re.Pattern[str], text: str) -> int | None:
    match = pattern.search(text)
    return int(match.group(1)) if match else None


_SH_BLOCK = re.compile(
    r"^### (?P<name>[^—\n]+?)\s+—[^\n]*\n+(?P<body>.*?)(?=^### |^## |\Z)",
    re.MULTILINE | re.DOTALL,
)
_SH_AC = re.compile(r"\*\*AC (\d+)\*\*")
_SH_HP = re.compile(r"\*\*HP (\d+)\*\*")
_SH_SPEED = re.compile(r"\*\*Speed (\d+) ft\.\*\*")
_SH_INIT = re.compile(r"\*\*Init ([+\-]\d+)\*\*")
_ATTACK_LINE = re.compile(
    r"^- \*\*(?P<name>[A-Z][A-Za-z ()]+?)\*\* \+(?P<bonus>\d+), \d+ "
    r"\((?P<n>\d+)d(?P<d>\d+)(?: \+ (?P<mod>\d+))?\) (?P<type>[a-z]+)"
    r"(?P<rest>[^\n]*)$",
    re.MULTILINE,
)
_RANGE = re.compile(r"range (\d+)(?:/(\d+))?|thrown (\d+)/(\d+)")


def second_hand_blocks(text: str) -> list[dict[str, Any]]:
    """Each crew member's AC, HP, speed, initiative and attacks from the combat stats."""
    start = text.find("## Combat stats")
    section = text[start:] if start >= 0 else ""
    members: list[dict[str, Any]] = []
    for m in _SH_BLOCK.finditer(section):
        body = m.group("body")
        attacks = []
        for a in _ATTACK_LINE.finditer(body):
            rng = _RANGE.search(a.group("rest"))
            normal = long = None
            if rng:
                normal = int(rng.group(1) or rng.group(3))
                long_s = rng.group(2) or rng.group(4)
                long = int(long_s) if long_s else None
            attacks.append(
                Attack(
                    name=a.group("name").strip(),
                    bonus=int(a.group("bonus")),
                    number=int(a.group("n")),
                    die=int(a.group("d")),
                    mod=int(a.group("mod") or 0),
                    dtype=a.group("type"),
                    range_ft=normal,
                    long_ft=long,
                )
            )
        members.append(
            {
                "name": m.group("name").strip(),
                "ac": first_int(_SH_AC, body),
                "hp": first_int(_SH_HP, body),
                "speed": first_int(_SH_SPEED, body),
                "init": first_int(_SH_INIT, body),
                "attacks": attacks,
            }
        )
    return members


# --- Actor building ----------------------------------------------------------------


@dataclass(frozen=True)
class Attack:
    name: str
    bonus: int
    number: int
    die: int
    mod: int
    dtype: str
    reach: int = 5
    range_ft: int | None = None
    long_ft: int | None = None
    extra: tuple[tuple[int, int, str], ...] = ()
    note: str = ""
    quantity: int = 1


@dataclass(frozen=True)
class Gear:
    """Carried loot: ammunition, armour, a shield, or plain goods.

    ``kind`` is the dnd5e item type (``consumable``, ``equipment`` or ``loot``);
    ``subtype`` is its ``system.type.value`` (``ammo``, ``medium``, ``shield``).
    """

    name: str
    kind: str
    quantity: int = 1
    subtype: str = ""
    armor: int | None = None
    note: str = ""


@dataclass(frozen=True)
class Spell:
    name: str
    level: int
    school: str
    activation: str
    range_ft: int | None
    components: tuple[str, ...]
    text: str
    concentration: bool = True
    duration_hours: int = 1


@dataclass
class Creature:
    name: str
    kind: str  # "npc" or "character"
    ac: int | None
    hp: int | None
    init: int | None
    speed: int | None
    size: str = "med"
    disposition: str = "hostile"
    attacks: list[Attack] = field(default_factory=list)
    features: list[tuple[str, str]] = field(default_factory=list)
    spells: list[Spell] = field(default_factory=list)
    gear: list[Gear] = field(default_factory=list)
    gp: int = 0
    abilities: dict[str, int] = field(default_factory=dict)
    cr: float | None = None
    img: str = DEFAULT_TOKEN
    source: str = ""
    notes: list[str] = field(default_factory=list)
    linked: bool = False
    group: str = ""


TOKEN_SIZE = {"tiny": 0.5, "sm": 1, "med": 1, "lg": 2, "huge": 3, "grg": 4}


def weapon_item(owner: str, atk: Attack) -> dict[str, Any]:
    """A dnd5e 6.x weapon with one attack activity and a flat to-hit bonus."""
    item_id = doc_id("item", f"{owner}/{atk.name}")
    act_id = doc_id("activity", f"{owner}/{atk.name}")
    ranged = atk.range_ft is not None
    # An attack with no damage dice (the bola) carries an empty base damage.
    deals_damage = atk.number > 0
    base_damage: dict[str, Any] = {
        "number": atk.number if deals_damage else None,
        "denomination": atk.die if deals_damage else None,
        "bonus": str(atk.mod) if atk.mod else "",
        "types": [atk.dtype] if atk.dtype else [],
    }
    return {
        "_id": item_id,
        "name": atk.name,
        "type": "weapon",
        "img": "icons/svg/sword.svg",
        "system": {
            "type": {"value": "natural" if atk.name == "Bite" else "simpleM"},
            "equipped": True,
            "proficient": 1,
            "quantity": atk.quantity,
            "description": {"value": f"<p>{atk.note}</p>" if atk.note else ""},
            "damage": {"base": base_damage},
            "range": {
                "reach": None if ranged else atk.reach,
                "value": atk.range_ft,
                "long": atk.long_ft,
                "units": "ft",
            },
            "activities": {
                act_id: {
                    "_id": act_id,
                    "type": "attack",
                    "attack": {
                        "bonus": str(atk.bonus),
                        "flat": True,
                        "type": {
                            "value": "ranged" if ranged else "melee",
                            "classification": "weapon",
                        },
                    },
                    "damage": {
                        "includeBase": deals_damage,
                        "parts": [
                            {"number": n, "denomination": d, "bonus": "", "types": [t]}
                            for n, d, t in atk.extra
                        ],
                    },
                }
            },
        },
    }


def feature_item(owner: str, name: str, text: str) -> dict[str, Any]:
    return {
        "_id": doc_id("item", f"{owner}/{name}"),
        "name": name,
        "type": "feat",
        "img": "icons/svg/book.svg",
        "system": {"description": {"value": f"<p>{text}</p>"}},
    }


def spell_item(owner: str, sp: Spell) -> dict[str, Any]:
    """A dnd5e spell item with its level, school, casting time, range and duration."""
    properties = list(sp.components) + (["concentration"] if sp.concentration else [])
    return {
        "_id": doc_id("item", f"{owner}/{sp.name}"),
        "name": sp.name,
        "type": "spell",
        "img": "icons/svg/daze.svg",
        "system": {
            "description": {"value": f"<p>{sp.text}</p>"},
            "level": sp.level,
            "school": sp.school,
            "properties": properties,
            "activation": {"type": sp.activation, "value": 1},
            "duration": {"value": str(sp.duration_hours), "units": "hour"},
            "range": (
                {"value": str(sp.range_ft), "units": "ft"}
                if sp.range_ft is not None
                else {"units": "self"}
            ),
        },
    }


def gear_item(owner: str, g: Gear) -> dict[str, Any]:
    system: dict[str, Any] = {
        "description": {"value": f"<p>{g.note}</p>" if g.note else ""},
        "quantity": g.quantity,
    }
    if g.subtype:
        system["type"] = {"value": g.subtype}
    if g.armor is not None:
        system["armor"] = {"value": g.armor}
        system["equipped"] = True
    return {
        "_id": doc_id("item", f"{owner}/{g.name}"),
        "name": g.name,
        "type": g.kind,
        "img": "icons/svg/item-bag.svg",
        "system": system,
    }


def actor_doc(c: Creature) -> dict[str, Any]:
    _id = doc_id("actor", c.name)
    attributes: dict[str, Any] = {"movement": {"units": "ft", "speeds": {}}}
    if c.hp is not None:
        attributes["hp"] = {"value": c.hp, "max": c.hp, "temp": 0}
    if c.ac is not None:
        # ac.calc is not persisted in dnd5e 6.1.2; the flat value is.
        attributes["ac"] = {"calc": "flat", "flat": c.ac}
    if c.init is not None:
        attributes["init"] = {"roll": {"bonus": str(c.init)}}
    if c.speed is not None:
        attributes["movement"]["speeds"]["walk"] = str(c.speed)
    system: dict[str, Any] = {
        "attributes": attributes,
        "traits": {"size": c.size},
        "abilities": {k: {"value": v} for k, v in c.abilities.items()},
    }
    if c.gp:
        system["currency"] = {"gp": c.gp}
    if c.kind == "npc":
        system["details"] = {"cr": c.cr if c.cr is not None else 0}
    side = TOKEN_SIZE[c.size]
    items = [weapon_item(c.name, a) for a in c.attacks]
    items += [feature_item(c.name, n, t) for n, t in c.features]
    items += [spell_item(c.name, sp) for sp in c.spells]
    items += [gear_item(c.name, g) for g in c.gear]
    return {
        "_id": _id,
        "_key": f"!actors!{_id}",
        "name": c.name,
        "type": c.kind,
        "img": c.img,
        "system": system,
        "items": items,
        "prototypeToken": {
            "name": c.name,
            "width": side,
            "height": side,
            "texture": {"src": c.img},
            "disposition": DISPOSITION[c.disposition],
            "actorLink": c.linked,
            "bar1": {"attribute": "attributes.hp"},
            "displayBars": DISPLAY_BARS_OWNER,
            "sight": {"enabled": c.kind == "character" or c.disposition == "friendly"},
        },
        "flags": {
            FLAG_SCOPE: {"source": c.source, "notes": c.notes, "group": c.group},
        },
    }


# --- The creatures --------------------------------------------------------------


HUNTERS_MARK = Spell(
    name="Hunter's Mark",
    level=1,
    school="div",
    activation="bonus",
    range_ft=90,
    components=("vocal",),
    text="Bonus action, range 90 ft, concentration. Cast on turn 2 on the character who has "
    "taken the most damage. Every satyr's hit on the marked character deals an extra 1d6. "
    "When the marked character drops, he moves the mark as a bonus action. Cast once.",
)
PASS_WITHOUT_TRACE = Spell(
    name="Pass without Trace",
    level=2,
    school="abj",
    activation="action",
    range_ft=None,
    components=("vocal", "somatic", "material"),
    text="Concentration. Cast before the ambush: the satyrs have Stealth +15. Ends on a "
    "failed concentration save, which matters only before turn 1. Cast once.",
)
CONCENTRATION_NOTE = (
    "Concentration: a Constitution save when hit, DC 10 or half the damage. The run sheet "
    "gives no Constitution save bonus."
)


def satyr_variants(base: Creature) -> list[Creature]:
    """The five satyrs' four kinds: leader, druid, piper and archer (two of these)."""
    pipes = (
        "The pipes",
        "Action, or readied to play on the first character who comes within 60 ft: every "
        "creature within 60 ft that can hear makes a DC 14 Wisdom save. Tune: charmed, "
        "frightened or asleep for 1 minute. A creature that saves is immune to that tune for "
        "24 hours. The piper does not shoot.",
    )
    bola = Attack(
        "Bola",
        5,
        0,
        0,
        0,
        "",
        range_ft=30,
        long_ft=60,
        quantity=2,
        note="In place of both arrows. A creature hit has speed 0 until it, or someone next "
        "to it, uses an action to cut it free.",
    )
    return [
        replace(
            base,
            name="Grove satyr leader",
            spells=[HUNTERS_MARK],
            notes=[*base.notes, "Satyr 1. Gives the orders.", CONCENTRATION_NOTE],
        ),
        replace(
            base,
            name="Grove satyr druid",
            spells=[PASS_WITHOUT_TRACE],
            notes=[*base.notes, "Satyr 2.", CONCENTRATION_NOTE],
        ),
        replace(
            base,
            name="Grove satyr piper",
            features=[*base.features, pipes],
            gear=[
                *base.gear,
                Gear(
                    "Pipes",
                    "loot",
                    note="An ordinary set of pipes. The tunes are the satyr's magic; in anyone "
                    "else's hands they play only music.",
                ),
            ],
            notes=[*base.notes, "Satyr 3."],
        ),
        replace(
            base,
            name="Grove satyr archer",
            attacks=[*base.attacks, bola],
            notes=[*base.notes, "Satyrs 4 and 5."],
        ),
    ]


def hunt_creatures(repo: Path, missing: list[dict[str, str]]) -> list[Creature]:
    """Satyr, great hound and Maalm hunter, with AC/HP/speed read from the run sheets."""
    satyr_rows = table_rows((repo / SATYR_SHEET).read_text(encoding="utf-8"))
    hunter_rows = table_rows((repo / HUNTER_SHEET).read_text(encoding="utf-8"))

    def row(rows: dict[str, str], key: str, sheet: Path) -> str:
        if key not in rows:
            missing.append({"what": f"'{key}' row", "who": sheet.as_posix()})
        return rows.get(key, "")

    satyr = row(satyr_rows, "satyr", SATYR_SHEET)
    hound = row(satyr_rows, "hound", SATYR_SHEET)
    hunter = row(hunter_rows, "hunter", HUNTER_SHEET)
    bite = Attack(
        "Bite",
        5,
        2,
        6,
        3,
        "piercing",
        note="DC 13 Strength save or prone. Advantage when another hound or rider is within "
        "5 ft of the target. Only once its rider is dead.",
    )
    satyr_base = Creature(
        name="Grove satyr",
        kind="npc",
        ac=first_int(_AC, satyr),
        hp=first_int(_HP, satyr),
        init=first_int(_AT_MOD, row(satyr_rows, "initiative", SATYR_SHEET)),
        speed=first_int(_SPEED, satyr),
        cr=1,
        source=SATYR_SHEET.as_posix(),
        group="satyrs",
        attacks=[
            Attack(
                "Composite bow",
                5,
                1,
                6,
                3,
                "piercing",
                range_ft=150,
                long_ft=600,
                note="Two shots a turn, from the saddle at any point in the hound's move. "
                "Disadvantage past 150 ft.",
            ),
            Attack("Shortsword", 5, 1, 6, 3, "piercing"),
            Attack("Ram", 3, 2, 4, 1, "bludgeoning", note="On foot."),
        ],
        features=[("Magic Resistance", "Advantage on saves against spells.")],
        gear=[Gear("Arrows", "consumable", quantity=20, subtype="ammo", note="A quiver of 20.")],
        gp=40,
        notes=[
            "Speed 60 mounted. Stealth +5 (+15 under Pass without Trace), Perception +2. "
            "Counted as CR 1 at party level 5."
        ],
    )
    return [
        *satyr_variants(satyr_base),
        Creature(
            name="Great hound",
            kind="npc",
            ac=first_int(_AC, hound),
            hp=first_int(_HP, hound),
            init=None,
            speed=first_int(_SPEED, hound),
            size="lg",
            cr=1,
            source=f"{SATYR_SHEET.as_posix()}; {PRESERVE_FILE.as_posix()}",
            group="hounds",
            attacks=[bite],
            gear=[Gear("Riding harness", "loot")],
            notes=[
                "While ridden it can only Dash, Disengage or Dodge, on its rider's turn.",
                "No initiative modifier in the repo for a riderless hound.",
            ],
        ),
        Creature(
            name="Maalm hunter",
            kind="npc",
            ac=first_int(_AC, hunter),
            hp=first_int(_HP, hunter),
            init=first_int(_AT_MOD, row(hunter_rows, "initiative", HUNTER_SHEET)),
            speed=30,
            cr=2,
            abilities={"str": 14, "dex": 13, "con": 14, "int": 11, "wis": 12, "cha": 15},
            source=f"{HUNTER_SHEET.as_posix()}; {PRESERVE_FILE.as_posix()}",
            group="hunters",
            attacks=[
                Attack(
                    "Lance",
                    4,
                    1,
                    12,
                    2,
                    "piercing",
                    reach=10,
                    note="Disadvantage against anything within 5 ft.",
                ),
                Attack(
                    "Lance (charge)",
                    4,
                    1,
                    12,
                    2,
                    "piercing",
                    reach=10,
                    extra=((2, 6, "piercing"),),
                    note="After 20 ft straight at the target. DC 13 Strength save or prone. "
                    "The run sheet's quick table says +7; the stat block says +4 to hit "
                    "and +2d6 damage. This item uses the stat block. The same lance as the "
                    "Lance item, not a second one.",
                ),
                Attack("Hunting sword", 4, 1, 8, 2, "slashing", note="A longsword."),
            ],
            gear=[
                Gear("Scale mail", "equipment", subtype="medium", armor=14),
                Gear("Shield", "equipment", subtype="shield", armor=2),
            ],
            gp=40,
            notes=["Speed 60 mounted on a great hound."],
        ),
    ]


def party(repo: Path, missing: list[dict[str, str]]) -> list[Creature]:
    pcs: list[Creature] = []
    portraits = repo / "characters" / "portraits"
    for slug, player, cls in PCS:
        rel = Path("characters") / f"{slug}.md"
        text = (repo / rel).read_text(encoding="utf-8")
        heading = re.search(r"^#\s+(.+?)\s*$", text, re.MULTILINE)
        name = re.split(r"\s+[—-]\s+", heading.group(1))[0] if heading else slug.title()
        img = DEFAULT_TOKEN
        found = sorted(portraits.glob(f"{slug}*")) if portraits.is_dir() else []
        if found:
            img = asset_path(found[0].relative_to(repo).as_posix())
        else:
            missing.append({"what": "token image", "who": f"{name} ({player})"})
        for what in ("HP", "AC", "initiative modifier", "speed", "ability scores", "attacks"):
            missing.append({"what": what, "who": f"{name} ({player})"})
        pcs.append(
            Creature(
                name=name,
                kind="character",
                ac=None,
                hp=None,
                init=None,
                speed=None,
                disposition="friendly",
                img=img,
                source=rel.as_posix(),
                linked=True,
                group="party",
                notes=[f"Player: {player}. Class: {cls}. Level {PARTY_LEVEL}."],
            )
        )
    return pcs


# Session 17 names the five hounds the party took; session 19 says the party
# left them at the shrines.
PARTY_HOUNDS = (
    ("Jubjub", "Sarric"),
    ("New Boat", "Blackacre"),
    ("Ivan", "Jasper"),
    ("Vespera", "Aniess"),
    ("Gretzky", "Pax"),
)


def companions(hound: Creature, missing: list[dict[str, str]]) -> list[Creature]:
    out = [
        Creature(
            name="Batrick",
            kind="npc",
            ac=None,
            hp=None,
            init=None,
            speed=None,
            size="tiny",
            disposition="friendly",
            source=BAT_FILE.as_posix(),
            group="familiars",
            features=[("Shape-Shift", "Bat, centipede or toad."), ("Magic Resistance", "")],
            notes=[
                "Jasper's familiar (amulet of find familiar). A quasit (2024 Monster Manual, "
                "CR 1, Tiny) shown as a bat. The repo says to run it from the books, so its "
                "AC, HP and attacks are not in the repo.",
                "Darkvision 120 ft. Invisibility at will.",
            ],
            cr=1,
        ),
        Creature(
            name="Jasper's owl",
            kind="npc",
            ac=None,
            hp=None,
            init=None,
            speed=None,
            size="tiny",
            disposition="friendly",
            source=SESSION_19.as_posix(),
            group="familiars",
            notes=[
                "Session 19: 'Batrick and Jasper's owl cut down a ripe peach.' No other file "
                "mentions the owl. A quasit cannot take owl shape, so this is a second "
                "creature or a slip in the notes.",
            ],
        ),
    ]
    missing.append({"what": "AC, HP, attacks", "who": "Batrick (quasit; run from the books)"})
    missing.append({"what": "what it is, and its stats", "who": "Jasper's owl (session 19)"})
    for hound_name, rider in PARTY_HOUNDS:
        out.append(
            Creature(
                name=hound_name,
                kind="npc",
                ac=hound.ac,
                hp=hound.hp,
                init=None,
                speed=hound.speed,
                size="lg",
                disposition="friendly",
                attacks=list(hound.attacks),
                source=SESSION_17.as_posix(),
                group="party hounds",
                notes=[
                    f"{rider}'s hound. Charmed by Sarric's Animal Friendship for 24 hours "
                    "(session 17); the party left the hounds at the shrines (session 19).",
                ],
            )
        )
    return out


def second_hand(repo: Path, missing: list[dict[str, str]]) -> list[Creature]:
    text = (repo / SECOND_HAND_FILE).read_text(encoding="utf-8")
    crew: list[Creature] = []
    for block in second_hand_blocks(text):
        name = block["name"]
        for key in ("ac", "hp", "speed", "init"):
            if block[key] is None:
                missing.append({"what": key, "who": f"{name} (the Second Hand)"})
        missing.append({"what": "ability scores", "who": f"{name} (the Second Hand)"})
        crew.append(
            Creature(
                name=name,
                kind="npc",
                ac=block["ac"],
                hp=block["hp"],
                init=block["init"],
                speed=block["speed"],
                disposition="friendly",
                attacks=block["attacks"],
                source=SECOND_HAND_FILE.as_posix(),
                group="the Second Hand",
                notes=["Level 5. Allied NPC: the DM or the agent runs it."],
            )
        )
    return crew


# --- Scenes ----------------------------------------------------------------------


def token_doc(
    actor: dict[str, Any], x_px: float, y_px: float, grid_px: int, level_id: str, suffix: str = ""
) -> dict[str, Any]:
    proto = actor["prototypeToken"]
    name = f"{actor['name']}{suffix}"
    side = proto["width"]
    # Foundry token x/y is the top-left corner; centre the token on the point.
    return {
        "_id": doc_id("token", f"{actor['_id']}/{name}"),
        "name": name,
        "actorId": actor["_id"],
        "actorLink": proto["actorLink"],
        "x": round(x_px - side * grid_px / 2),
        "y": round(y_px - side * grid_px / 2),
        "width": side,
        "height": proto["height"],
        "texture": dict(proto["texture"]),
        "disposition": proto["disposition"],
        "bar1": dict(proto["bar1"]),
        "displayBars": proto["displayBars"],
        "sight": dict(proto["sight"]),
        "level": level_id,
        "hidden": False,
    }


def ring_points(cx: float, cy: float, radius: float, count: int) -> list[tuple[float, float]]:
    return [
        (
            cx + radius * math.cos(2 * math.pi * i / count),
            cy + radius * math.sin(2 * math.pi * i / count),
        )
        for i in range(count)
    ]


def scene_doc(repo: Path, spec: MapSpec, tokens: list[dict[str, Any]]) -> dict[str, Any]:
    rel = f"maps/{spec.file}"
    with Image.open(repo / rel) as img:
        width, height = img.size
    _id = doc_id("scene", spec.file)
    level_id = doc_id("level", spec.file)
    grid = (
        {"type": GRID_SQUARE, "size": spec.grid_px, "distance": 5, "units": "ft"}
        if spec.grid_px
        else {"type": GRID_GRIDLESS, "size": 100, "distance": 5, "units": "ft"}
    )
    return {
        "_id": _id,
        "_key": f"!scenes!{_id}",
        "name": spec.title,
        "width": width,
        "height": height,
        "padding": spec.padding,
        "backgroundColor": "#55602f",
        "grid": grid,
        "tokenVision": False,
        "fog": {"mode": FOG_OFF},
        "environment": {"globalLight": {"enabled": True}, "darknessLevel": 0},
        "levels": [
            {
                "_id": level_id,
                "name": "Ground",
                "elevation": {"bottom": 0, "top": 20},
                "background": {"src": asset_path(rel)},
            }
        ],
        "initialLevel": level_id,
        "tokens": tokens,
        "flags": {
            FLAG_SCOPE: {
                "source": rel,
                "gridDrawn": spec.grid_drawn,
                "gridIsEstimate": bool(spec.grid_px) and not spec.grid_drawn,
                "fight": spec.fight,
                "note": spec.note,
            }
        },
    }


# Satyrs 1 to 5 in the order of the plan's roles: leader, druid, piper, two archers.
SATYR_RIDERS: tuple[str, ...] = (
    "Grove satyr leader",
    "Grove satyr druid",
    "Grove satyr piper",
    "Grove satyr archer",
    "Grove satyr archer",
)
# The satyrs fight from 150 ft, but a hunt map is 140 x 105 ft. The party start at the
# west edge and the satyrs in an arc to the east, 150 ft away, standing in the scene's
# padding past the east edge (0.25 padding leaves 35 ft of margin). The run sheet moves
# the fight to the next map at an edge.
SATYR_START_FT = 150
SATYR_ARC_DEG = 40
PARTY_INSET_SQUARES = 3


def placed_tokens(
    spec: MapSpec,
    repo: Path,
    actors: dict[str, dict[str, Any]],
    friends: list[str],
) -> list[dict[str, Any]]:
    """Hunters: party in the middle, riders in a ring. Satyrs: party west, riders east."""
    if spec.fight not in ("satyrs", "mounted-hunters") or not spec.grid_px:
        return []
    with Image.open(repo / "maps" / spec.file) as img:
        width, height = img.size
    g = spec.grid_px
    level_id = doc_id("level", spec.file)
    offset_x = round(width * spec.padding / g) * g
    offset_y = round(height * spec.padding / g) * g
    cx, cy = offset_x + width / 2, offset_y + height / 2
    if spec.fight == "satyrs":
        cx = offset_x + PARTY_INSET_SQUARES * g
    tokens: list[dict[str, Any]] = []
    for i, name in enumerate(friends):
        col, row = i % 4, i // 4
        tokens.append(
            token_doc(actors[name], cx + (col - 1.5) * g, cy + (row - 1) * g, g, level_id)
        )
    points: list[tuple[float, float]]
    if spec.fight == "satyrs":
        riders = SATYR_RIDERS
        radius = SATYR_START_FT / 5 * g
        step = SATYR_ARC_DEG / (len(riders) - 1)
        angles = [math.radians(-SATYR_ARC_DEG / 2 + i * step) for i in range(len(riders))]
        points = [(cx + radius * math.cos(a), cy + radius * math.sin(a)) for a in angles]
    else:
        riders = ("Maalm hunter",) * 4
        points = ring_points(cx, cy, 70 / 5 * g, len(riders))
    for i, ((x, y), rider_actor) in enumerate(zip(points, riders, strict=True), start=1):
        tokens.append(token_doc(actors["Great hound"], x, y, g, level_id, suffix=f" {i}"))
        tokens.append(token_doc(actors[rider_actor], x, y, g, level_id, suffix=f" {i}"))
    return tokens


# --- Build -----------------------------------------------------------------------


def build(repo: Path = REPO_ROOT) -> dict[str, Any]:
    missing: list[dict[str, str]] = []
    enemies = hunt_creatures(repo, missing)
    hound = next(c for c in enemies if c.name == "Great hound")
    pcs = party(repo, missing)
    allies = companions(hound, missing) + second_hand(repo, missing)
    creatures = enemies + pcs + allies
    actors = {c.name: actor_doc(c) for c in creatures}

    satyr_friends = [c.name for c in pcs] + [c.name for c in allies if c.group != "party hounds"]
    hunter_friends = [c.name for c in pcs]
    scenes = []
    for spec in MAPS:
        friends = satyr_friends if spec.fight == "satyrs" else hunter_friends
        scenes.append(scene_doc(repo, spec, placed_tokens(spec, repo, actors, friends)))

    copy_files = [{"from": f"maps/{m.file}", "to": asset_path(f"maps/{m.file}")} for m in MAPS] + [
        {"from": a["img"].removeprefix(f"{ASSET_PREFIX}/"), "to": a["img"]}
        for a in actors.values()
        if a["img"].startswith(f"{ASSET_PREFIX}/")
    ]
    return {
        "format": BUNDLE_FORMAT,
        "foundry": FOUNDRY_CORE,
        "dnd5e": DND5E_VERSION,
        "actors": list(actors.values()),
        "scenes": scenes,
        "plans": [p.to_dict() for p in PLANS],
        "copyFiles": copy_files,
        "missing": missing,
    }


def write(bundle: dict[str, Any], out_dir: Path) -> list[Path]:
    """Write one file per document, plus plans.json and an index bundle.json."""
    written: list[Path] = []

    def dump(path: Path, data: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        written.append(path)

    for kind in ("actors", "scenes"):
        for doc in bundle[kind]:
            slug = re.sub(r"[^a-z0-9]+", "-", doc["name"].lower()).strip("-")
            dump(out_dir / "packs" / kind / f"{slug}.json", doc)
    dump(out_dir / "plans.json", bundle["plans"])
    index = {
        "format": bundle["format"],
        "foundry": bundle["foundry"],
        "dnd5e": bundle["dnd5e"],
        "actors": [
            {"name": a["name"], "_id": a["_id"], "type": a["type"]} for a in bundle["actors"]
        ],
        "scenes": [
            {"name": s["name"], "_id": s["_id"], "grid": s["grid"], **s["flags"][FLAG_SCOPE]}
            for s in bundle["scenes"]
        ],
        "copyFiles": bundle["copyFiles"],
        "missing": bundle["missing"],
    }
    dump(out_dir / "bundle.json", index)
    return written


@click.command()
@click.option(
    "--out",
    "out_dir",
    type=click.Path(file_okay=False, path_type=Path),
    default=OUT_DIR,
    show_default=True,
)
@click.option(
    "--repo", type=click.Path(file_okay=False, exists=True, path_type=Path), default=REPO_ROOT
)
def main(out_dir: Path, repo: Path) -> None:
    """Write the Foundry pilot import data and list what the repo is missing."""
    bundle = build(repo)
    written = write(bundle, out_dir)
    click.echo(
        f"wrote {len(written)} files to {out_dir}: {len(bundle['actors'])} actors, "
        f"{len(bundle['scenes'])} scenes, {len(bundle['plans'])} plans"
    )
    click.echo(f"missing: {len(bundle['missing'])} items (see bundle.json)")


if __name__ == "__main__":
    main()

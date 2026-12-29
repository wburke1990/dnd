"""Enemy turn plans, encoded from the Brauron hunt run sheets.

Each run sheet tells David what every enemy does each round and what changes
when something goes wrong for them. This module writes that down as data so an
agent driving Foundry can run an enemy turn without the DM steering it:

1. The agent tracks a set of *flags* for each enemy (``hound_speed_zero``,
   ``on_foot`` and so on, listed in ``FLAGS``) and the round number.
2. ``select_step(plan, role, round_no, flags)`` returns the one step that
   applies. Exceptions have a lower ``priority`` number than the round-by-round
   steps, so they win.
3. The step says how to move (``Move``), what to do (``Action``) and whom to
   pick (``Target``, an ordered list of tie-breaks). ``standoff_path`` turns
   the commonest move, "ride in, strike, ride back out", into waypoints.
4. ``Trigger`` entries cover what happens off the enemy's turn: a hound shoved,
   a rider killed, a spell cast in their path.

Anything a step cannot settle by itself is listed in its ``dm`` field: the
players roll their own saves, and the DM rules on surprises. The numbers here
are copied from the run sheets; ``tests/test_foundry_bundle.py`` checks that
the sheets still say them.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

SATYR_SHEET = Path("world/suartleheim-eet/brauron/encounters/the-satyrs-run-sheet.md")
HUNTER_SHEET = Path("world/suartleheim-eet/brauron/encounters/the-mounted-hunters-run-sheet.md")
PRESERVE_FILE = Path("world/suartleheim-eet/brauron/encounters/the-game-preserve.md")

# Every flag a step can test, with what it means. The agent sets these from the
# game state before each enemy turn. Group flags apply to every member.
FLAGS: dict[str, str] = {
    "hound_speed_zero": "This enemy's hound has speed 0: restrained, grappled, or hit by Sentinel",
    "on_foot": "The rider is on foot: its hound is dead, or it fell or was thrown off",
    "rider_dead": "This hound's rider is dead; the hound acts on its own initiative",
    "pc_within_5ft": "A PC is within 5 feet of this enemy",
    "ally_on_foot_engaged": "Group: a PC is in melee with a satyr on foot",
    "party_prone_in_grass": "Group: the PCs are lying prone in the waist-high grass",
    "pc_readied": "Group: a PC has readied an attack against riders coming into range",
    "hit_by_pc_last_round": "This rider took an arrow or a spell from a PC since its last turn",
    "target_prone": "The chosen target is prone",
    "pc_down_on_path": "A PC at 0 HP lies on this rider's path",
    "three_down": "Group: three satyrs are dead or on the ground",
}


@dataclass(frozen=True)
class Move:
    """How the enemy (and the hound under it) moves this turn.

    ``kind`` is one of: ``standoff`` (ride to ``approach_ft`` of the target,
    strike, ride back out until ``end_min_ft`` from the nearest PC),
    ``through`` (ride through the party, striking in passing, and end
    ``end_min_ft`` past it), ``hold`` (stay put), ``close`` (move to 5 ft of
    the target), ``retreat`` (ride directly away from the party), and
    ``away_on_foot`` (walk away from the party).
    """

    kind: str
    max_ft: int
    approach_ft: int | None = None
    end_min_ft: int | None = None
    dash: bool = False
    disengage: bool = False
    avoid: tuple[str, ...] = ()
    ring_side: str = ""
    note: str = ""


@dataclass(frozen=True)
class Action:
    """What the enemy does with its action.

    ``kind`` is ``attack``, ``pipes`` or ``none``. ``item`` names the attack
    item on the actor. ``tune_rule`` says which tune the piper plays.
    """

    kind: str
    item: str = ""
    advantage_when: tuple[str, ...] = ()
    disadvantage_when: tuple[str, ...] = ()
    tune_rule: str = ""
    extra: str = ""


@dataclass(frozen=True)
class Target:
    """Whom to pick. ``order`` is a list of tie-breaks applied in turn.

    Keys the agent computes for each PC: ``sleeping``, ``prone``,
    ``unconscious``, ``lowest_ac``, ``lowest_hp_fraction``, ``isolated``
    (farthest from any ally), ``nearest``, ``failed_save_this_fight``,
    ``not_targeted_by_group`` (a different PC from each rider),
    ``engaging_ally_on_foot``, ``awake``, ``not_immune_to_tune``,
    ``readied_pc`` (avoid: approach from the far side).
    ``sticky`` keeps the same target on later turns until it is down or the
    step's condition ends.
    """

    order: tuple[str, ...]
    sticky: bool = False
    group_same_target: bool = False
    max_riders: int | None = None


@dataclass(frozen=True)
class Step:
    """One rule from the run sheet: who, when, how to move, what to do, at whom."""

    id: str
    roles: tuple[str, ...]
    priority: int
    move: Move
    action: Action
    target: Target
    when: tuple[str, ...] = ()
    unless: tuple[str, ...] = ()
    rounds: tuple[int, int | None] = (1, None)
    dm: tuple[str, ...] = ()
    needs_ruling: bool = False
    sheet: str = ""

    def applies(self, role: str, round_no: int, flags: frozenset[str]) -> bool:
        lo, hi = self.rounds
        if role not in self.roles:
            return False
        if round_no < lo or (hi is not None and round_no > hi):
            return False
        if not set(self.when) <= flags:
            return False
        return not set(self.unless) & flags


@dataclass(frozen=True)
class Trigger:
    """Something that happens outside the enemy's turn, and what follows."""

    id: str
    event: str
    effect: str
    rolls: tuple[str, ...] = ()
    sets_flags: tuple[str, ...] = ()
    automatic: bool = True


@dataclass(frozen=True)
class Plan:
    id: str
    fight: str
    source: str
    initiative: dict[str, Any]
    roles: dict[str, str]
    turn_order: tuple[str, ...]
    steps: tuple[Step, ...]
    triggers: tuple[Trigger, ...] = ()
    ends: str = ""
    open_questions: tuple[str, ...] = ()
    notes: tuple[str, ...] = field(default=())

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["flags"] = {k: FLAGS[k] for k in sorted(self.flags_used())}
        return data

    def flags_used(self) -> set[str]:
        used: set[str] = set()
        for step in self.steps:
            used.update(step.when)
            used.update(step.unless)
        for trig in self.triggers:
            used.update(trig.sets_flags)
        return used


class NoStepError(LookupError):
    """No step in the plan covers this role, round and set of flags."""


def select_step(plan: Plan, role: str, round_no: int, flags: frozenset[str] | set[str]) -> Step:
    """The step to run: the lowest ``priority`` among those that apply."""
    frozen = frozenset(flags)
    matches = [s for s in plan.steps if s.applies(role, round_no, frozen)]
    if not matches:
        raise NoStepError(
            f"{plan.id}: no step for {role} in round {round_no} with {sorted(frozen)}"
        )
    return min(matches, key=lambda s: s.priority)


# --- Geometry ---------------------------------------------------------------

Point = tuple[float, float]


def _dist(a: Point, b: Point) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def nearest_ft(point: Point, party: list[Point]) -> float:
    return min(_dist(point, p) for p in party)


def standoff_path(
    start: Point,
    target: Point,
    party: list[Point],
    approach_ft: float,
    end_min_ft: float,
    max_ft: float,
) -> dict[str, Any]:
    """Waypoints in feet for "ride in to ``approach_ft``, strike, ride out".

    The rider moves straight at the target until ``approach_ft`` away (the
    strike point), then straight away from the party's centre until at least
    ``end_min_ft`` from the nearest PC. Terrain, walls and the map edge are
    not checked; the agent clamps to the scene and the DM rules on blocked
    paths. ``feasible`` is false when the whole ride is longer than ``max_ft``,
    in which case the rider stops at the strike point (or short of it).
    """
    gap = _dist(start, target)
    if gap <= approach_ft:
        strike = start
    else:
        t = (gap - approach_ft) / gap
        strike = (start[0] + (target[0] - start[0]) * t, start[1] + (target[1] - start[1]) * t)
    inbound = _dist(start, strike)
    cx = sum(p[0] for p in party) / len(party)
    cy = sum(p[1] for p in party) / len(party)
    dx, dy = strike[0] - cx, strike[1] - cy
    norm = math.hypot(dx, dy) or 1.0
    ux, uy = dx / norm, dy / norm
    end = strike
    step = 5.0
    outbound = 0.0
    while nearest_ft(end, party) < end_min_ft and outbound < 1000:
        end = (end[0] + ux * step, end[1] + uy * step)
        outbound += step
    total = inbound + outbound
    feasible = total <= max_ft and inbound <= max_ft
    if inbound > max_ft:
        t = max_ft / inbound
        strike = (start[0] + (strike[0] - start[0]) * t, start[1] + (strike[1] - start[1]) * t)
        end = strike
    elif not feasible:
        end = strike
    return {
        "waypoints": [list(start), list(strike), list(end)],
        "strike_at": list(strike),
        "end_at": list(end),
        "inbound_ft": round(inbound, 1),
        "outbound_ft": round(outbound, 1),
        "total_ft": round(total, 1),
        "feasible": feasible,
        "end_nearest_pc_ft": round(nearest_ft(end, party), 1),
    }


# --- Shared pieces -----------------------------------------------------------

DASH_FT = 120  # Hound speed 60, doubled by Dash.
SAVES_BY_PLAYERS = "PCs roll their own saving throws; the agent asks in chat and waits"

HOUND_INDEPENDENT = Step(
    id="hound-independent",
    roles=("hound",),
    priority=5,
    when=("rider_dead",),
    move=Move(kind="close", max_ft=60, note="Moves to the nearest PC"),
    action=Action(
        kind="attack",
        item="Bite",
        advantage_when=("another hound or rider within 5 ft of the target",),
        extra="DC 13 Strength save or prone",
    ),
    target=Target(order=("nearest",)),
    dm=(SAVES_BY_PLAYERS,),
    sheet="The rider is killed. The hound acts on its own from the next round and bites the "
    "nearest character.",
)

MOUNT_TRIGGERS = (
    Trigger(
        id="hound-shoved",
        event="The hound is shoved, dragged or moved against its will",
        effect="Rider falls off, prone within 5 ft of the hound, on a failed save",
        rolls=("Rider: DC 10 Dexterity save",),
        sets_flags=("on_foot",),
    ),
    Trigger(
        id="hound-killed",
        event="The hound drops to 0 HP",
        effect="Rider uses its reaction to land on its feet if it has one; otherwise it falls "
        "prone within 5 ft of the hound. The rider is on foot from now on.",
        sets_flags=("on_foot",),
    ),
    Trigger(
        id="rider-killed",
        event="The rider drops to 0 HP",
        effect="From the next round the hound is its own combatant: add it to the combat with "
        "its own initiative roll and run step hound-independent.",
        sets_flags=("rider_dead",),
    ),
    Trigger(
        id="hound-speed-zero",
        event="Entangle, a grapple, or a Sentinel hit sets the hound's speed to 0",
        effect="The rider stays in the saddle where it is",
        sets_flags=("hound_speed_zero",),
    ),
    Trigger(
        id="spike-growth",
        event="Spike Growth is on the ground",
        effect="The first hound through takes 2d4 for every 5 ft it crosses; every later hound "
        "paths round the area",
        rolls=("2d4 piercing per 5 ft moved in the area",),
        automatic=False,
    ),
)


# --- The satyrs ---------------------------------------------------------------

_SATYR_RIDER_ROLES = ("rider", "piper")

SATYRS = Plan(
    id="satyrs",
    fight="The satyrs: eight grove satyrs on great hounds, day two of the hunt",
    source=SATYR_SHEET.as_posix(),
    initiative={
        "mode": "group",
        "modifier": 3,
        "note": "Roll once for all eight at +3. Ridden hounds act on their riders' turns and "
        "get no combatant of their own.",
    },
    roles={
        "piper": "Satyr 1, who carries the pipes",
        "rider": "Satyrs 2 to 8",
        "hound": "A hound whose rider is dead",
    },
    turn_order=("piper", "rider", "hound"),
    steps=(
        Step(
            id="hound-stuck-melee",
            roles=_SATYR_RIDER_ROLES,
            priority=1,
            when=("hound_speed_zero", "pc_within_5ft"),
            unless=("on_foot",),
            move=Move(kind="hold", max_ft=0),
            action=Action(kind="attack", item="Shortsword"),
            target=Target(order=("nearest",)),
            sheet="When a character closes to 5 feet, he drops the bow and draws the shortsword.",
        ),
        Step(
            id="hound-stuck",
            roles=_SATYR_RIDER_ROLES,
            priority=2,
            when=("hound_speed_zero",),
            unless=("on_foot",),
            move=Move(kind="hold", max_ft=0),
            action=Action(kind="attack", item="Shortbow"),
            target=Target(order=("prone", "lowest_ac")),
            sheet="The satyr stays in the saddle and keeps shooting from where it is.",
        ),
        Step(
            id="on-foot-melee",
            roles=_SATYR_RIDER_ROLES,
            priority=3,
            when=("on_foot", "pc_within_5ft"),
            move=Move(kind="hold", max_ft=0),
            action=Action(
                kind="attack", item="Shortsword", extra="First melee turn: Ram (+3, 2d4 + 1)"
            ),
            target=Target(order=("nearest",)),
            unless=(),
            sheet="A character reaches a satyr on foot. He rams, draws the shortsword, and fights.",
        ),
        Step(
            id="on-foot",
            roles=_SATYR_RIDER_ROLES,
            priority=4,
            when=("on_foot",),
            move=Move(kind="away_on_foot", max_ft=20, note="Speed 40 halved by the grass"),
            action=Action(kind="attack", item="Shortbow"),
            target=Target(order=("prone", "lowest_ac")),
            sheet="On foot in the grass he moves 20 feet a turn. He walks away from the party "
            "and keeps shooting.",
        ),
        HOUND_INDEPENDENT,
        Step(
            id="break-off",
            roles=_SATYR_RIDER_ROLES,
            priority=6,
            when=("three_down",),
            move=Move(kind="retreat", max_ft=DASH_FT, dash=True),
            action=Action(kind="none"),
            target=Target(order=()),
            sheet="When three of the eight satyrs are dead or on the ground, the rest turn "
            "their hounds and ride at 120 feet a turn.",
        ),
        Step(
            id="cover-ally-on-foot",
            roles=("rider",),
            priority=7,
            when=("ally_on_foot_engaged",),
            move=Move(kind="standoff", max_ft=DASH_FT, approach_ft=10, end_min_ft=80, dash=True),
            action=Action(kind="attack", item="Shortbow"),
            target=Target(order=("engaging_ally_on_foot",), max_riders=2),
            sheet="Two riders come in to 10 feet and shoot the character from the saddle.",
        ),
        Step(
            id="party-prone",
            roles=("rider",),
            priority=8,
            when=("party_prone_in_grass",),
            move=Move(kind="standoff", max_ft=DASH_FT, approach_ft=30, end_min_ft=80, dash=True),
            action=Action(kind="attack", item="Shortbow"),
            target=Target(order=("prone", "lowest_ac")),
            sheet="The riders come in to 30 feet to shoot",
        ),
        Step(
            id="r1-lullaby",
            roles=("piper",),
            priority=50,
            rounds=(1, 1),
            move=Move(
                kind="standoff",
                max_ft=DASH_FT,
                approach_ft=60,
                end_min_ft=80,
                dash=True,
                note="Stop where the most PCs are within 60 ft",
            ),
            action=Action(kind="pipes", tune_rule="sleep"),
            target=Target(order=("not_immune_to_tune",)),
            dm=(SAVES_BY_PLAYERS + " (DC 13 Wisdom)",),
            sheet="The piper rides to 60 feet and plays the lullaby.",
        ),
        Step(
            id="r1-arrows",
            roles=("rider",),
            priority=50,
            rounds=(1, 1),
            move=Move(kind="standoff", max_ft=DASH_FT, approach_ft=80, end_min_ft=80, dash=True),
            action=Action(kind="attack", item="Shortbow", advantage_when=("target asleep",)),
            target=Target(order=("sleeping", "prone", "lowest_ac")),
            sheet="Seven arrows go at whoever fails: attacks on a sleeping target have advantage.",
        ),
        Step(
            id="r2-fear",
            roles=("piper",),
            priority=50,
            rounds=(2, 2),
            move=Move(kind="standoff", max_ft=DASH_FT, approach_ft=60, end_min_ft=80, dash=True),
            action=Action(kind="pipes", tune_rule="fear, on the PCs who are awake"),
            target=Target(order=("awake", "not_immune_to_tune")),
            dm=(SAVES_BY_PLAYERS + " (DC 13 Wisdom)",),
            sheet="The piper rides in and plays the fear tune on the characters who are awake",
        ),
        Step(
            id="r2-same-target",
            roles=("rider",),
            priority=50,
            rounds=(2, 2),
            move=Move(kind="standoff", max_ft=DASH_FT, approach_ft=80, end_min_ft=80, dash=True),
            action=Action(kind="attack", item="Shortbow", advantage_when=("target asleep",)),
            target=Target(order=("sleeping", "prone", "lowest_ac"), sticky=True),
            sheet="Seven riders shoot the sleeping character until they wake.",
        ),
        Step(
            id="r3-ring-hit",
            roles=("rider",),
            priority=49,
            rounds=(3, None),
            when=("hit_by_pc_last_round",),
            move=Move(
                kind="standoff",
                max_ft=DASH_FT,
                approach_ft=80,
                end_min_ft=80,
                dash=True,
                ring_side="far side of the ring from the PC who hit it",
            ),
            action=Action(kind="attack", item="Shortbow"),
            target=Target(order=("prone", "lowest_ac")),
            sheet="A rider who takes an arrow or a spell moves to the far side of the ring",
        ),
        Step(
            id="r3-ring",
            roles=("rider",),
            priority=50,
            rounds=(3, None),
            move=Move(
                kind="standoff",
                max_ft=DASH_FT,
                approach_ft=80,
                end_min_ft=80,
                dash=True,
                ring_side="keep the riders spaced evenly round the party",
            ),
            action=Action(kind="attack", item="Shortbow"),
            target=Target(order=("prone", "lowest_ac")),
            sheet="The riders shoot the character with the lowest AC, or a character who is prone.",
        ),
        Step(
            id="r3-pipes",
            roles=("piper",),
            priority=50,
            rounds=(3, None),
            move=Move(kind="standoff", max_ft=DASH_FT, approach_ft=60, end_min_ft=80, dash=True),
            action=Action(
                kind="pipes", tune_rule="the tune the fewest PCs have saved against so far"
            ),
            target=Target(order=("not_immune_to_tune",)),
            dm=(SAVES_BY_PLAYERS + " (DC 13 Wisdom)",),
            sheet="The piper plays whichever tune the fewest characters have saved against.",
        ),
    ),
    triggers=(
        *MOUNT_TRIGGERS,
        Trigger(
            id="pc-readies",
            event="A PC readies an attack for a rider coming into range",
            effect="The PC gets the shot. Riders approach from the far side of the ring from "
            "that PC while the readied action stands.",
            sets_flags=("pc_readied",),
            automatic=False,
        ),
    ),
    ends="Break off when three satyrs are down; a satyr whose hound cannot move stays and "
    "can be caught.",
    notes=(
        "A tune a PC has saved against cannot affect that PC again for 24 hours; keep a list.",
        "A sleeper wakes when hurt or shaken.",
        "Ridden hounds can only Dash, Disengage or Dodge; they never attack while ridden.",
    ),
)


# --- The mounted hunters --------------------------------------------------------

HUNTERS = Plan(
    id="mounted-hunters",
    fight="The mounted hunters: four Maalm hunters with lances on great hounds",
    source=HUNTER_SHEET.as_posix(),
    initiative={
        "mode": "group",
        "modifier": 1,
        "note": "Roll once for all four at +1. They act together.",
    },
    roles={"hunter": "Hunters 1 to 4", "hound": "A hound whose rider is dead"},
    turn_order=("hunter", "hound"),
    steps=(
        Step(
            id="hound-stuck-melee",
            roles=("hunter",),
            priority=1,
            when=("hound_speed_zero", "pc_within_5ft"),
            unless=("on_foot",),
            move=Move(kind="hold", max_ft=0),
            action=Action(kind="attack", item="Hunting sword"),
            target=Target(order=("nearest",)),
            sheet="he drops the lance, draws the sword, and fights from the saddle",
        ),
        Step(
            id="hound-stuck",
            roles=("hunter",),
            priority=2,
            when=("hound_speed_zero",),
            unless=("on_foot",),
            move=Move(kind="hold", max_ft=0),
            action=Action(
                kind="attack", item="Lance", extra="Only at a PC within 10 ft; otherwise none"
            ),
            target=Target(order=("nearest",)),
            sheet="The rider stays in the saddle and lances anyone who comes within 10 feet.",
        ),
        Step(
            id="on-foot",
            roles=("hunter",),
            priority=3,
            when=("on_foot",),
            move=Move(kind="hold", max_ft=15, note="Half speed in the grass; fights where he is"),
            action=Action(kind="attack", item="Hunting sword"),
            target=Target(order=("nearest",)),
            sheet="He drops the lance and fights with the sword where he stands.",
        ),
        HOUND_INDEPENDENT,
        Step(
            id="downed-pc",
            roles=("hunter",),
            priority=10,
            when=("pc_down_on_path",),
            move=Move(kind="standoff", max_ft=DASH_FT, approach_ft=5, end_min_ft=70, dash=True),
            action=Action(kind="attack", item="Lance", extra="Automatic critical within 5 ft"),
            target=Target(order=("unconscious",)),
            needs_ruling=True,
            dm=("Will has not decided whether hunters strike a downed PC; off by default",),
            sheet="A rider who passes a downed character strikes it with the lance as he passes",
        ),
        Step(
            id="r1-through",
            roles=("hunter",),
            priority=50,
            rounds=(1, 1),
            move=Move(
                kind="through",
                max_ft=DASH_FT,
                approach_ft=10,
                end_min_ft=60,
                dash=True,
                note="Ride 60 ft in, strike at 10 ft in passing, carry on 60 ft past the party",
            ),
            action=Action(kind="attack", item="Lance (charge)", extra="DC 13 Strength or prone"),
            target=Target(order=("not_targeted_by_group", "nearest")),
            dm=(
                SAVES_BY_PLAYERS,
                "PCs within 5 ft of a hound's line take opportunity attacks; players declare them",
            ),
            sheet="Every rider takes a different target, and the charge applies to all four",
        ),
        Step(
            id="r2-weakest-prone",
            roles=("hunter",),
            priority=49,
            rounds=(2, None),
            when=("target_prone",),
            move=Move(
                kind="standoff",
                max_ft=60,
                approach_ft=5,
                end_min_ft=30,
                disengage=True,
                note="Disengage instead of Dash; end 30 ft out",
            ),
            action=Action(kind="attack", item="Lance (charge)", extra="Straight roll"),
            target=Target(
                order=("prone", "lowest_ac", "lowest_hp_fraction", "isolated"),
                sticky=True,
                group_same_target=True,
            ),
            dm=(SAVES_BY_PLAYERS,),
            sheet="against a prone character the hound comes to 5 feet instead",
        ),
        Step(
            id="r2-weakest",
            roles=("hunter",),
            priority=50,
            rounds=(2, None),
            move=Move(
                kind="standoff",
                max_ft=DASH_FT,
                approach_ft=10,
                end_min_ft=70,
                dash=True,
                avoid=("spike growth",),
            ),
            action=Action(kind="attack", item="Lance (charge)", extra="DC 13 Strength or prone"),
            target=Target(
                order=("prone", "lowest_ac", "lowest_hp_fraction", "isolated"),
                sticky=True,
                group_same_target=True,
            ),
            dm=(SAVES_BY_PLAYERS,),
            sheet="All four go at that one.",
        ),
    ),
    triggers=(
        *MOUNT_TRIGGERS,
        Trigger(
            id="pc-readies",
            event="A PC readies an attack for a rider coming into reach",
            effect="The PC gets the attack. The hunters ride at a different PC.",
            sets_flags=("pc_readied",),
            automatic=False,
        ),
    ),
    ends="They fight until they are dead.",
    open_questions=("Strike a downed PC (automatic critical), or ignore downed PCs?",),
    notes=(
        "Charge: at least 20 ft straight at the target, +2d6 piercing, DC 13 Strength or prone.",
        "Lance has disadvantage within 5 ft; advantage on a prone target cancels it.",
    ),
)

PLANS: tuple[Plan, ...] = (SATYRS, HUNTERS)

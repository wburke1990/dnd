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
    "two_down": "Group: two of the five satyrs are dead or off their hounds",
    "mark_target_down": "The PC under the leader's Hunter's Mark has dropped to 0 HP",
    "mark_up": "The leader holds Hunter's Mark on a PC",
    "pc_within_90ft": "A PC is within 90 feet of this enemy (the leader's Hunter's Mark range)",
    "mark_lost": "The leader has lost Hunter's Mark: a failed concentration save",
    "piper_played_last_turn": "The piper played the pipes since his last turn",
    "pc_riding_out": "Group: a PC on a hound is riding out after a satyr",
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

    ``kind`` is ``attack``, ``pipes``, ``ready`` (a readied action),
    ``spell`` or ``none``. ``item`` names
    the attack item (or spell) on the actor; ``attacks`` is how many times it
    is used. ``tune_rule`` says which tune the piper plays. ``bonus_action``
    names a spell or item used as a bonus action in the same turn.
    """

    kind: str
    item: str = ""
    attacks: int = 1
    advantage_when: tuple[str, ...] = ()
    disadvantage_when: tuple[str, ...] = ()
    tune_rule: str = ""
    bonus_action: str = ""
    extra: str = ""


@dataclass(frozen=True)
class Target:
    """Whom to pick. ``order`` is a list of tie-breaks applied in turn.

    Keys the agent computes for each PC: ``sleeping``, ``prone``,
    ``unconscious``, ``lowest_ac``, ``lowest_hp_fraction``, ``isolated``
    (farthest from any ally), ``nearest``, ``failed_save_this_fight``,
    ``not_targeted_by_group`` (a different PC from each rider),
    ``engaging_ally_on_foot``, ``awake``, ``not_immune_to_tune``,
    ``readied_pc`` (avoid: approach from the far side), ``within_90ft`` (of
    this enemy), ``marked`` (under
    Hunter's Mark), ``most_damage_taken``, ``holding_deer``, ``riding_out``
    (a PC on a hound riding at a satyr) and ``ridden_hound`` (a hound a PC
    is riding).
    ``sticky`` keeps the same target on later turns until it is down or the
    step's condition ends. ``max_arrows`` caps the attacks the whole group
    makes at one target in a round; once it is reached, later attackers take
    the next target in ``order``. ``skip`` lists keys no attack goes at
    (``unconscious``: a PC on 0 HP; ``deer``: the party's deer).
    """

    order: tuple[str, ...]
    sticky: bool = False
    group_same_target: bool = False
    max_riders: int | None = None
    max_arrows: int | None = None
    skip: tuple[str, ...] = ()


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
    """Something that happens outside the enemy's turn, and what follows.

    ``sheet``, when set, is the run sheet's sentence for it, word for word.
    """

    id: str
    event: str
    effect: str
    rolls: tuple[str, ...] = ()
    sets_flags: tuple[str, ...] = ()
    automatic: bool = True
    sheet: str = ""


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

_SATYR_RIDER_ROLES = ("leader", "druid", "piper", "archer")
_SHOOTERS = ("leader", "druid", "archer")

STANDOFF_FT = 150  # Composite bow normal range; outside a 120-foot cantrip.
BOW = "Composite bow"
MARK_EXTRA = "A hit on the PC under Hunter's Mark deals an extra 1d6"
PAST_RANGE = ("target more than 150 ft away",)
SATYR_SKIP = ("unconscious", "deer")
ARROW_CAP = 4
PIPES_SAVE = SAVES_BY_PLAYERS + " (DC 14 Wisdom); deer save at +0"


def _ring(ring_side: str = "keep the riders spaced evenly round the party") -> Move:
    """Circle at the bow's normal range: the default satyr move."""
    return Move(
        kind="standoff",
        max_ft=DASH_FT,
        approach_ft=STANDOFF_FT,
        end_min_ft=STANDOFF_FT,
        dash=True,
        ring_side=ring_side,
    )


def _volley(*advantage: str) -> Action:
    return Action(
        kind="attack",
        item=BOW,
        attacks=2,
        advantage_when=advantage,
        disadvantage_when=PAST_RANGE,
        extra=MARK_EXTRA,
    )


def _shoot_target(*order: str, sticky: bool = False, max_riders: int | None = None) -> Target:
    return Target(
        order=order,
        sticky=sticky,
        max_riders=max_riders,
        max_arrows=ARROW_CAP,
        skip=SATYR_SKIP,
    )


def _ready_pipes(tune_rule: str) -> Action:
    return Action(
        kind="ready",
        item="The pipes",
        tune_rule=tune_rule,
        extra="Readied action: play on the first PC who comes within 60 ft (trigger "
        "piper-plays). He does not shoot.",
    )


def _mark_and_go() -> Move:
    """The leader stays where he is, casts and shoots, then his hound Dashes him out."""
    return Move(
        kind="retreat",
        max_ft=DASH_FT,
        end_min_ft=STANDOFF_FT,
        dash=True,
        note="Cast and shoot from where he is, then Dash out to 150 ft from the nearest PC",
    )


def _mark_volley(bonus_action: str) -> Action:
    return Action(
        kind="attack",
        item=BOW,
        attacks=2,
        bonus_action=bonus_action,
        disadvantage_when=PAST_RANGE,
        extra=MARK_EXTRA,
    )


SATYRS = Plan(
    id="satyrs",
    fight="The satyrs: five grove satyrs on great hounds, day two of the hunt",
    source=SATYR_SHEET.as_posix(),
    initiative={
        "mode": "group",
        "modifier": 3,
        "note": "Roll once for all five at +3. Ridden hounds act on their riders' turns and "
        "get no combatant of their own.",
    },
    roles={
        "leader": "Satyr 1: gives the orders and casts Hunter's Mark",
        "druid": "Satyr 2: casts Pass without Trace before the ambush",
        "piper": "Satyr 3, who carries the pipes",
        "archer": "Satyrs 4 and 5, who carry bolas as well as bows",
        "hound": "A hound whose rider is dead",
    },
    turn_order=("leader", "druid", "archer", "piper", "hound"),
    steps=(
        Step(
            id="hound-stuck-melee",
            roles=_SATYR_RIDER_ROLES,
            priority=1,
            when=("hound_speed_zero", "pc_within_5ft"),
            unless=("on_foot",),
            move=Move(kind="hold", max_ft=0),
            action=Action(kind="attack", item="Shortsword"),
            target=Target(order=("nearest",), skip=SATYR_SKIP),
            sheet="When a character closes to 5 feet, he drops the bow and draws the shortsword.",
        ),
        Step(
            id="hound-stuck",
            roles=_SATYR_RIDER_ROLES,
            priority=2,
            when=("hound_speed_zero",),
            unless=("on_foot",),
            move=Move(kind="hold", max_ft=0),
            action=_volley(),
            target=_shoot_target("marked", "lowest_ac", "prone"),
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
            target=Target(order=("nearest",), skip=SATYR_SKIP),
            sheet="A character reaches a satyr on foot. He rams, draws the shortsword, and fights.",
        ),
        Step(
            id="on-foot",
            roles=_SATYR_RIDER_ROLES,
            priority=4,
            when=("on_foot",),
            move=Move(kind="away_on_foot", max_ft=20, note="Speed 40 halved by the grass"),
            action=_volley(),
            target=_shoot_target("marked", "lowest_ac", "prone"),
            sheet="On foot in the grass he moves 20 feet a turn. He walks away from the party "
            "and keeps shooting.",
        ),
        HOUND_INDEPENDENT,
        Step(
            id="break-off",
            roles=_SATYR_RIDER_ROLES,
            priority=6,
            when=("two_down",),
            move=Move(kind="retreat", max_ft=DASH_FT, dash=True),
            action=Action(kind="none"),
            target=Target(order=()),
            sheet="When two of the five satyrs are dead or off their hounds, the rest turn "
            "their hounds and ride away at 120 feet a turn.",
        ),
        Step(
            id="cover-ally-on-foot",
            roles=_SHOOTERS,
            priority=7,
            when=("ally_on_foot_engaged",),
            move=Move(
                kind="standoff",
                max_ft=DASH_FT,
                approach_ft=10,
                end_min_ft=10,
                dash=True,
                note="Stay 10 ft from the PC while the satyr on foot is engaged",
            ),
            action=_volley(),
            target=_shoot_target("engaging_ally_on_foot", max_riders=2),
            sheet="Two riders come in to 10 feet and shoot the character from the saddle.",
        ),
        Step(
            id="party-prone",
            roles=_SHOOTERS,
            priority=8,
            when=("party_prone_in_grass",),
            move=Move(
                kind="standoff",
                max_ft=DASH_FT,
                approach_ft=30,
                end_min_ft=STANDOFF_FT,
                dash=True,
            ),
            action=_volley(),
            target=_shoot_target("marked", "prone", "lowest_ac"),
            sheet="The riders come in to 30 feet to shoot",
        ),
        Step(
            id="bola",
            roles=("archer",),
            priority=9,
            when=("pc_riding_out",),
            move=Move(
                kind="standoff",
                max_ft=DASH_FT,
                approach_ft=30,
                end_min_ft=STANDOFF_FT,
                dash=True,
                note="Bola range 30/60",
            ),
            action=Action(
                kind="attack",
                item="Bola",
                extra="In place of both arrows. A creature hit has speed 0 until it, or "
                "someone next to it, uses an action to cut it free.",
            ),
            target=Target(order=("riding_out", "ridden_hound"), skip=SATYR_SKIP),
            sheet="The archers throw them at a character riding out after a satyr, or at a "
            "hound the party are riding.",
        ),
        Step(
            id="piper-rides-out",
            roles=("piper",),
            priority=10,
            when=("piper_played_last_turn",),
            move=Move(
                kind="retreat",
                max_ft=DASH_FT,
                end_min_ft=STANDOFF_FT,
                dash=True,
                note="Dash out until 150 ft from the nearest PC, then ready the pipes again",
            ),
            action=_ready_pipes("the tune the fewest PCs have saved against so far"),
            target=Target(order=("not_immune_to_tune",)),
            dm=(PIPES_SAVE,),
            sheet="On his next turn his hound Dashes him back out to 150.",
        ),
        Step(
            id="r0-pass-without-trace",
            roles=("druid",),
            priority=50,
            rounds=(0, 0),
            move=Move(kind="hold", max_ft=0, note="Out of sight, 150 ft or more from the party"),
            action=Action(
                kind="spell",
                item="Pass without Trace",
                extra="Concentration. The satyrs have Stealth +15 while it lasts.",
            ),
            target=Target(order=()),
            sheet="The druid casts Pass without Trace before the party see them, so the "
            "satyrs have Stealth +15.",
        ),
        Step(
            id="r1-ambush",
            roles=_SHOOTERS,
            priority=50,
            rounds=(1, 1),
            move=_ring("open from 150 ft, hidden in the grass"),
            action=_volley("the satyr is hidden"),
            target=_shoot_target("lowest_ac", "holding_deer"),
            dm=("Run the ambush trigger first: PCs who fail the Perception check are surprised",),
            sheet="Four satyrs shoot from 150 feet, hidden, with advantage: four arrows at the "
            "character who is easiest to hit, and four at whoever holds the deer.",
        ),
        Step(
            id="r1-piper-readies",
            roles=("piper",),
            priority=50,
            rounds=(1, 1),
            move=_ring(),
            action=_ready_pipes("sleep or fear, the DM's choice; the fear tune moves deer"),
            target=Target(order=("not_immune_to_tune",)),
            dm=(PIPES_SAVE,),
            sheet="The piper readies the pipes.",
        ),
        Step(
            id="r2-same-two",
            roles=_SHOOTERS,
            priority=50,
            rounds=(2, 2),
            move=_ring(),
            action=_volley(),
            target=_shoot_target("lowest_ac", "holding_deer", sticky=True),
            sheet="The leader, the druid and the two archers shoot again from 150 feet, at the "
            "same two characters, four arrows at most on each.",
        ),
        Step(
            id="r2-piper-fear",
            roles=("piper",),
            priority=50,
            rounds=(2, 2),
            move=_ring(),
            action=_ready_pipes("fear"),
            target=Target(order=("not_immune_to_tune",)),
            dm=(PIPES_SAVE,),
            sheet="If a character rides at the piper, he plays the fear tune on them when they "
            "come within 60 feet",
        ),
        Step(
            id="leader-moves-mark",
            roles=("leader",),
            priority=47,
            when=("pc_within_90ft", "mark_target_down"),
            unless=("mark_lost",),
            move=_mark_and_go(),
            action=_mark_volley("Hunter's Mark (move the mark)"),
            target=_shoot_target("within_90ft", "most_damage_taken", "lowest_ac", sticky=True),
            sheet="When the marked character drops, he moves the mark to another character "
            "within 90 feet.",
        ),
        Step(
            id="leader-marks",
            roles=("leader",),
            priority=48,
            when=("pc_within_90ft",),
            unless=("mark_up", "mark_lost"),
            move=_mark_and_go(),
            action=_mark_volley("Hunter's Mark"),
            target=_shoot_target("within_90ft", "most_damage_taken", "lowest_ac", sticky=True),
            sheet="On his turn, if a character is within 90 feet, he marks them as a bonus "
            "action, shoots, and his hound Dashes him back out.",
        ),
        Step(
            id="r3-ring-hit",
            roles=_SHOOTERS,
            priority=49,
            rounds=(3, None),
            when=("hit_by_pc_last_round",),
            move=_ring("far side of the ring from the PC who hit it"),
            action=_volley(),
            target=_shoot_target("marked", "lowest_ac", "prone"),
            sheet="A rider who takes an arrow or a spell moves to the far side of the ring "
            "from the character who shot or cast it.",
        ),
        Step(
            id="r3-ring",
            roles=_SHOOTERS,
            priority=50,
            rounds=(3, None),
            move=_ring(),
            action=_volley(),
            target=_shoot_target("marked", "lowest_ac", "prone"),
            sheet="The riders shoot the marked character, then the character with the lowest "
            "AC, or a character who is prone.",
        ),
        Step(
            id="r3-piper-readies",
            roles=("piper",),
            priority=50,
            rounds=(3, None),
            move=_ring(),
            action=_ready_pipes("the tune the fewest PCs have saved against so far"),
            target=Target(order=("not_immune_to_tune",)),
            dm=(PIPES_SAVE,),
            sheet="When a character comes within 60 feet of the piper, he plays whichever tune "
            "the fewest characters have saved against.",
        ),
    ),
    triggers=(
        *MOUNT_TRIGGERS,
        Trigger(
            id="ambush",
            event="Before turn 1, while Pass without Trace holds",
            effect="A PC who beats the satyrs' Stealth +15 is not surprised",
            rolls=("Each PC: Wisdom (Perception) against one group Stealth roll at +15",),
            automatic=False,
            sheet="The party get a Wisdom (Perception) check against the satyrs' Stealth +15; "
            "a character who beats it sees the riders in the grass and is not surprised.",
        ),
        Trigger(
            id="piper-plays",
            event="A PC comes within 60 ft of the piper while he has the pipes readied",
            effect="He plays the readied tune with his reaction: every creature within 60 ft "
            "of him that can hear saves. A deer that fails the fear tune runs 100 ft straight "
            "away from him. Set piper_played_last_turn.",
            rolls=("Each creature within 60 ft: DC 14 Wisdom save; deer at +0",),
            sets_flags=("piper_played_last_turn",),
            sheet="Each turn the piper readies the pipes, and he plays on the first character "
            "who comes within 60 feet of him.",
        ),
        Trigger(
            id="arrow-cap",
            event="Four arrows have gone at one PC this round",
            effect="Every later satyr this round shoots the next PC in its step's target order",
            sheet="No character takes more than four arrows in a turn.",
        ),
        Trigger(
            id="target-drops",
            event="A PC drops to 0 HP",
            effect="No satyr shoots that PC again while it is on 0 HP; the rest of the round's "
            "arrows go at the next target. If it was the marked PC, set mark_target_down; "
            "clear it, and keep mark_up, once the leader moves the mark.",
            sets_flags=("mark_target_down",),
            sheet="The satyrs stop shooting a character who drops to 0 HP and pick the next "
            "target.",
        ),
        Trigger(
            id="concentration-leader",
            event="The leader takes damage while holding Hunter's Mark",
            effect="On a failed save the mark ends (clear mark_up) and the leader does not "
            "recast it",
            rolls=("Leader: Constitution save, DC 10 or half the damage, whichever is higher",),
            sets_flags=("mark_lost",),
            sheet="They make a Constitution save to hold their spell, DC 10 or half the damage.",
        ),
        Trigger(
            id="concentration-druid",
            event="The druid takes damage while holding Pass without Trace",
            effect="On a failed save Pass without Trace ends; before turn 1 the satyrs' Stealth "
            "drops to +5. After turn 1 nothing changes.",
            rolls=("Druid: Constitution save, DC 10 or half the damage, whichever is higher",),
            sheet="If the druid fails, Pass without Trace ends. After turn 1 the satyrs no longer "
            "need it.",
        ),
        Trigger(
            id="scent",
            event="A hidden or invisible PC is within 60 ft of a hound",
            effect="The hound's rider knows where the PC is and can target it",
            sheet="A hidden or invisible character within 60 feet of a hound is found: the "
            "hound's rider knows where they are.",
        ),
        Trigger(
            id="pc-rides-out",
            event="A PC on a hound rides out after a satyr",
            effect="Two satyrs ride toward the deer that PC was holding; the archers use the "
            "bola step",
            sets_flags=("pc_riding_out",),
            sheet="When one rides out, two satyrs ride toward the deer the character was holding.",
        ),
        Trigger(
            id="pc-readies",
            event="A PC readies an attack for a rider coming into range",
            effect="The PC gets the shot. Riders approach from the far side of the ring from "
            "that PC while the readied action stands.",
            sets_flags=("pc_readied",),
            automatic=False,
            sheet="When a character readies, the riders come in on the far side of the ring "
            "from that character.",
        ),
        Trigger(
            id="second-hand-join",
            event="Round 5, if the Second Hand met the party at the tree",
            effect="Four more satyrs fight Cassia's crew off to one side; roll nothing for it. "
            "One of those satyrs falls at the end of each round. On round 5 the Second Hand "
            "join the party's fight.",
            automatic=False,
            sheet="on round 5 the Second Hand join the party.",
        ),
        Trigger(
            id="map-edge",
            event="A satyr or a PC reaches the edge of the current hunt map",
            effect="Activate the next hunt map's scene and place every token on it at the same "
            "distances and bearings from each other as before. The round goes on.",
            automatic=False,
            sheet="when the satyrs or the party reach the edge of a map, move everyone onto the "
            "next map and keep the distances between them.",
        ),
    ),
    ends="Break off when two of the five satyrs are dead or off their hounds; a satyr whose "
    "hound cannot move stays and can be caught. Play the retreat out turn by turn.",
    open_questions=(
        "The run sheet gives no Constitution save bonus for the leader's and druid's "
        "concentration saves.",
    ),
    notes=(
        "All five keep 150 ft from the nearest PC. The leader marks only a PC who comes within "
        "90 ft of him, and keeps his hound's movement for getting away.",
        "Peach Boy has no hound of his own: whatever he rides is slower than a hound.",
        "The piper never shoots; the other four shoot eight arrows a round.",
        "No PC takes more than four arrows in a round, and no arrow goes at a PC on 0 HP.",
        "The satyrs shoot the characters and leave the deer alive.",
        "A tune a PC has saved against cannot affect that PC again for 24 hours; keep a list.",
        "A sleeper wakes when hurt or shaken.",
        "Ridden hounds can only Dash, Disengage or Dodge; they never attack while ridden.",
        "Each spellcaster casts their spell once and holds it by concentration.",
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

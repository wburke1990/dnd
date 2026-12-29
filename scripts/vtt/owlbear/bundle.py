"""Build the Owlbear Rodeo pilot bundle from the campaign repo.

The bundle is one JSON file that a draft Owlbear extension
(``extension/``) reads to set up a room: two scenes (the Brauron map and a
stand-in battlemap), the six PC tokens, and the satyr encounter from
``the-satyrs-run-sheet.md`` with HP, AC and initiative modifier on each token.

Items are shaped after the Owlbear SDK's ``Image`` and ``Shape`` items
(``type``, ``name``, ``layer``, ``position``, ``scale``, ``image``, ``grid``,
``metadata``). Owlbear cannot load files from this Mac, so each image carries
``local_path`` and ``url: null``; phase 2 uploads the images to Owlbear and
the extension matches them back by ``name``.

Everything is read offline from the markdown. Nothing here touches the
network or the TTS install.

Run: ``uv --directory scripts run python -m vtt.owlbear.bundle --out PATH``
"""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import click
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[3]

# Starting numbers for the character sheet extension. They are guesses until the
# players edit them, and fill in whatever a character's markdown does not say.
SHEETS_FILE = Path(__file__).resolve().parent / "extension" / "src" / "sheets.json"

# Metadata keys in Owlbear must be namespaced by a reverse-domain prefix.
NAMESPACE = "nila.dnd.pilot"
STATS_KEY = f"{NAMESPACE}/stats"
BUNDLE_FORMAT = "nila-owlbear-pilot/1"

# Owlbear's default scene grid: 150 scene units per cell, 5 ft per cell.
SCENE_GRID_DPI = 150
SCENE_GRID_SCALE = "5ft"

# The six PCs and their players, from CLAUDE.md.
PCS: tuple[tuple[str, str], ...] = (
    ("blackacre", "Sam"),
    ("aniess", "Greg"),
    ("sarric", "Jeremy"),
    ("jasper", "Doug"),
    ("pax", "Andrew"),
    ("peach-boy", "David"),
)

ENCOUNTER_FILE = Path("world/suartleheim-eet/brauron/encounters/the-satyrs-run-sheet.md")
# The run sheet's five satyrs, each riding a hound, in the order of their jobs.
SATYR_ROLES = ("leader", "druid", "piper", "archer", "archer")
SATYR_START_FT = 150

MAP_FILE = Path("maps/Brauron.jpg")
MAP_PADDED_FILE = Path("maps/padded/Brauron.jpg")
# No map in the repo states its grid. Brauron.jpg has no grid drawn; its
# houses are about 150-200 px across, so about 25 px per 5 ft is a guess.
# Phase 2 sets the real value with Owlbear's grid tool.
MAP_GRID_DPI_GUESS = 25
BATTLEMAP_FILE = Path("maps/Hunt_Battlefield_I.webp")
# The hunt maps are 140 x 105 ft (28 x 21 cells), as measured for the Foundry bundle.
BATTLEMAP_CELLS_WIDE = 28
# Cells in the battle scene, far enough apart that the name labels do not overlap.
PARTY_CELLS = tuple((x, y) for y in (7.5, 10.5, 13.5) for x in (1.5, 5.5))
RIDER_ROWS = (2.5, 6.5, 10.5, 14.5, 18.5)

MIME = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}

_HEADING = re.compile(r"^#\s+(.+?)\s*$", re.MULTILINE)
_AC = re.compile(r"\bAC\s+(\d+)\b")
_HP = re.compile(r"\b(\d+)\s+HP\b|\bHP\s+(\d+)\b")
_INIT = re.compile(r"initiative[^\n+\-]*?([+\-]\d+)", re.IGNORECASE)
_TABLE_ROW = re.compile(r"^\|\s*\*\*(?P<name>[^*]+)\*\*\s*\|(?P<body>.*)\|\s*$", re.MULTILINE)
_AT_MOD = re.compile(r"\bat\s+([+\-]\d+)")


@dataclass
class Stats:
    """Combat numbers for one token. ``None`` means the repo does not say."""

    hp: int | None = None
    ac: int | None = None
    initiative_mod: int | None = None
    source: str = ""
    notes: list[str] = field(default_factory=list)

    def as_metadata(self) -> dict[str, Any]:
        return {
            "hp": self.hp,
            "maxHp": self.hp,
            "ac": self.ac,
            "initiativeMod": self.initiative_mod,
            "source": self.source,
            "notes": list(self.notes),
        }


def stable_id(name: str) -> str:
    """A UUID that stays the same across runs, so re-imports update in place."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{NAMESPACE}/{name}"))


def image_info(repo: Path, rel: Path) -> dict[str, Any]:
    """The SDK ``image`` field for a local file, with ``url`` left for phase 2."""
    path = repo / rel
    with Image.open(path) as img:
        width, height = img.size
    return {
        "url": None,
        "local_path": rel.as_posix(),
        "width": width,
        "height": height,
        "mime": MIME.get(path.suffix.lower(), "application/octet-stream"),
    }


def sheet_name(text: str, slug: str) -> str:
    """The character's name from the sheet's first heading."""
    match = _HEADING.search(text)
    if not match:
        return slug.replace("-", " ").title()
    return re.split(r"\s+[—-]\s+", match.group(1), maxsplit=1)[0].strip()


def first_int(pattern: re.Pattern[str], text: str) -> int | None:
    match = pattern.search(text)
    if not match:
        return None
    value = next(g for g in match.groups() if g is not None)
    return int(value)


def find_portrait(repo: Path, slug: str) -> Path | None:
    """A file in characters/portraits/ named for the PC (``pax`` → ``pax-verdant.png``)."""
    folder = repo / "characters" / "portraits"
    if not folder.is_dir():
        return None
    for path in sorted(folder.iterdir()):
        if path.suffix.lower() not in MIME:
            continue
        if path.stem == slug or path.stem.startswith(f"{slug}-"):
            return path.relative_to(repo)
    return None


def pc_stats(text: str, rel: Path) -> Stats:
    """HP, AC and initiative as written on the sheet. The sheets mostly omit them."""
    return Stats(
        hp=first_int(_HP, text),
        ac=first_int(_AC, text),
        initiative_mod=first_int(_INIT, text),
        source=rel.as_posix(),
    )


def guessed_stats(name: str) -> dict[str, int]:
    """HP, AC and initiative modifier from the extension's starting sheets."""
    for sheet in json.loads(SHEETS_FILE.read_text(encoding="utf-8")):
        if sheet["name"] == name:
            dex = (sheet["abilities"]["dex"] - 10) // 2
            return {
                "hp": sheet["maxHp"],
                "ac": sheet["ac"],
                "initiative_mod": dex + sheet.get("initiativeBonus", 0),
            }
    return {}


def fill_guesses(stats: Stats, guesses: dict[str, int]) -> None:
    """Put a guess in each gap, and note which numbers are guesses."""
    filled = [key for key in guesses if getattr(stats, key) is None]
    for key in filled:
        setattr(stats, key, guesses[key])
    if filled:
        stats.notes.append(f"Guessed: {', '.join(filled)}.")


def parse_run_sheet(text: str) -> dict[str, dict[str, str]]:
    """The bold-named rows of a run sheet's stat table, keyed by lower-cased name."""
    rows: dict[str, dict[str, str]] = {}
    for match in _TABLE_ROW.finditer(text):
        rows[match.group("name").strip().lower()] = {
            "name": match.group("name").strip(),
            "body": match.group("body").strip(),
        }
    return rows


def creature_stats(rows: dict[str, dict[str, str]], key: str, rel: Path) -> Stats:
    """HP and AC from the creature's row; the initiative row gives the group modifier."""
    body = rows.get(key, {}).get("body", "")
    stats = Stats(hp=first_int(_HP, body), ac=first_int(_AC, body), source=rel.as_posix())
    return stats


def token_item(
    name: str,
    layer: str,
    cell: tuple[float, float],
    stats: Stats,
    image: dict[str, Any] | None,
    extra: dict[str, Any],
) -> dict[str, Any]:
    """One token. With an image it is an SDK Image item; without, a labelled circle Shape."""
    position = {"x": cell[0] * SCENE_GRID_DPI, "y": cell[1] * SCENE_GRID_DPI}
    metadata = {STATS_KEY: {**stats.as_metadata(), **extra}}
    base: dict[str, Any] = {
        "id": stable_id(name),
        "name": name,
        "layer": layer,
        "position": position,
        "rotation": 0,
        "scale": {"x": 1, "y": 1},
        "visible": True,
        "locked": False,
        "metadata": metadata,
    }
    if image is not None:
        # grid.dpi = image width makes the token one cell wide; the offset
        # centres the image on its position.
        base.update(
            type="IMAGE",
            image=image,
            grid={
                "dpi": image["width"],
                "offset": {"x": image["width"] / 2, "y": image["height"] / 2},
            },
        )
    else:
        base.update(
            type="SHAPE",
            shapeType="CIRCLE",
            width=SCENE_GRID_DPI,
            height=SCENE_GRID_DPI,
            style={
                "fillColor": "#7a3b2e" if layer == "CHARACTER" else "#555555",
                "fillOpacity": 1,
                "strokeColor": "#ffffff",
                "strokeOpacity": 1,
                "strokeWidth": 5,
                "strokeDash": [],
            },
            text={"plainText": name[:2].upper()},
        )
    return base


def map_item(name: str, image: dict[str, Any], dpi_guess: int) -> dict[str, Any]:
    return {
        "id": stable_id(f"map/{name}"),
        "type": "IMAGE",
        "name": name,
        "layer": "MAP",
        "position": {"x": 0, "y": 0},
        "rotation": 0,
        "scale": {"x": 1, "y": 1},
        "visible": True,
        "locked": True,
        "image": image,
        "grid": {"dpi": dpi_guess, "offset": {"x": 0, "y": 0}},
        "metadata": {STATS_KEY: {"gridDpiIsGuess": True}},
    }


def build_bundle(repo: Path = REPO_ROOT) -> dict[str, Any]:
    """Read the repo and return the pilot bundle as a JSON-ready dict."""
    missing: list[dict[str, str]] = []

    # --- PCs -------------------------------------------------------------
    pcs: list[dict[str, Any]] = []
    # Cell (40, 30) at the guessed grid is the market square on Brauron.jpg.
    party_start = (40.0, 30.0)
    for index, (slug, player) in enumerate(PCS):
        rel = Path("characters") / f"{slug}.md"
        text = (repo / rel).read_text(encoding="utf-8")
        name = sheet_name(text, slug)
        stats = pc_stats(text, rel)
        portrait = find_portrait(repo, slug)
        image = image_info(repo, portrait) if portrait else None
        if image is None:
            missing.append({"what": "portrait", "who": name, "player": player})
        for label, value in (
            ("hp", stats.hp),
            ("ac", stats.ac),
            ("initiative modifier", stats.initiative_mod),
        ):
            if value is None:
                missing.append({"what": label, "who": name, "player": player})
        fill_guesses(stats, guessed_stats(name))
        cell = (party_start[0] + (index % 3), party_start[1] + index // 3)
        pcs.append(
            token_item(name, "CHARACTER", cell, stats, image, {"player": player, "kind": "pc"})
        )

    # --- Encounter ---------------------------------------------------------
    text = (repo / ENCOUNTER_FILE).read_text(encoding="utf-8")
    rows = parse_run_sheet(text)
    init_row = rows.get("initiative", {}).get("body", "")
    satyr_init = first_int(_AT_MOD, init_row)
    satyr = creature_stats(rows, "satyr", ENCOUNTER_FILE)
    satyr.initiative_mod = satyr_init
    satyr.notes.append("One initiative roll for all five satyrs.")
    hound = creature_stats(rows, "hound", ENCOUNTER_FILE)
    hound.notes.append(
        "While ridden it acts on its rider's turn. Once the rider is dead it acts "
        "on its own; the run sheet gives no initiative modifier for that."
    )
    for label, stats in (("Satyr", satyr), ("Hound", hound)):
        for field_name in ("hp", "ac"):
            if getattr(stats, field_name) is None:
                missing.append({"what": field_name, "who": label, "player": ""})
    if satyr_init is None:
        missing.append({"what": "initiative modifier", "who": "Satyr", "player": ""})

    # The party stand in from the west edge and the riders in a line past the east
    # edge, 150 ft from the nearest character by Owlbear's chessboard measure.
    arrival = [
        {"x": x * SCENE_GRID_DPI, "y": y * SCENE_GRID_DPI} for x, y in PARTY_CELLS[: len(pcs)]
    ]
    fighters = [{**pc, "position": place} for pc, place in zip(pcs, arrival, strict=True)]
    creatures: list[dict[str, Any]] = []
    front = max(x for x, _y in PARTY_CELLS)
    for i, (role, row) in enumerate(zip(SATYR_ROLES, RIDER_ROWS, strict=True), start=1):
        cell = (front + SATYR_START_FT / 5, row)
        satyr_name = f"Satyr {i}"
        hound_name = f"Hound {i}"
        creatures.append(
            token_item(
                satyr_name,
                "CHARACTER",
                cell,
                satyr,
                None,
                {"kind": "monster", "group": "satyrs", "role": role, "mount": hound_name},
            )
        )
        creatures.append(
            token_item(
                hound_name,
                "MOUNT",
                cell,
                hound,
                None,
                {"kind": "monster", "group": "hounds", "rider": satyr_name},
            )
        )

    # --- Scenes ------------------------------------------------------------
    brauron = image_info(repo, MAP_FILE)
    brauron["padded_path"] = MAP_PADDED_FILE.as_posix()
    battlemap = image_info(repo, BATTLEMAP_FILE)
    scenes = [
        {
            "name": "Brauron",
            "grid": {"type": "SQUARE", "dpi": SCENE_GRID_DPI, "scale": SCENE_GRID_SCALE},
            "fog": {"filled": True},
            "items": [map_item("Brauron", brauron, MAP_GRID_DPI_GUESS), *pcs],
        },
        {
            "name": "The game preserve (stand-in battlemap)",
            "grid": {"type": "SQUARE", "dpi": SCENE_GRID_DPI, "scale": SCENE_GRID_SCALE},
            "fog": {"filled": False},
            "partyArrival": arrival,
            "items": [
                map_item(
                    "Game preserve", battlemap, round(battlemap["width"] / BATTLEMAP_CELLS_WIDE)
                ),
                *creatures,
                *fighters,
            ],
        },
    ]

    return {
        "format": BUNDLE_FORMAT,
        "namespace": NAMESPACE,
        "statsKey": STATS_KEY,
        "scenes": scenes,
        "party": [item["name"] for item in pcs],
        "encounter": {
            "source": ENCOUNTER_FILE.as_posix(),
            "scene": scenes[1]["name"],
            "initiative": [
                {"group": "satyrs", "modifier": satyr_init, "members": len(SATYR_ROLES)},
                {"group": "pcs", "modifier": None, "members": len(pcs)},
            ],
            "notes": [
                "The repo has no bestiary entry for the grove satyrs or their hounds; "
                "the stats come from the run sheet's own table.",
            ],
        },
        "missing": missing,
    }


@click.command()
@click.option(
    "--out",
    "out_path",
    type=click.Path(dir_okay=False, path_type=Path),
    default=Path(__file__).resolve().parent / "out" / "pilot-bundle.json",
    show_default=True,
    help="Where to write the bundle JSON.",
)
@click.option(
    "--repo",
    type=click.Path(file_okay=False, exists=True, path_type=Path),
    default=REPO_ROOT,
    help="Repo root to read from.",
)
def main(out_path: Path, repo: Path) -> None:
    """Write the Owlbear pilot bundle and list what the repo is missing."""
    bundle = build_bundle(repo)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(bundle, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    count = sum(len(scene["items"]) for scene in bundle["scenes"])
    click.echo(f"wrote {out_path} ({count} items in {len(bundle['scenes'])} scenes)")
    for gap in bundle["missing"]:
        who = f"{gap['who']} ({gap['player']})" if gap["player"] else gap["who"]
        click.echo(f"missing: {gap['what']} for {who}")


if __name__ == "__main__":
    main()

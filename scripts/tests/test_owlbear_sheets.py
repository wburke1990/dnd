"""The character sheet's starting numbers fill the gaps in the bundle's PC stats."""

import json

from vtt.owlbear import bundle as ob


def test_every_pc_token_has_a_starting_sheet() -> None:
    names = {sheet["name"] for sheet in json.loads(ob.SHEETS_FILE.read_text(encoding="utf-8"))}
    for slug, _player in ob.PCS:
        text = (ob.REPO_ROOT / "characters" / f"{slug}.md").read_text(encoding="utf-8")
        assert ob.sheet_name(text, slug) in names


def test_guesses_only_fill_gaps() -> None:
    stats = ob.Stats(hp=12)
    ob.fill_guesses(stats, {"hp": 44, "ac": 16, "initiative_mod": 1})
    assert (stats.hp, stats.ac, stats.initiative_mod) == (12, 16, 1)
    assert stats.notes == ["Guessed: ac, initiative_mod."]


def test_guessed_initiative_includes_the_extra_bonus() -> None:
    assert ob.guessed_stats("Pax Verdant")["initiative_mod"] == 5
    assert ob.guessed_stats("Nobody") == {}

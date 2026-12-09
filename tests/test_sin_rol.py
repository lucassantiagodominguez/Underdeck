"""Cards the plan summary called "sin rol" though they clearly have one (Lucas 9/12, his Thrasios/Tymna and the
Malcolm/Tana list): mana from an ability that isn't "{T}: Add" (Bloom Tender, Wall of Roots, Arbor Elf, Carpet of
Flowers), a creature whose typal text counts or triggers on itself (Malcolm is a Pirate, Priest of Titania an Elf),
cheap cantrips (card selection) and extra-turn spells. Families, not cards."""
from __future__ import annotations

from pathlib import Path

import pytest

from commander_builder.collection import parse_deck
from commander_builder.engine import roles_of
from commander_builder.roles import tag_card

HERE = Path(__file__).parent


def ramp(db, name):
    c = tag_card(db.get(name))
    return "ramp" in roles_of(c) or ("ramp" in c.tags["narrow"]["roles"] and not c.tags["narrow"]["needs"])


@pytest.mark.parametrize("name", ["Bloom Tender", "Faeburrow Elder", "Wall of Roots", "Arbor Elf", "Carpet of Flowers",
                                  "Priest of Titania", "Elvish Archdruid", "Malcolm, Keen-Eyed Navigator",
                                  "Llanowar Elves", "Utopia Sprawl"])
def test_mana_abilities_are_ramp(db, name):
    assert ramp(db, name), name


@pytest.mark.parametrize("name", ["Lightning Greaves", "Goblin Recruiter", "Elvish Champion", "Voltaic Key"])
def test_not_ramp(db, name):
    assert not ramp(db, name), name


def _loose(engine, path, cmd, partner):
    deck, _ = parse_deck(path.read_text())
    return set(engine.analyze(deck, cmd, 5, partner=partner)["plan"]["loose"])


def test_thrasios_loose(engine, combos_loaded):
    loose = _loose(engine, HERE / "real" / "thrasios.txt", "Thrasios, Triton Hero", "Tymna the Weaver")
    assert not loose & {"Bloom Tender", "Faeburrow Elder", "Malcolm, Keen-Eyed Navigator"}, loose


def test_malcolm_tana_loose(engine, combos_loaded):
    loose = _loose(engine, HERE / "decks" / "b5" / "malcolm_tana.txt", "Malcolm, Keen-Eyed Navigator", "Tana, the Bloodsower")
    assert not loose & {"Wall of Roots", "Preordain", "Carpet of Flowers", "Arbor Elf", "Final Fortune"}, loose

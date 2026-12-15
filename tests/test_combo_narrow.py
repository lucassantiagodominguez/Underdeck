"""Inalla + Wanderwine Prophets (Lucas 15/12: "Inalla no debería ofrecer Wanderwine Prophets?").

Wanderwine Prophets alone is "narrow" (it champions a Merfolk, and Inalla's deck has none), so the build left it out of
the combo search too. But Inalla's token copy champions the original Prophets: infinite turns with the commander + 1 card.
Family, not card: a card whose text does nothing alone still counts as a combo piece; only the combo path can add it, it
never fills a role slot. Bracket 3 still bans chaining extra turns."""
from __future__ import annotations

import gzip
from collections import Counter
from pathlib import Path

import pytest

from commander_builder.collection import Collection
from commander_builder.engine import DUD_REASONS, Engine

HERE = Path(__file__).parent
INALLA, PROPHETS = "Inalla, Archmage Ritualist", "Wanderwine Prophets"


@pytest.fixture(scope="module")
def real_engine(db, combos_loaded):
    col = Collection(db)
    with gzip.open(HERE / "real" / "coleccion.txt.gz", "rt") as f:
        col.add(Counter({n: 1 for n in f.read().split("\n") if n}))
    return Engine(db, col, log=lambda m: None)


def _line(res):
    return [c for c in res.combos if set(c.cards) == {INALLA, PROPHETS}]


def test_narrow_alone(real_engine, db):
    from commander_builder.roles import commander_profile
    p = real_engine.score(db.get(PROPHETS), commander_profile(db.get(INALLA)))
    assert set(p.reasons) & DUD_REASONS  # the premise: alone it does nothing here


@pytest.mark.parametrize("bracket", [4, 5])
def test_inalla_runs_wanderwine(real_engine, bracket):
    res = real_engine.build(INALLA, bracket, with_upgrades=False)
    assert _line(res), [c.short() for c in res.combos]
    assert PROPHETS in {p.card.name for p in res.picks}


def test_b3_no_infinite_turns(real_engine):
    res = real_engine.build(INALLA, 3, with_upgrades=False)
    assert not _line(res) and not any(set(c.cards) == {INALLA, PROPHETS} for c in res.combo_alts)

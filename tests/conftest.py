"""Shared fixtures. Tests that need the Scryfall card base or the Spellbook combo list are skipped when they're missing.

Where they come from (first that exists):
  cards:  $UNDERDECK_CARDS, ~/.commander-builder/oracle-cards.jsonl.gz ($COMMANDER_BUILDER_CACHE)
  combos: $UNDERDECK_COMBOS, <cache>/combos.json.gz, _site/data/combos.json.gz
"""
from __future__ import annotations

import os
from collections import Counter
from pathlib import Path

import pytest

os.environ.setdefault("UNDERDECK_NO_TOURNEY", "1")  # builds stay deterministic and offline; tests inject the data

ROOT = Path(__file__).resolve().parent.parent


def _first(*paths):
    for p in paths:
        if p and Path(p).exists():
            return Path(p)
    return None


@pytest.fixture(scope="session")
def db():
    from commander_builder.carddb import CACHE_DIR, CardDB
    path = _first(os.environ.get("UNDERDECK_CARDS"), CACHE_DIR / "oracle-cards.jsonl.gz")
    if not path:
        pytest.skip("no Scryfall card base (set UNDERDECK_CARDS)")
    return CardDB.load(path, log=lambda m: None)


@pytest.fixture(scope="session")
def combos_loaded():
    from commander_builder import combos
    from commander_builder.carddb import CACHE_DIR
    if combos.is_loaded():
        return True
    path = _first(os.environ.get("UNDERDECK_COMBOS"), CACHE_DIR / "combos.json.gz", ROOT / "_site" / "data" / "combos.json.gz")
    if not path:
        pytest.skip("no Commander Spellbook combo list (set UNDERDECK_COMBOS)")
    combos.load_offline(path)
    return True


@pytest.fixture(scope="session")
def everything(db):
    """A collection that owns every legal card: tests what the engine picks when nothing is missing."""
    from commander_builder.collection import Collection
    col = Collection(db)
    col.add(Counter({c.name: 1 for c in db.cards if c.legal}))
    return col


@pytest.fixture(scope="session")
def engine(db, everything):
    from commander_builder.engine import Engine
    return Engine(db, everything, log=lambda m: None)


@pytest.fixture(scope="session")
def builds(engine, combos_loaded):
    """Cache: the same build is used by several tests."""
    cache = {}

    def get(commander, bracket, partner=None):
        key = (commander, partner, bracket)
        if key not in cache:
            cache[key] = engine.build(commander, bracket, partner=partner, with_upgrades=False)
        return cache[key]
    return get

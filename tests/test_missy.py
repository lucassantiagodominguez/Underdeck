"""Missy (Lucas 16/12: "¿el mazo que me ofrece la app para Missy está bien?").

Families, not cards:
- a commander that cashes in on ANY creature dying (Missy, Syr Konrad) wants symmetric wipes: they're fuel, not a hit
  on its own board;
- a commander that counts artifact CREATURES: a mana rock, a Treasure or an artifact-spell payoff isn't its plan;
- filler stops taking generic ramp once the quota (+ RAMP_SLACK) is met."""
from __future__ import annotations

import gzip
from collections import Counter
from pathlib import Path

import pytest

from commander_builder.collection import Collection
from commander_builder.engine import RAMP_SLACK, Engine, PICK_ROLES
from commander_builder.roles import commander_profile, synergy

HERE = Path(__file__).parent


@pytest.fixture(scope="module")
def real_engine(db, combos_loaded):
    col = Collection(db)
    with gzip.open(HERE / "real" / "coleccion.txt.gz", "rt") as f:
        col.add(Counter({n: 1 for n in f.read().split("\n") if n}))
    return Engine(db, col, log=lambda m: None)


def test_profile(db):
    p = commander_profile(db.get("Missy"))
    assert p["any_death"] and p["themes"]["artifacts"].get("creature_only")
    assert commander_profile(db.get("Syr Konrad, the Grim"))["any_death"]
    assert not commander_profile(db.get("Meren of Clan Nel Toth"))["any_death"]  # its OWN creatures only


def test_artifact_creatures_only(db):
    p = commander_profile(db.get("Missy"))
    for n in ("Mind Stone", "Commander's Sphere", "Storm-Kiln Artist"):
        assert "artifacts" not in synergy(db.get(n), p)[1], n
    for n in ("Cyberman Patrol", "Cybermen Squadron"):
        assert "artifacts" in synergy(db.get(n), p)[1], n


@pytest.fixture(scope="module")
def missy_b4(real_engine):
    return real_engine.build("Missy", 4, with_upgrades=False)


def test_wipes_are_fuel(missy_b4):
    names = {p.card.name for p in missy_b4.picks}
    assert missy_b4.role_counts["wipe"] >= 2
    assert names & {"Blasphemous Act", "Toxic Deluge", "Damnation", "Killing Wave"}
    assert "own_board" not in missy_b4.scored["Blasphemous Act"].reasons


def test_generic_ramp_capped(missy_b4):
    t = missy_b4.targets["ramp"]
    generic = [p for p in missy_b4.picks if not p.card.is_land and "ramp" in p.reasons and p.synergy < 1.0
               and not set(p.reasons) & (PICK_ROLES - {"ramp"}) and p.forced_by in ("sinergia", "calidad")]
    assert sum("ramp" in p.reasons for p in missy_b4.picks if not p.card.is_land) <= t + RAMP_SLACK + 6
    assert len(generic) <= RAMP_SLACK + 1, [p.card.name for p in generic]
    assert "Storm-Kiln Artist" not in {p.card.name for p in missy_b4.picks}

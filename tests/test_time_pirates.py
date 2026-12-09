"""Time Pirates: Malcolm, Keen-Eyed Navigator + Tana, the Bloodsower in cEDH (Lucas 9/12).

The hand list (reportes/time_pirates in the project) was built from Lucas' collection against the EDHTop16 lists of the
pair; Underdeck found the two main lines but:
- didn't run spare pieces of its own line (Maskwood Nexus, Arcane Adaptation make Reckless Fireweaver a Pirate, like
  Leyline of Transformation or Trickery Charm in the tournament lists);
- left out the key cards most lists play (Final Fortune, Simian Spirit Guide) for generic cards none of them play
  (Propaganda, Meekstone, Suspend);
- took Aggravated Assault + Cryptolith Rite as a third line: it needs five untapped creatures first, not a cEDH line;
- didn't say what in the collection covers the tournament pieces Lucas doesn't own.
Families, not cards: spares = the same line with one piece swapped; key/absent = the commander's own tournament lists
(only with many lists, and never against a card with synergy here); board-first lines go after any line that just works."""
from __future__ import annotations

import gzip
import json
from collections import Counter
from pathlib import Path

import pytest

from commander_builder import engine as eng
from commander_builder.collection import Collection
from commander_builder.engine import Engine, hard_prereqs

HERE = Path(__file__).parent
MALCOLM, TANA = "Malcolm, Keen-Eyed Navigator", "Tana, the Bloodsower"
TYPE_CHANGERS = {"Maskwood Nexus", "Arcane Adaptation", "Volatile Claws"}  # Lucas owns these three


def _tourney():
    d = json.loads((HERE / "real" / "edhtop16_malcolm_tana.json").read_text())
    conf = min(1.0, 0.4 + d["events"] / 40)
    return {n: round(r * conf, 3) for n, r in d["cards"].items() if r >= 0.15}, d["cards"]


@pytest.fixture(scope="module")
def build(db, combos_loaded):
    col = Collection(db)
    with gzip.open(HERE / "real" / "coleccion.txt.gz", "rt") as f:
        col.add(Counter({n: 1 for n in f.read().split("\n") if n}))
    mp = pytest.MonkeyPatch()
    mp.setattr(eng, "tourney_weights", lambda cmds, log=None: _tourney())
    try:
        yield Engine(db, col, log=lambda m: None).build(MALCOLM, 5, partner=TANA, with_upgrades=False)
    finally:
        mp.undo()


def names(res):
    return {p.card.name for p in res.picks}


def test_main_line(build):
    assert any(set(c.cards) == {MALCOLM, "Glint-Horn Buccaneer"} for c in build.combos)


def test_spare_pieces_of_the_fireweaver_line(build):
    assert "Reckless Fireweaver" in names(build)
    assert len(TYPE_CHANGERS & names(build)) >= 2, TYPE_CHANGERS & names(build)
    assert build.spares and all(n in names(build) or n in (MALCOLM, TANA) for d in build.spares for n in d.cards)


def test_key_tournament_cards(build):
    for n in ("Final Fortune", "Simian Spirit Guide"):
        assert n in names(build), n


def test_no_generic_filler_or_board_lines(build):
    bad = {"Propaganda", "Meekstone", "Aggravated Assault", "Cryptolith Rite"} & names(build)
    assert not bad, bad
    for c in build.combos[1:]:
        assert hard_prereqs(c) == 0 or MALCOLM in c.cards or TANA in c.cards, c.cards


def test_stand_ins_for_what_you_dont_own(build, db):
    si = {d["missing"].name: d for d in build.stand_ins}
    assert si, "no stand-ins"
    for d in build.stand_ins:
        assert d["missing"].name not in names(build)
        assert d["stand_in"] is None or d["stand_in"].name in build.scored  # always a card of the collection
    # Leyline of Transformation and Trickery Charm make Fireweaver a Pirate: covered by the cards that do that
    for n in ("Leyline of Transformation", "Trickery Charm"):
        assert n in si and si[n]["stand_in"] is not None and si[n]["stand_in"].name in TYPE_CHANGERS, (n, si.get(n))
    # a free counterspell is covered by a counterspell, not by a creature or a sorcery
    fg = si.get("Fierce Guardianship")
    assert fg and fg["stand_in"] is not None and "Instant" in fg["stand_in"].type_line


def test_tourney_absent_never_hits_synergy(db, engine):
    """A card no list plays loses a point only if it does nothing for the commander here."""
    from commander_builder.roles import commander_profile
    w, r = _tourney()
    p = commander_profile(db.get(MALCOLM), db.get(TANA))
    p.update(identity=frozenset("URG"), cmd_creature=True, tourney=w, tourney_rates=r)
    engine.bracket = 5
    prop = engine.score(db.get("Propaganda"), dict(p))
    assert "tourney_absent" in prop.reasons
    crew = engine.score(db.get("Lightning-Rig Crew"), dict(p))  # a Pirate that pings: no list needs to play it
    assert crew.synergy >= 1.0 and "tourney_absent" not in crew.reasons

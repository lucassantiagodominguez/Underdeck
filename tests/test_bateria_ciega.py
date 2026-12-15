"""Blind battery (Lucas 15/12/2026: "que para un mazo nuevo me sugiera lo que corresponde, no cosas genéricas").

62 commanders the rules were never tuned on (tests/blind/commanders.json), built in Bracket 4 with Lucas' collection
and measured against a frozen copy of their EDHREC pages (see tests/blind/bench.py). Two sets:
- "ajuste": the ones we look at while fixing things;
- "control": picked at random and not looked at one by one. A change is good only if it also holds here: that's what
  tells a general rule from a fix for one deck.
Thresholds: measured when the test was written, with a small margin. Re-measure with tools/bateria_ciega.py."""
from __future__ import annotations

import gzip
from collections import Counter
from pathlib import Path

import pytest

from blind import bench

REAL = Path(__file__).parent / "real"
# (clave >=, oscuras <=, fuera de la página <=, curva media <=)
# measured 15/12 (2nd round: curve/stax/haymaker pushes need data backing): ajuste 0.873/17/0.249/2.55,
# control 0.838/12/0.248/2.57 (before the battery: 0.795/95/0.36 and 0.736/103/0.36)
DATOS = {"ajuste": (0.85, 23, 0.27, 2.7), "control": (0.815, 18, 0.27, 2.7)}
# rules alone (offline): measured ajuste 0.473/98, control 0.415/105. A floor, so the rules don't get worse
REGLAS = {"ajuste": (0.45, 110), "control": (0.39, 115)}


@pytest.fixture(scope="module")
def blind(db, combos_loaded):
    from commander_builder import engine as eng
    from commander_builder.collection import Collection
    col = Collection(db)
    with gzip.open(REAL / "coleccion.txt.gz", "rt") as f:
        col.add(Counter({n.strip(): 1 for n in f if n.strip() and db.get(n.strip())}))
    owned = {c.name for c in col.cards() if c}
    snap = bench.load_snapshot()
    sets = bench.load_set()
    out = {}
    saved = eng.edhrec_weights, eng.edhrec_tags
    try:
        for mode in ("datos", "reglas"):
            if mode == "datos":
                eng.edhrec_weights, eng.edhrec_tags = bench.snapshot_weights(snap), bench.snapshot_tags(snap)
            else:
                eng.edhrec_weights, eng.edhrec_tags = (lambda *a, **k: ({}, {})), (lambda *a, **k: {})
            e = eng.Engine(db, col, log=lambda m: None)
            for s, names in sets.items():
                out[(mode, s)] = bench.summary({n: bench.measure(e, db, owned, snap, n) for n in names})
    finally:
        eng.edhrec_weights, eng.edhrec_tags = saved
    return out


@pytest.mark.parametrize("which", ["ajuste", "control"])
def test_blind_with_data(blind, which):
    r = blind[("datos", which)]
    print("DATOS", which, r)
    clave, oscuras, fuera, cmc = DATOS[which]
    assert r["clave"] >= clave, r
    assert r["oscuras"] <= oscuras, r
    assert r["fuera"] <= fuera, r
    assert r["cmc"] <= cmc, r  # letting the commander's key cards in mustn't make the curve heavier
    assert not r["combos_sin_ofrecer"], r  # a winning line of the commander you own complete is always offered
    assert len(r["combo_ajeno"]) <= 2, r   # ... and it's usually the line the deck is built on


@pytest.mark.parametrize("which", ["ajuste", "control"])
def test_blind_rules_only(blind, which):
    r = blind[("reglas", which)]
    print("REGLAS", which, r)
    clave, oscuras = REGLAS[which]
    assert r["clave"] >= clave, r
    assert r["oscuras"] <= oscuras, r


def test_accented_commander_finds_its_page():
    from commander_builder.edhrec_meta import slug
    assert slug(["Éowyn, Shieldmaiden"]) == "eowyn-shieldmaiden"


def test_edhrec_tags_set_the_plan_and_drop_false_typal():
    from commander_builder.engine import apply_edhrec_tags
    prof = {"themes": {}, "typal": {"Human", "Wizard"}, "typal_weight": {"Human": 2.0, "Wizard": 2.0}}
    # Volo: cares about creature types it does NOT share; its players build clones and tokens, not Humans
    out, _ = apply_edhrec_tags(prof, {"clones": 0.2, "tokens": 0.17, "zoo": 0.08, "combo": 0.06, "ramp": 0.05})
    assert not out["typal"] and "tokens" in out["themes"]
    # Urtet: Myr typal and artifacts come from what its players build
    out, _ = apply_edhrec_tags({"themes": {}, "typal": set(), "typal_weight": {}},
                               {"artifacts": 0.25, "plus-1-plus-1-counters": 0.15, "tokens": 0.12, "myr": 0.12, "combo": 0.1})
    assert "Myr" in out["typal"] and "artifacts" in out["themes"]


def test_commander_line_before_generic_line(db, combos_loaded):
    from commander_builder.combos import Combo
    from commander_builder.engine import combo_order
    own = Combo("1", ("Kenrith, the Returned King", "Viscera Seer", "Great Whale"), ("Win the game",), 7, "", "")
    generic = Combo("2", ("Demonic Consultation", "Thassa's Oracle"), ("Win the game",), 3, "", "")
    cmd = {"Kenrith, the Returned King"}
    assert combo_order(own, cmd, 9.06) < combo_order(generic, cmd, 10.38)  # values measured in the Kenrith build

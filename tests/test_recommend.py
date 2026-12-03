"""Commander ranking (Lucas: "la sección de recomendar comandantes me parece que no funciona").

On the web it looked frozen: ~80 s with no feedback. It must report progress and stay fast."""
import time
from collections import Counter

from commander_builder.collection import Collection
from commander_builder.engine import Engine
from commander_builder.recommend import recommend


def test_ranking_reports_progress_and_is_fast(db, combos_loaded):
    col = Collection(db)
    cards = [c for c in db.cards if c.legal][:3000]
    cmds = [c for c in db.cards if c.legal and c.can_be_commander()][:60]
    col.add(Counter({c.name: 1 for c in cards + cmds}))
    msgs = []
    t = time.time()
    r = recommend(Engine(db, col, log=lambda m: None), 3, log=msgs.append, combos_for=2)
    took = time.time() - t
    assert r["proven"] or r["underdogs"]
    assert any(m.startswith("Evaluando comandantes") for m in msgs)
    assert took < 60, took


def test_cached_card_checks_match(db):
    from commander_builder.bracket import is_mld as raw_mld
    from commander_builder.roles import is_haymaker, is_mld
    for n in ("Armageddon", "Ravages of War", "Sol Ring", "Craterhoof Behemoth"):
        c = db.get(n)
        assert is_mld(c) == (not c.is_land and raw_mld(c)) == is_mld(c)
    assert is_haymaker(db.get("Craterhoof Behemoth")) and not is_haymaker(db.get("Sol Ring"))

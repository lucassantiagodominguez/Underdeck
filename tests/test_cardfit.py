"""«¿Dónde va esta carta?» (Lucas, 4/12/2026): recommend a card only where it really improves a deck."""
from __future__ import annotations

from collections import Counter

from commander_builder.cardfit import card_fit


def deck_of(res, swap=None):
    cards = Counter({p.card.name: 1 for p in res.picks if not p.card.is_land})
    cards.update(Counter({p.card.name: p.count if hasattr(p, "count") else 1 for p in res.picks if p.card.is_land}))
    for c in res.commanders:
        cards[c.name] = 1
    for a, b in (swap or {}).items():
        cards.pop(a, None)
        cards[b] = 1
    return {"name": res.commanders[0].name, "cards": cards, "commanders": [c.name for c in res.commanders], "bracket": 4}


def test_a_staple_goes_where_filler_sits(engine, builds):
    winota = builds("Winota, Joiner of Forces", 4)
    assert "Sol Ring" in {p.card.name for p in winota.picks}
    deck = deck_of(winota, {"Sol Ring": "Guardian Idol"})  # same job, much worse (no plan: Manakin would trigger Winota)
    selvala = deck_of(builds("Selvala, Heart of the Wilds", 4))
    r = card_fit(engine, "Sol Ring", [deck, selvala])
    by = {x["deck"]: x for x in r["rows"]}
    assert r["worth"] and by[deck["name"]]["status"] == "entra" and by[deck["name"]]["out"] == "Guardian Idol"
    assert by[selvala["name"]]["status"] == "ya"
    tithe = card_fit(engine, "Smothering Tithe", [selvala])
    assert tithe["rows"][0]["status"] == "colores" and not tithe["worth"]


def test_a_card_that_beats_nothing_is_not_recommended(engine, builds):
    r = card_fit(engine, "Elite Vanguard", [deck_of(builds("Winota, Joiner of Forces", 4))])  # a vanilla Human 2/1
    assert not r["worth"] and r["rows"][0]["status"] in ("encaja", "no")


def test_opponent_fueled_engines_are_strong(db, engine, builds):
    # Lucas: "Queen of Dale es una de las nuevas staples en cEDH" — like Esper Sentinel or Rhystic Study, it cashes in on
    # three opponents' spells, even through a keyword action ("you recruit — draw a card…")
    from commander_builder.roles import cedh_power, tag_card
    from commander_builder.cardfit import quality
    queen = tag_card(db.get("The Queen of Dale"))
    assert "draw" in queen.tags["roles"]
    assert quality(engine, queen)["label"] == "muy buena"
    assert cedh_power(queen) > cedh_power(db.get("Dark Confidant")) - 1
    winota = builds("Winota, Joiner of Forces", 4)
    names = {p.card.name for p in winota.picks}
    out = "The Queen of Dale" if "The Queen of Dale" in names else \
        min((p for p in winota.picks if "draw" in p.card.tags["roles"]), key=lambda p: p.score).card.name
    deck = deck_of(winota, {out: "Tormenting Voice"})
    assert card_fit(engine, "The Queen of Dale", [deck])["worth"]


def test_banned_and_already_there(engine, builds):
    assert not card_fit(engine, "Dockside Extortionist", [deck_of(builds("Winota, Joiner of Forces", 4))])["worth"]
    winota = builds("Winota, Joiner of Forces", 4)
    some = next(p.card.name for p in winota.picks if not p.card.is_land)
    assert card_fit(engine, some, [deck_of(winota)])["rows"][0]["status"] == "ya"


def test_reminder_text_explains_new_keyword_actions(db):
    from commander_builder.roles import tag_card
    queen = tag_card(db.get("The Queen of Dale")).tags["themes"]  # "you recruit. (… create a 1/1 Human Soldier token)"
    assert "tokens" in queen and "discard" in queen
    flier = tag_card(db.get("Serra Angel")).tags  # static keywords' reminder text still ignored
    assert not flier["roles"] - {"land"}

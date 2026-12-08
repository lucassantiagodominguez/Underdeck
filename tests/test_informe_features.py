"""Features from the comparison with other deck builders (Lucas 7/12/2026: "me gustaría arreglar todo eso"):
pinned / excluded cards, colour sources, the goldfish, why a bracket, cards already in your other decks."""
from __future__ import annotations

from collections import Counter

from commander_builder import bracket as br
from commander_builder import goldfish
from commander_builder import manabase as mb


# ---- colour sources --------------------------------------------------------------------------------------------
def test_sources_count_lands_basics_and_half_for_rocks(db):
    cards = [db.get("Badlands"), db.get("Blood Crypt"), db.get("Talisman of Indulgence"), db.get("Command Tower")]
    src = mb.color_sources(cards, Counter({"Swamp": 10, "Mountain": 5}), frozenset("BR"))
    assert src["B"] == 10 + 3 + 0.5 and src["R"] == 5 + 3 + 0.5


def test_a_double_pip_two_drop_wants_more_sources(db):
    needs = mb.color_needs([db.get("Hymn to Tourach"), db.get("Phyrexian Arena"), db.get("Lightning Bolt")],
                           [db.get("Judith, the Scourge Diva")], frozenset("BR"))
    assert needs["B"]["need"] >= 19 and needs["R"]["need"] >= 14


def test_basics_move_to_the_short_colour(db):
    spells = [db.get(n) for n in ("Hymn to Tourach", "Liliana of the Veil", "Phyrexian Arena", "Lightning Bolt")]
    basics = Counter({"Swamp": 6, "Mountain": 34})
    before = {r["color"]: r for r in mb.check(spells, [db.get("Judith, the Scourge Diva")], basics, frozenset("BR"))}
    assert before["B"]["short"]
    moved = mb.rebalance_basics(spells, [db.get("Judith, the Scourge Diva")], basics, frozenset("BR"))
    after = {r["color"]: r for r in mb.check(spells, [db.get("Judith, the Scourge Diva")], basics, frozenset("BR"))}
    assert moved and basics["Swamp"] > 6 and not after["B"]["short"] and not after["R"]["short"]
    assert sum(basics.values()) == 40


def test_mono_colour_has_nothing_to_balance(db):
    assert mb.check([db.get("Llanowar Elves")], [db.get("Selvala, Heart of the Wilds")], Counter({"Forest": 30}), frozenset("G")) == []


# ---- goldfish ----------------------------------------------------------------------------------------------------
def test_goldfish_is_stable_and_sane(db):
    cards = [db.get("Swamp")] * 18 + [db.get("Mountain")] * 18 + [db.get("Arcane Signet")] + [db.get("Lightning Bolt")] * 62
    cmd = [db.get("Judith, the Scourge Diva")]
    a = goldfish.simulate(cards, cmd, games=400)
    assert a == goldfish.simulate(cards, cmd, games=400)  # fixed seed: the same numbers every time
    assert a["land_drops"][0] >= 95 and a["land_drops"][2] >= 70
    assert a["commander"]["median_turn"] in (3, 4)
    assert all(0 <= v <= 100 for v in (a["mulligan"], a["screw"], a["flood"], a["mana4_t3"]))
    assert goldfish.summary(a)


def test_goldfish_needs_the_colours(db):
    # Judith's {1}{B}{R} never comes down with only Swamps
    cards = [db.get("Swamp")] * 37 + [db.get("Lightning Bolt")] * 62
    a = goldfish.simulate(cards, [db.get("Judith, the Scourge Diva")], games=200)
    assert a["commander"]["by_turn"][8] == 0


# ---- why a bracket -----------------------------------------------------------------------------------------------
def test_bracket_reasons_name_the_cards(db):
    cards = [db.get(n) for n in ("Rhystic Study", "Cyclonic Rift", "Smothering Tithe", "Demonic Tutor", "Armageddon",
                                 "Time Warp", "Temporal Manipulation")]
    lines = " ".join(br.estimate_reasons(cards, []))
    assert "4 Game Changers" in lines and "Demonic Tutor" in lines
    assert "Armageddon" in lines and "Turnos extra (más de 1" in lines and "cEDH" in lines


# ---- pinned and excluded cards -------------------------------------------------------------------------------------
def test_pinned_and_excluded_cards(engine, combos_loaded):
    r = engine.build("Judith, the Scourge Diva", 4, with_upgrades=False,
                     must=["Rakdos Charm", "Badlands", "Ancestral Recall"], never=["Sol Ring", "Bolas's Citadel"])
    names = {p.card.name: p.forced_by for p in r.picks}
    assert names.get("Rakdos Charm") == "fijada" and names.get("Badlands") == "fijada"
    assert "Sol Ring" not in names and "Bolas's Citadel" not in names
    assert "Ancestral Recall" not in names and any("Ancestral Recall" in n for n in r.notes)  # banned: said, not added
    assert r.size == 100 and len(names) == len(set(names))


# ---- cards already in your other decks ------------------------------------------------------------------------------
def test_free_only_skips_copies_your_other_decks_use(db, combos_loaded, monkeypatch, tmp_path):
    import time

    from commander_builder import api
    from commander_builder.collection import Collection
    monkeypatch.setattr(api, "SETTINGS", tmp_path / "settings.json")
    st = api.AppState()
    st.db = db
    st.col = Collection(db)
    st.col.add(Counter({c.name: 1 for c in db.cards if c.legal}))
    folder = "https://archidekt.com/folders/1"
    st.extra = {"archidekt_folder": folder}
    st._decks_cache = {folder: (time.time(), [
        {"name": "Mazo de Thrasios", "cards": Counter({"Sol Ring": 1, "Rakdos Charm": 1}), "commanders": ["Thrasios, Triton Hero"]},
        {"name": "Mazo de Judith", "cards": Counter({"Terminate": 1}), "commanders": ["Judith, the Scourge Diva"]}])}
    used, where = st.deck_usage(lambda m: None, {"Judith, the Scourge Diva"})
    assert used["Sol Ring"] == 1 and where["Rakdos Charm"] == ["Mazo de Thrasios"]
    assert "Terminate" not in used  # the deck you're rebuilding doesn't count


# ---- your own cuts on the full list (Lucas 8/12: "mostrar toda la lista y ofrecerme sacar, dejar o reemplazar") ----
MISSY_TEST = "1 Missy\n1 Arcane Signet\n1 Snuff Out\n1 Viscera Seer\n1 Toxic Deluge\n1 Sol Ring\n30 Swamp\n20 Island\n20 Mountain"


def test_replacements_do_the_same_job_first(engine):
    from commander_builder.collection import parse_deck
    from commander_builder.engine import hits_creatures, pick_roles
    deck, _ = parse_deck(MISSY_TEST)
    r = engine.replacements(deck, "Arcane Signet", "Missy", 4)
    assert r["same_job"] and all("ramp" in pick_roles(q) for q, _, _ in r["options"][:3])
    r = engine.replacements(deck, "Snuff Out", "Missy", 4)
    assert all(hits_creatures(q.card) for q, _, same in r["options"] if same)  # no Counterspell for a Snuff Out
    names = [q.card.name for q, _, _ in r["options"]]
    assert "Sol Ring" not in names and "Toxic Deluge" not in names  # already in the deck
    r2 = engine.replacements(deck, "Snuff Out", "Missy", 4, exclude=names[:1])
    assert names[0] not in [q.card.name for q, _, _ in r2["options"]]  # already chosen for another cut


def test_replacements_refuse_a_card_not_in_the_deck(engine):
    import pytest
    from commander_builder.collection import parse_deck
    deck, _ = parse_deck(MISSY_TEST)
    with pytest.raises(ValueError):
        engine.replacements(deck, "Swords to Plowshares", "Missy", 4)

"""Reference lists for Bracket 3 and cEDH (Lucas 8/12: "medir B3 y cEDH como hicimos con B4").

Built by hand from Lucas' own collection (tests/real/coleccion.txt.gz), so the app builds with that same collection:
- B3 (tests/decks/b3): Krenko goblins, Teysa Karlov aristocrats, Tatyova landfall, Sai artifacts, Syr Konrad drain.
  Underdogs welcome, no early 2-card infinites, at most 3 Game Changers.
- cEDH (tests/decks/b5): Kess, Tivit, Godo, K'rrik, plus Lucas' own Thrasios/Tymna list (tests/real).
- Lucas' own Casual decks (tests/real, folder "Casual") as a second B3 yardstick: his taste, not mine.
Same measure as test_referencias (B4): overlap of non-land cards, and junk = cards the hand list doesn't play that almost
nobody plays either (EDHREC rank over 8000) and that don't come from a combo line. Thresholds = measured - 3 / + 2.
Before these rules: B3 99 overlap / 57 junk, cEDH 138 / 54, Lucas' Casual 46 / 70."""
from __future__ import annotations

import gzip
from collections import Counter
from pathlib import Path

import pytest

from commander_builder.collection import Collection, parse_deck

HERE = Path(__file__).parent
JUNK_RANK = 8000
B3 = {"krenko": "Krenko, Mob Boss", "teysa": "Teysa Karlov", "tatyova": "Tatyova, Benthic Druid",
      "sai": "Sai, Master Thopterist", "konrad": "Syr Konrad, the Grim"}
B5 = {"kess": ("Kess, Dissident Mage", None), "tivit": ("Tivit, Seller of Secrets", None),
      "godo": ("Godo, Bandit Warlord", None), "krrik": ("K'rrik, Son of Yawgmoth", None),
      "thrasios": ("Thrasios, Triton Hero", "Tymna the Weaver")}
REAL_B3 = {"admiral_brass": "Admiral Brass, Unsinkable", "missy": "Missy", "arabella": "Arabella, Abandoned Doll",
           "xavier_sal": "Xavier Sal, Infested Captain"}
# measured 8/12/2026 (overlap, junk)
MEASURED = {
    "b3": {"krenko": (34, 3), "teysa": (25, 3), "tatyova": (32, 1), "sai": (24, 3), "konrad": (16, 7)},
    "b5": {"kess": (35, 1), "tivit": (34, 1), "godo": (32, 11), "krrik": (34, 2), "thrasios": (30, 2)},
    "real": {"admiral_brass": (19, 11), "missy": (15, 4), "arabella": (8, 6), "xavier_sal": (9, 5)},
}
TOTALS = {"b3": (126, 22), "b5": (160, 23), "real": (46, 31)}  # measured 131/17, 165/18, 51/26


def _path(group, key):
    if group == "real" or key == "thrasios":
        return HERE / "real" / f"{key}.txt"
    return HERE / "decks" / group / f"{key}.txt"


@pytest.fixture(scope="module")
def lucas_engine(db, combos_loaded):
    from commander_builder.engine import Engine
    col = Collection(db)
    with gzip.open(HERE / "real" / "coleccion.txt.gz", "rt") as f:
        col.add(Counter({n: 1 for n in f.read().split("\n") if n}))
    return Engine(db, col, log=lambda m: None)


@pytest.fixture(scope="module")
def ref_builds(lucas_engine):
    out = {}
    for key, cmd in B3.items():
        out["b3", key] = lucas_engine.build(cmd, 3, with_upgrades=False)
    for key, (cmd, partner) in B5.items():
        out["b5", key] = lucas_engine.build(cmd, 5, partner=partner, with_upgrades=False)
    for key, cmd in REAL_B3.items():
        out["real", key] = lucas_engine.build(cmd, 3, with_upgrades=False)
    return out


@pytest.fixture(scope="module")
def ref_measured(db, ref_builds):
    out = {}
    for (group, key), r in ref_builds.items():
        hand, _ = parse_deck(_path(group, key).read_text())
        cmds = {c.name for c in r.commanders}
        hand = {db.get(n).name for n in hand if db.get(n) and not db.get(n).is_land} - cmds
        app = {p.card.name: p for p in r.picks if not p.card.is_land}
        junk = [n for n, p in app.items() if n not in hand and p.forced_by != "combo"
                and (db.get(n).edhrec_rank or 10**6) > JUNK_RANK]
        out[group, key] = (len(hand & set(app)), junk)
    return out


@pytest.mark.parametrize("group,key", [(g, k) for g, d in MEASURED.items() for k in d])
def test_reference_overlap_and_junk_b3_b5(ref_measured, group, key):
    overlap, junk = ref_measured[group, key]
    want, junk_max = MEASURED[group][key]
    assert overlap >= want - 3, (group, key, overlap)
    assert len(junk) <= junk_max + 2, (group, key, junk)


def test_reference_totals_b3_b5(ref_measured):
    print("REF B3/B5", {f"{g}/{k}": (o, len(j)) for (g, k), (o, j) in ref_measured.items()})
    for group, (min_overlap, max_junk) in TOTALS.items():
        rows = [v for (g, _), v in ref_measured.items() if g == group]
        assert sum(o for o, _ in rows) >= min_overlap, group
        assert sum(len(j) for _, j in rows) <= max_junk, group


def test_b3_builds_respect_the_bracket(ref_builds):
    from commander_builder import bracket as br
    for (group, key), r in ref_builds.items():
        if group != "b5":
            assert not r.violations, (key, r.violations)
            assert all(br.combo_allowed(c, 3) for c in r.combos), key


def test_cedh_lines_are_different_lines(ref_builds):
    # Consultation + Oracle, Consultation + Laboratory Maniac and Consultation + Jace are ONE line with three finishers
    for (group, key), r in ref_builds.items():
        if group != "b5":
            continue
        cmds = {c.name for c in r.commanders}
        seen = set()
        for c in r.combos:
            pieces = set(c.cards) - cmds
            assert not pieces & seen, (key, [x.cards for x in r.combos])
            seen |= pieces


# ---- the general rules behind the numbers -------------------------------------------------------------------------

@pytest.mark.parametrize("name,fast", [("Sol Ring", True), ("Lotus Petal", True), ("Dark Ritual", True), ("Culling the Weak", True),
                                       ("Simian Spirit Guide", True), ("Elvish Mystic", True), ("Utopia Sprawl", True),
                                       ("Talisman of Dominance", True), ("Wayfarer's Bauble", False), ("Goldhound", False),
                                       ("Strike It Rich", False), ("Prying Blade", False), ("High Tide", False)])
def test_cedh_fast_mana_is_mana_now(db, name, fast):
    from commander_builder.roles import net_fast_mana, tag_card
    assert net_fast_mana(tag_card(db.get(name))) == fast


@pytest.mark.parametrize("name,narrow", [("Shock", True), ("Disfigure", True), ("Fungal Infection", True), ("Ghastly Demise", True),
                                         ("Lightning Bolt", False), ("Swords to Plowshares", False), ("Abrade", False),
                                         ("Snuff Out", False), ("Fatal Push", False)])
def test_cedh_small_creature_removal(db, name, narrow):
    from commander_builder.roles import narrow_cheap_removal, tag_card
    assert narrow_cheap_removal(tag_card(db.get(name))) == narrow


def test_cedh_ramp_ranking(db):
    from commander_builder.roles import cedh_power
    assert cedh_power(db.get("Talisman of Dominance")) > cedh_power(db.get("Wayfarer's Bauble"))
    assert cedh_power(db.get("Talisman of Dominance")) > cedh_power(db.get("Goldhound"))
    assert cedh_power(db.get("Lightning Bolt")) > cedh_power(db.get("Shock"))
    assert cedh_power(db.get("Spellbook")) < cedh_power(db.get("Mind Stone"))  # cheap and does nothing


def test_death_trigger_doubler_is_aristocrats(db):
    from commander_builder.roles import commander_profile, synergy
    prof = commander_profile(db.get("Teysa Karlov"))
    assert prof["themes"]["aristocrats"]["payoff"]
    assert "aristocrats" in synergy(db.get("Viscera Seer"), prof)[1]


def test_artifact_cast_trigger_ignores_treasure_makers(db):
    from commander_builder.roles import commander_profile, synergy
    prof = commander_profile(db.get("Sai, Master Thopterist"))
    assert prof["themes"]["artifacts"].get("cast_only")
    assert "artifacts" in synergy(db.get("Ornithopter"), prof)[1]
    assert "artifacts" not in synergy(db.get("Burdened Aerialist"), prof)[1]
    # Treasure makers that read as three themes pay once (the artifacts family)
    assert synergy(db.get("Nuka-Cola Vending Machine"), prof)[0] < 4.5  # was 5.3: tokens + artifacts + artifact_tokens summed


def test_token_maker_commander_wants_free_outlets(db):
    from commander_builder.roles import commander_profile, synergy
    prof = commander_profile(db.get("Krenko, Mob Boss"))
    assert prof["fodder"]
    assert "free_outlet" in synergy(db.get("Goblin Bombardment"), prof)[1]


def test_b3_obscure_typal_bodies_count_less(db):
    # Goblin Digging Team, Goblin Elite Infantry: Goblins, and nothing else. In B3 the plan's own pieces are scaled by
    # quality too (no lift for staples: B3 still prefers underdogs that DO something here)
    from commander_builder.engine import Engine
    from commander_builder.roles import commander_profile
    eng = Engine(db, None, log=lambda m: None)
    eng.bracket = 3
    prof = commander_profile(db.get("Krenko, Mob Boss"))
    prof["identity"] = frozenset("R")
    prof["cmd_creature"] = True
    junk = eng.score(db.get("Goblin Digging Team"), prof).score
    assert junk < eng.score(db.get("Lightning Greaves"), prof).score
    assert junk < eng.score(db.get("Goblin Bombardment"), prof).score

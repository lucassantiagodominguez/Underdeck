"""Reference lists (Lucas, 6/12: "quiero que la app me genere listas como la tuya"): 13 decks built by hand in Bracket 4
(tests/decks/*.txt). The app builds the same commanders and this measures, so it never goes back:
- how many of the hand-picked spells the app also picks (overlap), per deck and in total;
- how much junk it adds on top: spells the hand list doesn't play that are also almost unplayed in general (EDHREC rank
  over JUNK_RANK) and that don't come from a combo line.
The thresholds are the values measured when the test was written, minus a small margin."""
from __future__ import annotations

from pathlib import Path

import pytest

from commander_builder.collection import parse_deck

DECKS = Path(__file__).parent / "decks"
REF = {"rani": "The Rani", "yawg": "Yawgmoth, Thran Physician", "niv": "Niv-Mizzet, Parun", "reyav": "Reyav, Master Smith",
       "windgrace": "Lord Windgrace", "muldrotha": "Muldrotha, the Gravetide", "lathril": "Lathril, Blade of the Elves",
       "lavinia": "Lavinia, Azorius Renegade", "hamza": "Hamza, Guardian of Arashin", "jinnie": "Jinnie Fay, Jetmir's Second",
       "sharuum": "Sharuum the Hegemon", "zur": "Zur the Enchanter", "kynaios": "Kynaios and Tiro of Meletis",
       # blind test (Lucas 7/12): commanders and archetypes the rules were never tuned on
       "nekusar": "Nekusar, the Mindrazer", "chulane": "Chulane, Teller of Tales", "hapatra": "Hapatra, Vizier of Poisons",
       "selvala": "Selvala, Heart of the Wilds", "sisay": "Sisay, Weatherlight Captain", "purphoros": "Purphoros, God of the Forge"}
JUNK_RANK = 8000
# measured with a collection that owns every legal card (the CI fixture), Bracket 4. With every card available the app
# has far more choices than the hand lists had, so overlap is lower here than with Lucas' own collection (475/843).
MIN_OVERLAP = {"rani": 20, "yawg": 33, "niv": 31, "reyav": 19, "windgrace": 21, "muldrotha": 17, "lathril": 21, "lavinia": 18, "hamza": 14, "jinnie": 18, "sharuum": 22, "zur": 25, "kynaios": 25, "nekusar": 27, "chulane": 16, "hapatra": 16, "selvala": 11, "sisay": 19, "purphoros": 17}
MAX_JUNK = {"rani": 8, "yawg": 2, "niv": 2, "reyav": 3, "windgrace": 2, "muldrotha": 2, "lathril": 4, "lavinia": 5, "hamza": 4, "jinnie": 3, "sharuum": 2, "zur": 3, "kynaios": 2, "nekusar": 3, "chulane": 2, "hapatra": 6, "selvala": 4, "sisay": 2, "purphoros": 4}
MIN_TOTAL = 418  # measured 428 over the 19 decks
MAX_TOTAL_JUNK = 32  # measured 25


def compare(db, r, key):
    hand, _ = parse_deck((DECKS / f"{key}.txt").read_text())
    hand = {n for n in hand if db.get(n) and not db.get(n).is_land and n != REF[key]}
    app = {p.card.name: p for p in r.picks if not p.card.is_land}
    junk = [n for n, p in app.items() if n not in hand and p.forced_by != "combo"
            and (db.get(n).edhrec_rank or 10**6) > JUNK_RANK]
    return len(hand & set(app)), junk


@pytest.fixture(scope="module")
def measured_builds(builds):
    return {k: builds(cmd, 4) for k, cmd in REF.items()}


@pytest.fixture(scope="module")
def measured(db, measured_builds):
    return {k: compare(db, r, k) for k, r in measured_builds.items()}


@pytest.mark.parametrize("key", list(REF))
def test_reference_overlap_and_junk(measured, key):
    overlap, junk = measured[key]
    assert overlap >= MIN_OVERLAP.get(key, 0), (key, overlap)
    assert len(junk) <= MAX_JUNK.get(key, 99), (key, junk)


def test_reference_totals(measured):
    print("REF", {k: (o, len(j)) for k, (o, j) in measured.items()})
    assert sum(o for o, _ in measured.values()) >= MIN_TOTAL
    assert sum(len(j) for _, j in measured.values()) <= MAX_TOTAL_JUNK


def test_empty_library_win_is_not_a_haymaker(db):
    from commander_builder.roles import is_haymaker
    # Laboratory Maniac / Jace: combo pieces, they win only with what empties your library (they came in as filler)
    assert not is_haymaker(db.get("Laboratory Maniac"))
    assert not is_haymaker(db.get("Jace, Wielder of Mysteries"))


@pytest.mark.parametrize("name", ["Crucible of Worlds", "Splendid Reclamation", "Ramunap Excavator"])
def test_land_recursion_feeds_landfall(db, name):
    from commander_builder.roles import tag_card
    assert tag_card(db.get(name)).tags["themes"].get("landfall", {}).get("enabler")


def test_b4_theme_does_not_crowd_out_staples(measured_builds):
    # Reyav built 59 equipment/auras of 67 spells and left out Boots and Talismans (Lucas 6/12): past THEME_CAP cards
    # of one theme, more of it counts less; obscure theme cards don't beat staples on synergy alone
    from commander_builder.engine import plan_of
    for key in ("reyav", "rani"):
        r = measured_builds[key]
        spells = [p for p in r.picks if not p.card.is_land]
        main = max(("voltron", "goad"), key=lambda t: sum(t in p.reasons for p in spells))
        assert sum(main in p.reasons for p in spells) <= 40, key  # measured Reyav 33, The Rani 18 (were 59 and 31)


def test_minus_counters_theme(db):
    from commander_builder.roles import commander_profile, synergy
    prof = commander_profile(db.get("Hapatra, Vizier of Poisons"))
    assert prof["themes"]["minus_counters"]["payoff"]
    for n in ("Nest of Scarabs", "Contagion Clasp", "Ichor Rats"):
        assert "minus_counters" in synergy(db.get(n), prof)[1], n


def test_creature_entering_payoff_ignores_treasures(db):
    from commander_builder.roles import commander_profile, synergy
    prof = commander_profile(db.get("Purphoros, God of the Forge"))
    assert "tokens" not in synergy(db.get("Strike It Rich"), prof)[1]
    assert "tokens" in synergy(db.get("Hordeling Outburst"), prof)[1]
    jinnie = commander_profile(db.get("Jinnie Fay, Jetmir's Second"))
    assert not jinnie["themes"]["tokens"].get("creature_only")  # she replaces ANY token


def test_cheap_cast_trigger_creatures_count_more(db):
    from commander_builder.roles import commander_profile, synergy
    prof = commander_profile(db.get("Chulane, Teller of Tales"))
    cheap = synergy(db.get("Arbor Elf"), prof)[0]
    four = synergy(db.get("Thragtusk"), prof)[0] if db.get("Thragtusk") else 0
    assert cheap > 0 and cheap >= four


def test_craterhoof_in_a_wide_deck(measured_builds):
    # the 8+ mana rule kept Craterhoof out of Chulane (blind test): a game-ending text in a creature deck stays
    names = {p.card.name for p in measured_builds["chulane"].picks} | {p.card.name for p in measured_builds["hapatra"].picks}
    assert "Craterhoof Behemoth" in names


def test_win_conditions_come_from_the_plan(db, measured_builds):
    """Lucas 7/12: "todos los mazos tienen prácticamente las mismas win condition, casi todos tienen Thassa's Oracle".
    In B4 a combo piece has to do something when drawn alone (a job, or a part in the commander's plan), so the same
    Oracle + Consultation package doesn't land in every blue deck."""
    from commander_builder.engine import STANDALONE_JOBS
    oracle = 0
    for key, r in measured_builds.items():
        names = {p.card.name for p in r.picks}
        oracle += "Thassa's Oracle" in names
        cmd = {c.name for c in r.commanders}
        by = {p.card.name: p for p in r.picks}
        for c in r.combos:
            if cmd & set(c.cards):
                continue  # a line on the commander is the plan
            for n in c.cards:
                p = by.get(n)
                assert p is None or p.synergy >= 1.0 or set(p.reasons) & STANDALONE_JOBS, (key, n, p.reasons)
    assert oracle <= 3, oracle


def test_simic_counters_deck_wins_with_its_own_plan(builds):
    # Lucas's example: a +1/+1 counters / big creatures deck was offered Hermit Druid + Thassa's Oracle
    r = builds("Ezuri, Claw of Progress", 4)
    names = {p.card.name for p in r.picks}
    assert not {"Hermit Druid", "Thassa's Oracle"} <= names
    assert not any("Thassa's Oracle" in c.cards for c in r.combos), [c.cards for c in r.combos]

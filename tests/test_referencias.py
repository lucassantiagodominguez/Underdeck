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
       "sharuum": "Sharuum the Hegemon", "zur": "Zur the Enchanter", "kynaios": "Kynaios and Tiro of Meletis"}
JUNK_RANK = 8000
# measured with a collection that owns every legal card (the CI fixture), Bracket 4. With every card available the app
# has far more choices than the hand lists had, so overlap is lower here than with Lucas' own collection (475/843).
MIN_OVERLAP = {"rani": 20, "yawg": 29, "niv": 29, "reyav": 19, "windgrace": 21, "muldrotha": 19, "lathril": 20, "lavinia": 18, "hamza": 13, "jinnie": 19, "sharuum": 23, "zur": 25, "kynaios": 24}
MAX_JUNK = {"rani": 9, "yawg": 2, "niv": 2, "reyav": 3, "windgrace": 2, "muldrotha": 2, "lathril": 4, "lavinia": 7, "hamza": 4, "jinnie": 3, "sharuum": 2, "zur": 3, "kynaios": 2}
MIN_TOTAL = 298  # measured 306 (229 before the B4 quality/theme rules)
MAX_TOTAL_JUNK = 26  # measured 19 (115 before)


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

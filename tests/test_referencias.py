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
# has far more choices than the hand lists had, so overlap is lower here than with Lucas' own collection (461/843).
MIN_OVERLAP = {"rani": 16, "yawg": 22, "niv": 20, "reyav": 7, "windgrace": 17, "muldrotha": 9, "lathril": 12, "lavinia": 14, "hamza": 6, "jinnie": 9, "sharuum": 18, "zur": 23, "kynaios": 17}
MAX_JUNK = {"rani": 14, "yawg": 9, "niv": 9, "reyav": 21, "windgrace": 5, "muldrotha": 14, "lathril": 15, "lavinia": 14, "hamza": 9, "jinnie": 14, "sharuum": 9, "zur": 3, "kynaios": 5}
MIN_TOTAL = 220  # measured 229
MAX_TOTAL_JUNK = 125  # measured 115


def compare(db, r, key):
    hand, _ = parse_deck((DECKS / f"{key}.txt").read_text())
    hand = {n for n in hand if db.get(n) and not db.get(n).is_land and n != REF[key]}
    app = {p.card.name: p for p in r.picks if not p.card.is_land}
    junk = [n for n, p in app.items() if n not in hand and p.forced_by != "combo"
            and (db.get(n).edhrec_rank or 10**6) > JUNK_RANK]
    return len(hand & set(app)), junk


@pytest.fixture(scope="module")
def measured(db, builds):
    return {k: compare(db, builds(cmd, 4), k) for k, cmd in REF.items()}


@pytest.mark.parametrize("key", list(REF))
def test_reference_overlap_and_junk(measured, key):
    overlap, junk = measured[key]
    assert overlap >= MIN_OVERLAP.get(key, 0), (key, overlap)
    assert len(junk) <= MAX_JUNK.get(key, 99), (key, junk)


def test_reference_totals(measured):
    print("REF", {k: (o, len(j)) for k, (o, j) in measured.items()})
    assert sum(o for o, _ in measured.values()) >= MIN_TOTAL
    assert sum(len(j) for _, j in measured.values()) <= MAX_TOTAL_JUNK

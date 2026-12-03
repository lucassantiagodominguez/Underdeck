"""Whole decks built from a collection that owns every card: rules and sanity checks for each bracket,
plus what each reference commander must (and must not) get. Slow-ish: a few seconds per deck."""
from __future__ import annotations

from collections import Counter

import pytest

from commander_builder import bracket as br
from commander_builder.roles import effective_cmc

REFERENCE = [  # (commander, partner) — different colors, plans and kinds of commander
    ("Atla Palani, Nest Tender", None),
    ("Admiral Brass, Unsinkable", None),
    ("Selvala, Heart of the Wilds", None),
    ("Judith, the Scourge Diva", None),
    ("Kiki-Jiki, Mirror Breaker", None),
    ("Jeska, Thrice Reborn", "Ikra Shidiqi, the Usurper"),
]


@pytest.mark.parametrize("bracket", [3, 4, 5])
@pytest.mark.parametrize("cmd,partner", REFERENCE)
def test_deck_rules(builds, cmd, partner, bracket):
    r = builds(cmd, bracket, partner)
    names = [p.card.name for p in r.picks]
    assert r.size == 100
    assert len(names) == len(set(names)), "singleton"
    ident = frozenset().union(*(c.color_identity for c in r.commanders))
    assert all(p.card.color_identity <= ident and p.card.legal for p in r.picks)
    assert not br.check_deck([p.card for p in r.picks] + r.commanders, r.combos, bracket), "respects its bracket"
    lands = r.role_counts["land"]
    assert (27 if bracket == 5 else 32) <= lands <= 38
    assert not [p.card.name for p in r.picks if "{S}" in p.card.mana_cost], "no snow costs without snow lands"
    for role in ("ramp", "interaction", "draw"):
        assert r.role_counts[role] >= r.targets[role] * 0.7, f"{role}: {r.role_counts[role]}/{r.targets[role]}"


@pytest.mark.parametrize("bracket", [4, 5])
@pytest.mark.parametrize("cmd,partner", REFERENCE)
def test_has_a_winning_combo(builds, cmd, partner, bracket):
    r = builds(cmd, bracket, partner)
    assert r.combos and r.combos[0].wins, "with every card available there's always a combo that wins"


def test_b3_combos_have_three_pieces(builds):
    for cmd, partner in REFERENCE:
        for c in builds(cmd, 3, partner).combos:
            assert c.size >= 3


def test_kiki_jiki_uses_itself_in_its_combo(builds):
    assert any("Kiki-Jiki, Mirror Breaker" in c.cards for c in builds("Kiki-Jiki, Mirror Breaker", 4).combos)


def test_atla_runs_bombs_not_small_creatures(builds):
    r = builds("Atla Palani, Nest Tender", 4)
    bombs = sum("cheat" in p.reasons for p in r.picks)
    duds = sum("cheat_dud" in p.reasons for p in r.picks)
    assert bombs >= 8 and duds <= 3, (bombs, duds)


def test_brass_runs_pirates(builds):
    r = builds("Admiral Brass, Unsinkable", 3)
    pirates = sum(1 for p in r.picks if "Pirate" in p.card.type_line)
    assert pirates >= 20, pirates


def test_selvala_runs_cheap_big_creatures(builds):
    r = builds("Selvala, Heart of the Wilds", 4)
    big = [p for p in r.picks if "big_power" in p.reasons]
    assert len(big) >= 10, len(big)


def test_judith_runs_sac_outlets_and_fodder(builds):
    r = builds("Judith, the Scourge Diva", 3)
    aristo = sum("aristocrats" in p.reasons for p in r.picks)
    assert aristo >= 15, aristo


@pytest.mark.parametrize("cmd,partner", REFERENCE)
def test_curve_is_playable(builds, cmd, partner):
    r = builds(cmd, 4, partner)
    paying = [p for p in r.picks if not p.card.is_land and "cheat" not in p.reasons]
    avg = sum(effective_cmc(p.card) for p in paying) / len(paying)
    big_mana = any((t.tags["themes"].get("big_mana") or {}).get("enabler") for t in r.commanders)
    assert avg <= (4.3 if big_mana else 3.8), avg  # Selvala makes 10+ mana: its deck is allowed to be heavier

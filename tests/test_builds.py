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
    ("Winota, Joiner of Forces", None),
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
    assert avg <= (4.4 if big_mana else 3.8), avg  # Selvala makes 10+ mana: its deck is allowed to be heavier


@pytest.mark.parametrize("bracket", [3, 4, 5])
@pytest.mark.parametrize("cmd,partner", REFERENCE)
def test_suggested_swaps_are_sane(engine, builds, cmd, partner, bracket):
    """General rules for every suggestion, on every reference deck (instead of fixing them one by one):
    same job, a replacement whose text actually works here, and a proven card is only cut for a clearly better one."""
    from collections import Counter
    from commander_builder.engine import DUD_REASONS, pick_roles, proven, staple
    if True:
        r = builds(cmd, bracket, partner)
        deck = Counter({c.name: 1 for c in r.commanders}) + Counter({p.card.name: 1 for p in r.picks}) + Counter(r.basics)
        a = engine.analyze(deck, cmd, bracket, partner=partner)
        for weak, cand, why, *_ in a["swaps"]:
            ctx = (cmd, bracket, weak.card.name, cand.card.name)
            assert not set(cand.reasons) & DUD_REASONS, ctx
            wr = pick_roles(weak) - {"wincon"}
            gap = why[0].startswith("Al mazo le falta")  # filling an empty role from a role the deck has extra of
            assert gap or not wr or wr & pick_roles(cand), ctx
            if proven(weak.card):
                assert cand.score >= weak.score + 3 and cand.card.tags["power"] >= weak.card.tags["power"], ctx
            if staple(weak.card):
                assert staple(cand.card), ctx
            if "haymaker" in weak.reasons:
                assert "haymaker" in cand.reasons and weak.synergy <= 0, ctx


@pytest.mark.parametrize("cmd,partner", REFERENCE)
def test_at_most_two_armageddons(builds, cmd, partner):
    """Valuing Armageddon in Winota must not turn every deck into ten land-destruction spells."""
    for b in (4, 5):
        assert sum(br.is_mld(p.card) for p in builds(cmd, b, partner).picks) <= 2


@pytest.mark.parametrize("cmd,partner", REFERENCE)
def test_every_card_is_explained(engine, builds, cmd, partner):
    """Lucas: 'quiero entender el razonamiento de cada carta que incluye' (and why others aren't in)."""
    from commander_builder.explain import why_in, why_not
    r = builds(cmd, 4, partner)
    for p in r.picks:
        lines = why_in(p, r)
        assert lines and all(isinstance(x, str) and x for x in lines), p.card.name
    out = why_not("Fact or Fiction", r, engine)
    assert out["lines"]
    assert why_not("Sol Ring", r, engine)["in_deck"] or why_not("Sol Ring", r, engine)["lines"]


@pytest.mark.parametrize("cmd", ["Winota, Joiner of Forces", "Xyris, the Writhing Storm", "Judith, the Scourge Diva"])
def test_optimized_curve_is_not_heavier_than_upgraded(builds, cmd):
    # Lucas: "si los mazos son optimized, ¿no debería prestarle atención a la curva?"
    def avg(r):
        from commander_builder.roles import cheat_fits
        nl = [p for p in r.picks if not p.card.is_land and not cheat_fits(p.card, r.profile.get("cheat")) and p.forced_by != "combo"]  # the plan, not the curve
        return sum(p.card.cmc for p in nl) / len(nl)
    assert avg(builds(cmd, 4)) <= avg(builds(cmd, 3)) + 0.1


def test_every_build_explains_its_game_plan(builds):
    r = builds("Kinnan, Bonder Prodigy", 4)
    lines = " ".join(r.plan["lines"])
    assert "Gana" in lines and "Velocidad" in lines and "tutores" in lines

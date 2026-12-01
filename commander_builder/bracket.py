"""Commander Brackets (Wizards of the Coast) rules used by the builder and the analyzer.

Bracket 3 "Upgraded": max 3 Game Changers, no mass land denial, no chained extra turns
                      (we allow at most 1 extra-turn card), no two-card infinite combos.
Bracket 4 "Optimized": anything legal in Commander.
"""
from __future__ import annotations

import re

from .carddb import Card
from .combos import Combo

MLD_RE = re.compile(
    r"destroy all lands|destroy all (nonbasic )?lands|each player sacrifices (all|x|half)[^.]*lands|"
    r"lands don't untap|lands? (your opponents control )?don't untap|return all lands|exile all lands|"
    r"destroy all (artifacts, creatures, and )?lands|sacrifices? all lands|each player sacrifices [^.]*lands",
    re.I,
)
EXTRA_TURN_RE = re.compile(r"take an extra turn|takes an extra turn", re.I)

RULES = {
    3: {"max_game_changers": 3, "allow_mld": False, "max_extra_turn_cards": 1, "allow_two_card_combos": False, "max_tutors": 3},
    4: {"max_game_changers": 99, "allow_mld": True, "max_extra_turn_cards": 99, "allow_two_card_combos": True, "max_tutors": 99},
}


def is_mld(card: Card) -> bool:
    return bool(MLD_RE.search(card.oracle_text))


def is_extra_turn(card: Card) -> bool:
    return bool(EXTRA_TURN_RE.search(card.oracle_text))


def combo_allowed(combo: Combo, bracket: int) -> bool:
    if bracket >= 4:
        return True
    return not (combo.size <= 2 and combo.infinite)


def check_deck(cards: list[Card], combos: list[Combo], bracket: int) -> list[str]:
    """Return a list of violations of the target bracket (empty = ok)."""
    r = RULES[bracket]
    out = []
    gcs = [c.name for c in cards if c.game_changer]
    if len(gcs) > r["max_game_changers"]:
        out.append(f"{len(gcs)} Game Changers (máx. {r['max_game_changers']}): {', '.join(gcs)}")
    mld = [c.name for c in cards if is_mld(c)]
    if mld and not r["allow_mld"]:
        out.append("Destrucción masiva de tierras: " + ", ".join(mld))
    et = [c.name for c in cards if is_extra_turn(c)]
    if len(et) > r["max_extra_turn_cards"]:
        out.append("Demasiados turnos extra: " + ", ".join(et))
    bad = [c for c in combos if not combo_allowed(c, bracket)]
    for c in bad:
        out.append("Combo infinito de 2 cartas: " + c.short())
    return out


def estimate(cards: list[Card], combos: list[Combo]) -> int:
    """Lowest of brackets 3/4 the deck fits in (2 if it's clearly below 3)."""
    if not check_deck(cards, combos, 3):
        gcs = sum(c.game_changer for c in cards)
        has_combo = any(c.infinite for c in combos)
        return 3 if gcs or has_combo else 2
    return 4

"""Commander Brackets (Wizards of the Coast) rules used by the builder and the analyzer.

Bracket 3 "Upgraded": max 3 Game Changers, no mass land denial, no chained extra turns
                      (we allow at most 1 extra-turn card), no two-card infinite combos. No tutor cap: Wizards removed
                      the tutor restrictions on 21/10/2025 (the strongest tutors are Game Changers).
Bracket 4 "Optimized": anything legal in Commander.
Bracket 5 "cEDH": same rules as 4; the builder optimizes for speed (fast mana, tutors, cheap interaction, compact combos).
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
    3: {"max_game_changers": 3, "allow_mld": False, "max_extra_turn_cards": 1, "allow_two_card_combos": False, "max_tutors": 99},
    4: {"max_game_changers": 99, "allow_mld": True, "max_extra_turn_cards": 99, "allow_two_card_combos": True, "max_tutors": 99},
    5: {"max_game_changers": 99, "allow_mld": True, "max_extra_turn_cards": 99, "allow_two_card_combos": True, "max_tutors": 99},
}


def is_mld(card: Card) -> bool:
    return bool(MLD_RE.search(card.oracle_text))


def is_extra_turn(card: Card) -> bool:
    return bool(EXTRA_TURN_RE.search(card.oracle_text))


def combo_allowed(combo: Combo, bracket: int) -> bool:
    if bracket >= 4:
        return True
    if any(re.search(r"infinite (extra )?turns?\b", p, re.I) for p in combo.produces):
        return False  # Bracket 3 bans chaining extra turns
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
    """Lowest bracket (2-5) the deck plausibly belongs to."""
    from .roles import is_fast_mana, tag_card
    if not check_deck(cards, combos, 3):
        gcs = sum(c.game_changer for c in cards)
        has_combo = any(c.infinite for c in combos)
        return 3 if gcs or has_combo else 2
    nonland = [c for c in cards if not c.is_land]
    for c in nonland:
        tag_card(c)
    fast = sum(is_fast_mana(c) for c in cards)
    tutors = sum("tutor" in c.tags["roles"] for c in nonland)
    from .roles import effective_cmc, instant_speed
    avg = sum(effective_cmc(c) for c in nonland) / max(1, len(nonland))
    compact_win = any(c.wins and c.size <= 3 and c.mana_value_needed <= 6 for c in combos)
    # cEDH is all of it at once (catalog F9: Reyav's equipment deck with Helm + Celebrant and Armageddon isn't cEDH):
    # fast mana, tutors, cheap instant-speed interaction, a low curve and a compact win
    cheap_int = sum(1 for c in nonland if c.tags["roles"] & {"counter", "removal"} and effective_cmc(c) <= 2
                    and instant_speed(c))
    if fast >= 7 and tutors >= 5 and cheap_int >= 6 and avg <= 2.3 and compact_win:
        return 5
    return 4


def estimate_reasons(cards: list[Card], combos: list[Combo]) -> list[str]:
    """Why the estimate is what it is, card by card (for the table talk before the game)."""
    from .roles import effective_cmc, instant_speed, is_fast_mana, tag_card
    out = []
    gcs = [c.name for c in cards if c.game_changer]
    if gcs:
        out.append(f"{len(gcs)} Game Changer{'s' if len(gcs) > 1 else ''} ({'más de 3: Bracket 4' if len(gcs) > 3 else 'hasta 3 entra en Bracket 3'}): {', '.join(gcs)}.")
    mld = [c.name for c in cards if is_mld(c)]
    if mld:
        out.append("Destrucción masiva de tierras (Bracket 4): " + ", ".join(mld) + ".")
    et = [c.name for c in cards if is_extra_turn(c)]
    if et:
        out.append(f"Turnos extra ({'más de 1: Bracket 4' if len(et) > 1 else '1 entra en Bracket 3'}): " + ", ".join(et) + ".")
    two = [c for c in combos if not combo_allowed(c, 3)]
    if two:
        out.append("Combos infinitos de 2 cartas o de turnos infinitos (Bracket 4): " + "; ".join(c.short() for c in two[:4]) + ".")
    other = [c for c in combos if c.infinite and combo_allowed(c, 3)]
    if other:
        out.append(f"{len(other)} combo(s) de 3 o más piezas (permitidos en Bracket 3).")
    nonland = [c for c in cards if not c.is_land]
    for c in nonland:
        tag_card(c)
    fast = [c.name for c in cards if is_fast_mana(c)]
    tutors = [c.name for c in nonland if "tutor" in c.tags["roles"]]
    cheap = [c.name for c in nonland if c.tags["roles"] & {"counter", "removal"} and effective_cmc(c) <= 2 and instant_speed(c)]
    avg = sum(effective_cmc(c) for c in nonland) / max(1, len(nonland))
    out.append(f"Para cEDH (Bracket 5) hace falta todo junto: maná rápido {len(fast)}/7, tutores {len(tutors)}/5, "
               f"interacción barata {len(cheap)}/6, curva {avg:.2f} (≤ 2.3) y un combo compacto.")
    return out

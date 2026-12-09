"""El plan de juego de un mazo, por reglas (Lucas: "en mazos optimizados la estrategia debería estar más pulida"):
cómo gana, más o menos en qué turno, qué lo busca, qué lo protege y qué cartas no aportan nada a eso."""
from __future__ import annotations

import re

from .bracket import is_extra_turn
from .roles import cheat_fits, effective_cmc, is_fast_mana, is_haymaker, label

PLAN_REASONS_SKIP = {"interaction", "underdog", "narrow", "cheat_dud", "needs_snow", "tournament", "tourney_key", "tourney_absent", "edhrec", "haymaker", "anti_plan", "self_hate", "mld_offplan", "own_board", "creature_prot", "own_gy", "anti_hug", "color_hoser"}
ROLES = {"ramp", "draw", "interaction", "wipe", "tutor", "stax", "protection", "recursion", "wincon", "removal", "counter"}


def cantrip(card) -> bool:
    """A one-mana spell that sets up your draws and replaces itself (Preordain, Opt, Ponder): card selection, a job."""
    return (card.cmc <= 1 and bool(re.search(r"Instant|Sorcery", card.type_line))
            and bool(re.search(r"\bdraw a card\b", card.oracle_text, re.I))
            and bool(re.search(r"\bscry \d|look at the top|surveil \d", card.oracle_text, re.I)))


def _combo_mana(c, by) -> int:
    if c.mana_value_needed:
        return int(c.mana_value_needed)
    return int(sum(by[n].cmc for n in c.cards if n in by))


def game_plan(picks, combos, profile: dict, bracket: int, lands: int, commanders=()) -> dict:
    """picks: Pick objects of the 99 (lands included). Returns {"lines": [...], "loose": [names], "turn": int|None}."""
    nonland = [p for p in picks if not p.card.is_land]
    by = {p.card.name: p.card for p in picks} | {c.name: c for c in commanders}
    role = lambda p, r: r in p.card.tags["roles"] or r in p.reasons  # noqa: E731
    wins = [c for c in combos if c.wins]
    finishers = [p for p in nonland if role(p, "wincon") or is_haymaker(p.card)]
    themes = [label(t) for t in profile.get("themes", {})] + [f"tribal {t}" for t in sorted(profile.get("typal", []))]
    lines = []

    # 1) how it wins
    if wins:
        best = min(wins, key=lambda c: (len(c.cards), _combo_mana(c, by)))
        how = f"Gana con combo: {' + '.join(best.cards)}"
        if len(wins) > 1:
            how += f" (y {len(wins) - 1} línea(s) más)"
        lines.append(how + ".")
    elif finishers:
        lines.append("Gana por daño o desde la mesa: " + ", ".join(p.card.name for p in sorted(finishers, key=lambda p: -p.score)[:4])
                     + (f", con el plan de tu comandante ({', '.join(themes[:3])})." if themes else "."))
    else:
        lines.append("No le encontré una forma clara de ganar: ni combo ni finishers. Conviene sumar una.")

    # 2) speed: mana per turn from lands + cheap ramp, against what the main line costs
    ramp = [p for p in nonland if role(p, "ramp")]
    cheap_ramp = [p for p in ramp if effective_cmc(p.card, p.card.tags["roles"]) <= 2]
    fast = sum(is_fast_mana(p.card) for p in ramp)
    turn = None
    speed = f"Velocidad: {len(ramp)} de ramp ({len(cheap_ramp)} de 2 manás o menos{f', {fast} rápidos' if fast else ''})"
    if wins:
        # every piece has to be cast (the biggest one in a single turn) and the combo itself paid
        boost = min(3.0, 0.25 * len(cheap_ramp) + 0.4 * fast)  # extra mana per turn, roughly, from what you'd draw

        def turn_for(c):
            costs = [by[n].cmc + 2 * by[n].mana_cost.count("{X}") for n in c.cards if n in by]
            total, top = sum(costs), max(costs or [0])
            spent, t = 0.0, 0
            while t < 15:
                t += 1
                mana = t + boost * min(1.0, (t - 1) / 2)
                spent += mana
                if mana >= top and spent >= total:
                    return t
            return t
        best_t = min(wins, key=turn_for)
        turn = turn_for(best_t)
        speed += f"; con lo que robe, la línea más rápida ({' + '.join(best_t.cards)}) se puede armar más o menos desde el turno {turn}."
    else:
        speed += "."
    lines.append(speed)

    # 3) finding it and keeping it
    tutors = [p for p in nonland if role(p, "tutor")]
    draw = [p for p in nonland if role(p, "draw")]
    prot = [p for p in nonland if role(p, "protection")]
    counters = [p for p in nonland if role(p, "counter")]
    if wins or finishers:
        lines.append(f"Para encontrarlo: {len(tutors)} tutores y {len(draw)} de robo. "
                     f"Para protegerlo: {len(prot)} de protección y {len(counters)} counters.")
        if bracket >= 4 and wins and len(tutors) < 2:
            lines.append("En un mazo optimizado de combo conviene tener al menos 2-3 tutores para encontrar las piezas.")
        if bracket >= 4 and len(prot) + len(counters) < 3:
            lines.append("Poca protección para el plan: con menos de 3 entre protección y counters, una respuesta lo frena.")

    # 4) cards that don't help the plan (no role, no synergy, not a combo piece)
    in_combo = {n for c in combos for n in c.cards}
    loose = [p.card.name for p in sorted(nonland, key=lambda p: p.score)
             if p.synergy <= 0 and not p.card.tags["roles"] - {"land"} and p.card.name not in in_combo
             and not cheat_fits(p.card, profile.get("cheat"))
             and not (set(p.reasons) - PLAN_REASONS_SKIP - ROLES)
             and not is_extra_turn(p.card) and not cantrip(p.card)]
    if loose and bracket >= 4 and len(loose) <= 8:
        lines.append(f"No les encontré rol ni relación con el plan a: " + ", ".join(loose) + ". Si las jugás por algo, marcalo con «Explicar por qué la juego».")
    elif loose and bracket >= 4:
        lines.append(f"No entiendo el rol de {len(loose)} cartas del mazo: puede ser un plan que la app no detecta bien "
                     "(aggro de criaturas, por ejemplo). Si las jugás a propósito, explicámelo con «Explicar por qué la juego».")
    return {"lines": lines, "loose": loose, "turn": turn}

"""Plain-language explanations: why a card is in the deck, and why one isn't (Lucas: "quiero entender el razonamiento").

Everything here reads what the builder already computed (DeckResult.scored, profile, role counts): no new scoring.
"""
from __future__ import annotations

import re

from . import bracket as br
from .carddb import Card
from .collection import is_basic
from .engine import ROLE_LABEL, DeckResult, Engine, Pick, free_colors, pick_roles
from .roles import instant_speed
from .roles import cheat_fits, effective_cmc, label

ROLE_NAME = {"ramp": "ramp", "draw": "robo", "interaction": "interacción", "wipe": "board wipe", "tutor": "tutor",
             "protection": "protección", "recursion": "recursión", "stax": "stax", "wincon": "forma de ganar",
             "mld": "destrucción de tierras"}
COLOR = {"W": "blanco", "U": "azul", "B": "negro", "R": "rojo", "G": "verde", "C": "incoloro"}
SPECIAL = {  # reasons that deserve a full sentence
    "haymaker": "Es un haymaker: cuando resuelve, gana o rompe la partida.",
    "cheat": "Tu comandante la pone en juego sin pagarla, así que su costo no importa.",
    "cheat_dud": "Ojo: si tu comandante la revela, es un mal golpe (es chica y no hace mucho).",
    "recur_target": "Tu comandante la puede revivir.",
    "big_mana_payoff": "Tu comandante genera maná de sobra para pagarla.",
    "big_power": "Tiene mucho poder para lo que cuesta, y tu comandante usa el poder.",
    "trigger_attacker": "Es una criatura barata que ataca y dispara la habilidad de tu comandante.",
    "mld_board": "Rompe las tierras de todos, y tu mazo gana con lo que ya tiene en mesa.",
    "narrow": "Parte de su texto es para otro tipo de criatura o mecánica: acá esa parte no hace nada.",
    "needs_snow": "Necesita maná de nieve, y el mazo no lleva tierras nevadas.",
    "typal_support": "Apoya al tipo de criatura de tu comandante.",
    "anti_plan": "Va contra el plan: tu comandante cobra cuando las criaturas rivales se pegan entre ellas, y esta las mata o no las deja desgirarse.",
    "mld_offplan": "Rompe las tierras de todos, pero tu mazo no gana solo desde la mesa: te frena a vos también.",
    "self_hate": "Te rompe tu propio mazo: castiga las tierras no básicas y una base de tres colores está llena de ellas.",
    "own_board": "Es una barrida pareja, y tu mazo gana con sus propias criaturas: te barre a vos primero.",
    "creature_prot": "Protege criaturas, y tu comandante no es una criatura: acá no lo cuida.",
    "own_gy": "Exilia cartas de tu cementerio, y tu comandante vive de lo que hay ahí.",
    "anti_hug": "Corta el robo que tu comandante reparte: va contra el plan de group hug.",
    "color_hoser": "Solo sirve contra un color: en una mesa casual muchas veces no tiene objetivo.",
    "tournament": "",
    "edhrec": "",
    "tourney_key": "Es carta clave del mazo: la juega la mayoría de las listas de torneo de tu comandante.",
    "tourney_absent": "Casi ninguna lista de torneo de tu comandante la juega, y acá no tiene sinergia: es relleno genérico.",
    "combo_spare": "",
}


def _roles(p: Pick) -> str:
    return ", ".join(ROLE_NAME.get(r, r) for r in sorted(pick_roles(p))) or ""


def _plan(p: Pick) -> list[str]:
    return [label(r) for r in p.reasons if r not in SPECIAL and r not in ROLE_NAME and r not in ("interaction", "underdog")]


def quality_notes(card: Card) -> list[str]:
    """Why power_score likes (or dislikes) the card, in words."""
    t, out = card.text, []
    cmc = effective_cmc(card, card.tags["roles"])
    if cmc <= 2:
        out.append("barata")
    elif cmc >= 6:
        out.append("cara")
    if instant_speed(card):
        out.append("instantánea")
    if re.search(r"\bwhenever\b|at the beginning of (?!(the|your) next)", t):
        out.append("da valor repetido")
    if re.search(r"for each|\bx\b|double", t):
        out.append("escala")
    if re.search(r"each opponent|each other player", t):
        out.append("afecta a todos los rivales")
    if len(card.tags["roles"] - {"wincon", "land"}) >= 2:
        out.append("cumple varios roles")
    if card.game_changer:
        out.append("Game Changer")
    return out


def score_line(p: Pick, bracket: int) -> str:
    c = p.card
    qual = c.tags["power"]
    rest = p.score - qual - (1.3 if bracket < 5 else 0.6) * p.synergy
    parts = [f"calidad propia {qual:.1f}/10"]
    if p.synergy:
        parts.append(f"sinergia con tu comandante {p.synergy:+.1f}")
    if abs(rest) >= 0.3:
        parts.append(f"otros ajustes {rest:+.1f}" + (" (cEDH premia velocidad)" if bracket >= 5 else ""))
    notes = quality_notes(c)
    return f"Puntaje {p.score:.1f}: " + ", ".join(parts) + "." + (f" Es {', '.join(notes)}." if notes else "")


def _land(p: Pick, res: DeckResult) -> list[str]:
    c = p.card
    ident = set(res.identity)
    free = free_colors(c) & ident
    out = []
    if c.game_changer:
        out.append("Es una tierra Game Changer: da mucho maná.")
    if re.search(r"search your library for (a|an) [^.]*(land|plains|island|swamp|mountain|forest)", c.text):
        out.append("Es una fetch: busca la tierra del color que te falte.")
    if len(ident) >= 2 and len(free) >= 2:
        out.append("Arregla colores: da " + ", ".join(COLOR[x] for x in sorted(free)) + " sin pagar nada extra.")
    elif free:
        out.append("Da " + ", ".join(COLOR[x] for x in sorted(free)) + ".")
    elif set(c.produced_mana) & ident:
        out.append("Ojo: los colores de tu mazo solo los da pagando maná extra (es un filtro); gratis da incoloro.")
    if re.search(r"enters (the battlefield )?tapped", c.text):
        out.append("Entra tapeada" + (" salvo que se cumpla una condición." if "unless" in c.text else "."))
    roles = c.tags["roles"] - {"land"}
    if roles or p.synergy > 0:
        what = ", ".join([ROLE_NAME.get(r, r) for r in sorted(roles)] + _plan(p))
        out.append(f"Además tiene una habilidad útil ({what}).")
    out.append("Underdeck elige primero las tierras de tu colección que arreglan colores o hacen algo, y completa con básicas.")
    return out


def why_in(p: Pick, res: DeckResult) -> list[str]:
    """Why this card is in the deck, in a few sentences."""
    if p.card.is_land:
        return _land(p, res)
    cmd = res.commanders[0].name.split(",")[0]
    out = []
    fb = p.forced_by
    combo = next((k for k in res.combos if p.card.name in k.cards), None)
    spare = next((k for k in res.spares if p.card.name in k.cards), None) if fb == "repuesto de combo" else None
    if spare:
        out.append("Es pieza de repuesto del combo: " + " + ".join(spare.cards) + " hace lo mismo que una línea que ya está "
                   "en el mazo, así que si te sacan o no encontrás una pieza, esta la reemplaza.")
    elif fb == "combo" or combo:
        out.append("Es pieza del combo " + " + ".join(combo.cards if combo else [p.card.name]) + ".")
    elif fb in ROLE_LABEL.values():
        role = next(r for r, lbl in ROLE_LABEL.items() if lbl == fb)
        out.append(f"Entró para cubrir el cupo de {fb.lower()} (el mazo apunta a {res.targets.get(role, '?')}); "
                   "entre las de ese rol que tenés, es de las de mejor puntaje.")
    elif fb == "sinergia":
        out.append(f"Entró por puntaje, en buena parte por cómo encaja con {cmd}.")
    elif fb == "calidad":
        out.append("Entró por puntaje: es de las mejores cartas de tu colección que quedaban, aunque no tenga que ver con el plan.")
    roles = _roles(p)
    if roles:
        out.append(f"Qué hace en el mazo: {roles}.")
    plan = _plan(p)
    if plan:
        out.append(f"Encaja con el plan de {cmd}: {', '.join(plan)}.")
    out += [SPECIAL[r] for r in p.reasons if SPECIAL.get(r)]
    if "tournament" in p.reasons:
        rate = ((res.profile or {}).get("tourney_rates") or {}).get(p.card.name)
        out.append(f"La juega el {round(100 * rate)}% de los mazos de torneo de {cmd} (EDHTop16)." if rate
                   else f"La juegan los mazos de torneo de {cmd} (EDHTop16).")
    if "edhrec" in p.reasons:
        rate = ((res.profile or {}).get("edhrec_rates") or {}).get(p.card.name)
        out.append(f"Es de las cartas propias de {cmd} en EDHREC: la juega el {round(100 * rate)}% de sus mazos, mucho más que otros mazos de sus colores." if rate
                   else f"Es de las cartas propias de {cmd} en EDHREC (sus mazos la juegan mucho más que otros de sus colores).")
    if p.underdog:
        out.append("⭐ Underdog: poca gente la juega, pero acá rinde por lo que hace.")
    out.append(score_line(p, res.bracket))
    return out


def why_not(name: str, res: DeckResult, engine: Engine) -> dict:
    """Why a card is NOT in the deck. Returns {"name", "lines", "in_deck"}."""
    db = engine.db
    card = db.get(name)
    if not card and len(name) >= 4:  # "fact or fic", "henge": take the closest name
        from .carddb import normalize
        q = normalize(name)
        hits = [c for c in db.cards if normalize(c.name).startswith(q)] or [c for c in db.cards if q in normalize(c.name)]
        card = min(hits, key=lambda c: (not (engine.col and engine.col.owns(c.name)), len(c.name)), default=None)
    if not card:
        return {"name": name, "lines": [f"No encuentro «{name}» entre las cartas de Scryfall. ¿Está bien escrita?"], "in_deck": False}
    name = card.name
    picks = {p.card.name: p for p in res.picks}
    if name in picks:
        return {"name": name, "lines": ["Está en el mazo."] + why_in(picks[name], res), "in_deck": True}
    if name in {c.name for c in res.commanders}:
        return {"name": name, "lines": ["Es tu comandante."], "in_deck": True}
    if is_basic(name):
        return {"name": name, "lines": ["Las básicas se reparten según los símbolos de maná del mazo."], "in_deck": False}
    lines = []
    if not card.legal:
        return {"name": name, "lines": ["No es legal en Commander (está prohibida)."], "in_deck": False}
    if not card.color_identity <= res.identity:
        off = card.color_identity - res.identity
        return {"name": name, "lines": ["Tiene " + ", ".join(COLOR[x] for x in sorted(off)) + " en su identidad de color, y tu comandante no."], "in_deck": False}
    owned = engine.col is not None and engine.col.owns(name)
    if not owned:
        lines.append("No la tenés en tu colección, y Underdeck solo arma con lo que tenés.")
    if res.bracket < 4 and br.is_mld(card):
        lines.append("Es destrucción masiva de tierras: no se permite en Bracket 3.")
    p = res.scored.get(name)
    if p is None:  # not owned: score it the same way, to say whether it would make it
        engine.bracket = res.bracket
        p = engine.score(card, res.profile)
    rules = br.RULES[res.bracket]
    deck = list(picks.values())
    if card.game_changer and sum(q.card.game_changer for q in deck) >= rules["max_game_changers"]:
        lines.append(f"Es Game Changer y el mazo ya tiene el máximo del Bracket {res.bracket} ({rules['max_game_changers']}).")
    if "tutor" in card.tags["roles"] and sum("tutor" in q.card.tags["roles"] for q in deck) >= rules["max_tutors"]:
        lines.append(f"Es tutor y el mazo ya tiene el máximo del Bracket {res.bracket} ({rules['max_tutors']}).")
    if br.is_extra_turn(card) and sum(br.is_extra_turn(q.card) for q in deck) >= rules["max_extra_turn_cards"]:
        lines.append("Da turnos extra y el mazo ya tiene el máximo del bracket.")
    if "{S}" in card.mana_cost:
        lines.append(SPECIAL["needs_snow"])
    if card.is_land:
        free = free_colors(card) & set(res.identity)
        if set(card.produced_mana) & set(res.identity) and not free:
            lines.append("Solo da los colores del mazo pagando maná extra (es un filtro): Underdeck prefiere duales, fetches o básicas.")
        if re.search(r"enters (the battlefield )?tapped", card.text) and "unless" not in card.text:
            lines.append("Entra tapeada siempre.")
        lines.append("Underdeck eligió otras tierras de tu colección que arreglan mejor los colores o hacen algo útil.")
        return {"name": name, "lines": lines, "in_deck": False}

    roles = pick_roles(p) - {"wincon"}
    what = _roles(p)
    lines.append(f"Lo que ve en ella: {what}." if what else "Su trabajo es el plan del comandante." if _plan(p) else
                 "No le detecté un rol claro (ramp, robo, interacción, tutor…): si la jugás por algo, explicámelo en «Analizar un mazo».")
    plan = _plan(p)
    if plan:
        lines.append("Encaja con el plan: " + ", ".join(plan) + ".")
    elif res.profile.get("themes") or res.profile.get("typal"):
        lines.append("No encaja con el plan que detecté para tu comandante.")
    lines += [SPECIAL[r] for r in p.reasons if r in SPECIAL and r != "haymaker"]
    lines.append(score_line(p, res.bracket))

    # compare with what made it
    nonland = [q for q in deck if not q.card.is_land]
    same = [q for q in nonland if pick_roles(q) & roles] if roles else []
    if same:
        worst = min(same, key=lambda q: q.score)
        role = sorted(pick_roles(worst) & roles)[0]
        n = sum(role in pick_roles(q) for q in nonland)
        target = res.targets.get(role)
        cupo = f" El mazo ya tiene {n} de {ROLE_NAME.get(role, role)}" + (f" (objetivo {target})." if target else ".")
        if p.score < worst.score:
            why_w = _plan(worst)
            lines.append(f"La de {ROLE_NAME.get(role, role)} más floja que entró es {worst.card.name} ({worst.score:.1f})"
                         + (f", que suma por {', '.join(why_w)}." if why_w else ".") + cupo)
        else:
            lines.append(f"Su puntaje alcanzaba (la más floja de {ROLE_NAME.get(role, role)} que entró, {worst.card.name}, tiene {worst.score:.1f})."
                         + cupo + " Al llenar ese cupo Underdeck prioriza lo barato y lo instantáneo, y cuando un rol ya se pasó"
                         " del objetivo las cartas de ese rol valen menos en el relleno.")
    worst_all = min(nonland, key=lambda q: q.score, default=None)
    if worst_all and p.score < worst_all.score and not same:
        lines.append(f"La carta más floja que entró tiene {worst_all.score:.1f} ({worst_all.card.name}): esta no llega.")
    eff = effective_cmc(card, card.tags["roles"])
    if eff >= 6 and not cheat_fits(card, res.profile.get("cheat")):
        top = sum(effective_cmc(q.card, q.card.tags["roles"]) >= 6 and not cheat_fits(q.card, res.profile.get("cheat")) for q in nonland)
        if top >= res.max_top:
            lines.append(f"Cuesta {int(eff)} o más y el mazo ya tiene {top} cartas así (tope {res.max_top} en Bracket {res.bracket}, para que la curva sea jugable).")
    return {"name": name, "lines": lines, "in_deck": False}

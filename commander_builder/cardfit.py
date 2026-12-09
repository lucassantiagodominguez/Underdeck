"""«¿Dónde va esta carta?»: you name a card, it says which of your decks it improves and what it replaces.

It only recommends a card where it beats something with the same brakes as "Analizar un mazo" (same job, staples
only for staples, on-plan finishers never cut…): the analysis runs on each deck with a collection holding only
that card, so if it doesn't come up as a swap there, it isn't worth it in that deck."""
from __future__ import annotations

import bisect
from collections import Counter

from .collection import Collection
from .engine import Engine
from .roles import label, tag_card

_POWERS: list[float] = []


def quality(engine: Engine, card) -> dict:
    """How good the card is on its own, against every legal nonland card (percentile of its power score)."""
    if not _POWERS:
        _POWERS.extend(sorted(tag_card(c).tags["power"] for c in engine.db.cards if c.legal and not c.is_land and c.edhrec_rank))
    p = tag_card(card).tags["power"]
    pct = round(100 * bisect.bisect_left(_POWERS, p) / max(1, len(_POWERS)))
    word = ("muy buena" if pct >= 97 else "buena" if pct >= 80 else "correcta" if pct >= 50 else "floja")
    return {"power": round(p, 2), "percentile": pct, "label": word}


def _reasons_es(p) -> list[str]:
    return [label(r) for r in p.reasons if not r.startswith(("tournament", "tourney_", "edhrec", "underdog"))][:4]


CLEAR_WIN = 1.5  # points a card must beat the weakest card doing its job by


def card_fit(engine: Engine, name: str, decks: list[dict], default_bracket: int = 4, log=lambda m: None) -> dict:
    """decks: [{"name", "cards": Counter, "commanders": [..] (optional), "bracket": int|None}]."""
    card = engine.db.get(name)
    if card is None:
        raise ValueError(f"No encuentro «{name}» en Scryfall.")
    if card.is_land and "Basic" in card.type_line:
        raise ValueError("Las tierras básicas van en cualquier mazo de su color.")
    if not card.legal:
        return {"card": card.name, "image": card.image, "quality": quality(engine, card), "worth": False, "rows": [],
                "verdict": "No es legal en Commander (está prohibida o no es una carta de torneo)."}
    one = Collection(engine.db)
    one.add(Counter({card.name: 1}))
    sub = Engine(engine.db, one, log=lambda m: None)
    rows = []
    for i, d in enumerate(decks, 1):
        log(f"Probando en {d['name']} ({i} de {len(decks)})")
        cmds = list(d.get("commanders") or [])
        b = int(d.get("bracket") or default_bracket)
        b = b if b in (3, 4, 5) else (3 if b < 3 else 5)
        row = {"deck": d["name"], "url": d.get("url"), "bracket": b, "commanders": cmds}
        names = {(engine.db.get(n) or card).name for n in d["cards"]}
        if card.name in names:
            rows.append(dict(row, status="ya", text="Ya la tiene."))
            continue
        try:
            r = sub.analyze(d["cards"], cmds[0] if cmds else None, b, cmds[1] if len(cmds) > 1 else None)
        except ValueError as e:
            rows.append(dict(row, status="error", text=str(e)))
            continue
        row["commanders"] = [c.name for c in r["commanders"]]
        identity = frozenset().union(*(c.color_identity for c in r["commanders"]))
        if not card.color_identity <= identity:
            rows.append(dict(row, status="colores", text="Fuera de los colores del comandante."))
            continue
        me = sub.score(card, r["profile"])
        row.update(score=round(me.score, 1), synergy=round(me.synergy, 1), plan=_reasons_es(me))
        swap = next(((w, why, better) for w, cand, why, better in r["swaps"] if cand.card.name == card.name), None)
        if swap:
            w, why, better = swap
            rows.append(dict(row, status="entra", out=w.card.name, out_image=w.card.image, out_score=round(w.score, 1),
                             why=list(better), why_out=list(why)[:2]))
        else:
            nonland = sorted((p for p in r["picks"] if not p.card.is_land), key=lambda p: p.score)
            floor = nonland[min(9, len(nonland) - 1)].score if nonland else 0
            # what it would compete with: the weakest card doing the same job (plan or role)
            mine = set(me.reasons) - {"tournament", "tourney_key", "tourney_absent", "edhrec", "underdog"}
            rival = next((p for p in nonland if set(p.reasons) & mine and p.card.name not in r["protected"]), None)
            if rival:
                row.update(rival=rival.card.name, rival_image=rival.card.image, rival_score=round(rival.score, 1))
            if rival and me.synergy > 0 and me.score >= rival.score + CLEAR_WIN and me.score >= floor:
                # the analysis spent that slot on another card from the collection (Mila over Tormenting Voice), but the
                # question here is about THIS card: it clearly beats the weakest card doing its job, so it goes in
                rows.append(dict(row, status="entra", out=rival.card.name, out_image=rival.card.image,
                                 out_score=round(rival.score, 1), why=["Cumple el mismo rol o plan y le gana con claridad."],
                                 why_out=[f"Puntaje {rival.score:.1f} contra {me.score:.1f}."]))
            elif me.synergy > 0:
                text = ("Encaja con el plan (" + ", ".join(row["plan"]) + "), pero no le gana con claridad a ninguna carta del mazo."
                        if row["plan"] else "Encaja con el plan, pero no le gana con claridad a ninguna carta del mazo.")
                rows.append(dict(row, status="encaja", text=text, floor=round(floor, 1)))
            else:
                rows.append(dict(row, status="no", text="No le aporta nada al plan de este comandante.", floor=round(floor, 1)))
    order = {"entra": 0, "encaja": 1, "no": 2, "ya": 3, "colores": 4, "error": 5}
    rows.sort(key=lambda x: (order[x["status"]], -(x.get("score") or 0)))
    q = quality(engine, card)
    fits = [x for x in rows if x["status"] == "entra"]
    if fits:
        verdict = (f"Vale la pena: mejora {len(fits)} de tus mazos." if len(fits) > 1 else f"Vale la pena en {fits[0]['deck']}.")
    elif any(x["status"] == "ya" for x in rows) and not any(x["status"] == "encaja" for x in rows):
        verdict = "Ya está en los mazos donde va; en los demás no mejora nada."
    elif all(x["status"] in ("colores", "error") for x in rows):
        verdict = "No entra en los colores de ninguno de tus mazos."
    else:
        verdict = (f"No la recomiendo: es una carta {q['label']} y en tus mazos no supera a lo que ya juegan."
                   if q["percentile"] < 80 else
                   f"Es una carta {q['label']}, pero en tus mazos no supera a lo que ya juegan (o no les sirve al plan).")
    return {"card": card.name, "image": card.image, "quality": q, "verdict": verdict, "rows": rows,
            "worth": bool(fits)}

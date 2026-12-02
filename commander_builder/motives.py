"""Read the player's own reason for keeping a card and answer it.

No AI here: we look for the usual ways people justify a card ("stax", "combo con X",
"protege al comandante", "contra mi mesa"…), compare that with what the card actually
does, and reply like a deck-building buddy would: agree, push back, or point to a card in
the collection that does the same job better.
"""
from __future__ import annotations

import re

from .carddb import normalize
from .roles import label

# role -> words a player would use for it (Spanish and English, accents optional)
ROLE_WORDS = {
    "ramp": r"ramp|man[aá]|acelera|fast mana|rocks?",
    "draw": r"rob[oa]|card draw|draw|ventaja|recarga|card advantage",
    "interaction": r"interac|removal|remoci[oó]n|respuesta|sac[aá]r? (amenazas|cosas)|counter|contra(rrest|hechiz)|kill|mata",
    "wipe": r"wipe|barrid|limpi[ae] (la )?mesa|reset",
    "tutor": r"tutor|busca(r|dor)?\b",
    "protection": r"protec|protege|cubre|seguro|hexproof|indestructible",
    "stax": r"stax|lock|tax|impuesto|frena|traba|hate|castiga|rompe (los )?combos? (rival|ajeno)",
    "wincon": r"gan(a|ar)\b|win ?con|finisher|cierra|remata|plan b",
    "recursion": r"recursi|revive|reanima|recupera|devuelve",
}
COMBO = r"combo|loop|infinit|l[ií]nea|engine|motor|sinergia con|junto (a|con)|va con|para (hacer|armar)"
META = r"meta|mi mesa|mi grupo|mis amigos|pod|en mi playgroup|contra (los|mis)"
PET = r"me gusta|favorit|pet|flavor|tem[aá]tic|nostalg|divertid|fun\b|porque s[ií]|la tengo foil|bling"
BUDGET = r"no tengo|no la tengo|presupuesto|budget|cara|precio"


def _has(pat: str, text: str) -> bool:
    return re.search(pat, text) is not None


def mentioned_cards(reason: str, deck_names: list[str], skip: str) -> list[str]:
    """Deck cards named in the reason (full name, a face name, or the part before a comma)."""
    t = normalize(reason)
    out = []
    for n in deck_names:
        if n == skip:
            continue
        keys = {normalize(n)} | {normalize(p) for p in n.split("//")} | {normalize(n.split(",")[0])}
        if any(len(k) >= 5 and re.search(r"(?<![a-z])" + re.escape(k) + r"(?![a-z])", t) for k in keys):
            out.append(n)
    return out


def interpret(pick, reason: str, roles_of, deck_names: list[str], alternatives: list) -> dict:
    """Return {"roles", "linked", "reply": [sentences], "kind"} for one kept card.

    roles_of(card) -> set of role tags; alternatives: scored picks from the collection, best first.
    """
    card = pick.card
    t = reason.lower()
    have = roles_of(card) | set(card.tags.get("roles", ()))
    said = {r for r, pat in ROLE_WORDS.items() if _has(pat, t)}
    linked = mentioned_cards(reason, deck_names, card.name)
    reply, added = [], set()

    if not reason.strip():
        return {"roles": set(), "linked": [], "kind": "sin motivo",
                "reply": ["La respeto. Si me escribís el motivo, te digo si estoy de acuerdo o si veo algo mejor."]}

    agree = said & have
    new = said - have
    if agree:
        reply.append("De acuerdo: yo también la veo como " + ", ".join(label(r) for r in sorted(agree)) + ".")
    seen = sorted(have - said - {"land", "removal", "counter", "interaction"} | (have & {"interaction"} - said))
    if new and seen and not agree:
        reply.append("Ojo: por el texto yo la veo como " + ", ".join(label(r) for r in seen)
                     + ", no como " + ", ".join(label(r) for r in sorted(new))
                     + ". Si igual cumple ese papel en tu mesa, la cuento así también.")
        added = new
    elif new:
        reply.append("Por el texto no le detectaba " + ", ".join(label(r) for r in sorted(new))
                     + "; te creo y desde ahora la cuento así en los roles del mazo.")
        added = new

    if linked:
        reply.append("Entendido, va con " + ", ".join(linked) + ": tampoco voy a sugerir sacar esa(s).")
    elif _has(COMBO, re.sub(r"combos? (de )?(los |mis )?(rival|ajeno|oponente|otros)\w*", "", t)):
        reply.append("Mencionás un combo o una línea pero no reconocí con qué carta del mazo; "
                     "si la nombrás, protejo las dos piezas.")

    if _has(META, t):
        reply.append("Es una elección por tu mesa: eso yo no lo puedo ver, así que manda tu criterio.")
    if _has(PET, t):
        reply.append("Motivo personal: válido, no la vuelvo a sugerir.")

    # push back: for the job you describe, is there something clearly better in the collection?
    job = said or (have - {"land", "removal", "counter"})
    better = next((a for a in alternatives
                   if a.card.name != card.name and a.card.name not in deck_names
                   and (roles_of(a.card) | set(a.card.tags.get("roles", ()))) & job
                   and a.score >= pick.score + 2.0), None)
    pushed = bool(better and not (_has(META, t) or _has(PET, t) or linked))
    if pushed:
        why = []
        if better.card.cmc < card.cmc:
            why.append(f"cuesta {card.cmc - better.card.cmc:g} menos")
        if "Instant" in better.card.type_line and "Instant" not in card.type_line:
            why.append("es instantánea")
        if better.synergy > pick.synergy:
            why.append("encaja mejor con tu comandante")
        reply.append(f"Igual te tiro una: para ese mismo trabajo tenés {better.card.name} en la colección"
                     + (f" ({', '.join(why)})" if why else "") + ". Si no te convence, queda como está.")

    if not reply:
        reply.append("No llegué a interpretar el motivo con mis reglas, pero lo guardo y respeto tu decisión.")
    kind = "discusión" if pushed else ("acuerdo" if agree else "anotado")
    return {"roles": added, "linked": linked, "reply": reply, "kind": kind}

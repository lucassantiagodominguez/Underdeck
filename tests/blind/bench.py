"""Blind battery: how well the app understands commanders nobody tuned it on (Lucas 15/12/2026).

For each commander it builds a deck with Lucas' collection (tests/real/coleccion.txt.gz) and measures it against a
frozen copy of the commander's EDHREC page (tests/blind/edhrec.json.gz). EDHREC is the yardstick, not the answer: an
underdog off the page is welcome, so no single number has to reach 100%. What the numbers catch is drift:
- clave:  the commander's own cards (EDHREC synergy >= KEY_SYN) that Lucas owns: how many the deck plays;
- oscuras: picks that aren't on the commander's page at all AND almost nobody plays (rank > OBSCURE_RANK): filler;
- combos: the commander's own winning lines (<= 3 cards) Lucas owns complete: is one built in or offered?
Two modes: "datos" (EDHREC injected, as the app runs online) and "reglas" (no online data: what the rules alone read)."""
from __future__ import annotations

import gzip
import json
from pathlib import Path

HERE = Path(__file__).parent
KEY_SYN = 0.25
OBSCURE_RANK = 3000
WIPE_RATE = 0.2
RAMP_EXCESS = 6


def load_set() -> dict:
    return json.loads((HERE / "commanders.json").read_text(encoding="utf-8"))


def load_snapshot() -> dict:
    with gzip.open(HERE / "edhrec.json.gz", "rt", encoding="utf-8") as f:
        return json.load(f)


def snapshot_weights(snap: dict):
    """Drop-in for engine.edhrec_weights that reads the frozen pages."""
    def weights(cmds, bracket, log=None):
        d = snap.get(f"{cmds[0].name}|{bracket}") or {}
        return ({n: round(s * d["confidence"], 3) for n, s in d.get("synergy", {}).items() if s >= 0.2},
                d.get("rates", {}))
    return weights


def snapshot_tags(snap: dict):
    """Drop-in for engine.edhrec_tags."""
    def tags(cmds, bracket):
        return (snap.get(f"{cmds[0].name}|{bracket}") or {}).get("tags") or {}
    return tags


def _roles(card) -> set:
    from commander_builder.roles import tag_card
    tag_card(card)
    return card.tags["roles"]


def measure(engine, db, owned: set, snap: dict, name: str, bracket: int = 4) -> dict:
    from commander_builder import combos as cb
    c = db.get(name)
    ref = snap.get(f"{c.name}|{bracket}") or {"synergy": {}, "rates": {}}
    r = engine.build(c.name, bracket, with_upgrades=False)
    picks = {p.card.name: p for p in r.picks if not p.card.is_land}
    ident = c.color_identity

    def mine(n):
        k = db.get(n)
        return n in owned and k is not None and k.legal and k.color_identity <= ident and not k.is_land

    key = {n for n, s in ref["synergy"].items() if s >= KEY_SYN and mine(n)}
    obscure = sorted(n for n, p in picks.items() if n not in ref["rates"] and p.forced_by not in ("combo", "repuesto de combo")
                     and (db.get(n).edhrec_rank or 10**6) > OBSCURE_RANK)
    fill = [p.score for p in picks.values() if p.forced_by in ("sinergia", "calidad")]
    floor = min(fill) if fill else 99.0
    pool = [n for n in owned if db.get(n).legal and db.get(n).color_identity <= ident]
    allowed = {3: False, 4: True, 5: True}[bracket]
    own_lines = [x for x in cb.find_combos(pool, [c.name])["included"]
                 if c.name in x.cards and x.wins and x.size <= 3 and allowed]
    shown = {frozenset(x.cards) for x in list(r.combos) + list(r.combo_alts)}
    return {"clave": len(key), "clave_ok": len(key & set(picks)), "faltan": sorted(key - set(picks), key=lambda n: -ref["synergy"][n]),
            "spells": len(picks), "cmc": round(sum(p.card.cmc for p in picks.values()) / max(1, len(picks)), 2),
            "top": sum(p.card.cmc >= 6 for p in picks.values()), "fuera": sum(n not in ref["rates"] for n in picks), "oscuras": obscure, "lineas_cmd": len(own_lines),
            "linea_ok": (not own_lines) or any(c.name in s for s in shown),
            # the commander has its own winning line in the collection: is the deck's built-in line one of the commander's?
            "linea_propia": (not own_lines) or any(c.name in x.cards for x in r.combos),
            "combos_armados": [" + ".join(x.cards) for x in r.combos],
            # role balance (Lucas 16/12, Missy: 21 ramp for 11, one wipe that kills nothing, Cybermen pushed out)
            "ramp": sum("ramp" in p.reasons for p in picks.values()), "ramp_obj": r.targets.get("ramp", 0),
            "barridas": r.role_counts.get("wipe", 0),
            # wipes its players run (>= WIPE_RATE of its decks) that Lucas owns: what the commander's table expects
            "barridas_pagina": sorted(n for n, q in ref["rates"].items() if q >= WIPE_RATE and mine(n)
                                      and "wipe" in _roles(db.get(n))),
            # the commander's key cards left out although they score above the weakest filler that got in: the
            # filler order (theme saturation, role excess) pushed them out, not their own value
            "empujadas": sorted(n for n in key - set(picks) if n in r.scored and r.scored[n].score > floor),
            "lineas_ej": [" + ".join(x.cards) for x in own_lines[:3]]}


def summary(rows: dict) -> dict:
    k = sum(v["clave"] for v in rows.values())
    return {"comandantes": len(rows), "clave": round(sum(v["clave_ok"] for v in rows.values()) / max(1, k), 3),
            "oscuras": sum(len(v["oscuras"]) for v in rows.values()),
            "cmc": round(sum(v["cmc"] for v in rows.values()) / max(1, len(rows)), 2),
            "top": round(sum(v["top"] for v in rows.values()) / max(1, len(rows)), 1),
            "fuera": round(sum(v["fuera"] for v in rows.values()) / max(1, sum(v["spells"] for v in rows.values())), 3),
            "combos_sin_ofrecer": [n for n, v in rows.items() if not v["linea_ok"]],
            "combo_ajeno": [n for n, v in rows.items() if not v["linea_propia"]],
            "ramp_de_mas": [n for n, v in rows.items() if v["ramp"] - v["ramp_obj"] >= RAMP_EXCESS],
            "pocas_barridas": [n for n, v in rows.items() if v["barridas"] < min(2, len(v["barridas_pagina"]))],
            "empujadas": sum(len(v["empujadas"]) for v in rows.values()),
            "con_empujadas": [n for n, v in rows.items() if v["empujadas"]]}

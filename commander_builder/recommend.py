"""Rank the commanders you own (and partner pairs) by how competitive a deck built from YOUR collection would be.

Each metric is turned into a percentile among your commanders, so the ranking is relative to what you can build.
"""
from __future__ import annotations

from itertools import combinations

from . import cedh_meta
from .carddb import normalize
from .collection import is_basic
from .combos import find_combos, with_sinks
from .engine import TARGETS, Engine, roles_of
from .roles import commander_profile, is_fast_mana, label, tag_card

TIERS = [(85, "S"), (70, "A"), (50, "B"), (30, "C"), (0, "D")]
WEIGHTS = {
    3: {"quality": 0.3, "coverage": 0.2, "on_plan": 0.25, "cmd": 0.15, "combo": 0.1},
    4: {"quality": 0.3, "coverage": 0.15, "on_plan": 0.2, "cmd": 0.1, "fast": 0.05, "combo": 0.1, "meta": 0.1},
    5: {"quality": 0.15, "fast": 0.1, "tutors": 0.1, "cmd": 0.05, "combo": 0.15, "meta": 0.45},
}


def _is_plain_partner(c) -> bool:
    return "Partner" in c.keywords and "partner with" not in c.text


def recommend(engine: Engine, bracket: int = 4, owned_only: bool = True, limit: int = 40, combos_for: int = 12, log=print) -> list[dict]:
    db, col = engine.db, engine.col
    if col is None or not len(col):
        raise ValueError("Primero cargá tu colección.")
    engine.bracket = bracket
    owned = [c for c in col.cards() if c and c.legal and not is_basic(c.name)]
    for c in owned:
        tag_card(c)
    singles = [c for c in (owned if owned_only else db.cards) if c.legal and c.can_be_commander()]
    partners = [c for c in singles if _is_plain_partner(c)]
    targets = TARGETS[bracket]
    rows = []
    meta = cedh_meta.load() if bracket >= 4 else {}

    def evaluate(entries, what):
        for i, cmds in enumerate(entries):
            if i % 25 == 0:
                log(f"Evaluando {what}: {i} de {len(entries)}")
            _eval(cmds)

    def _eval(cmds):
        ident = frozenset().union(*(c.color_identity for c in cmds))
        names = {c.name for c in cmds}
        pool = [c for c in owned if c.color_identity <= ident and c.name not in names and not c.is_land]
        if len(pool) < 60:
            return
        profile = commander_profile(*cmds)
        picks = sorted((engine.score(c, profile) for c in pool), key=lambda p: -p.score)
        top = picks[:62]
        head = picks[:250]
        cov = [min(1.0, sum(1 for p in head if r in roles_of(p.card) and p.score >= 7.5) / t) for r, t in targets.items() if t > 0]
        rows.append({
            "cmds": cmds,
            "name": " + ".join(c.name for c in cmds),
            "commanders": [{"name": c.name, "image": c.image} for c in cmds],
            "image": cmds[0].image, "identity": "".join(sorted(ident)),
            "owned": all(col.owns(c.name) for c in cmds),
            "m": {
                "quality": sum(p.score for p in top) / len(top),
                "coverage": sum(cov) / len(cov),
                "on_plan": sum(1 for p in top if p.synergy > 0),
                "cmd": max(engine.score(c, profile).score for c in cmds),
                "fast": sum(1 for p in head if is_fast_mana(p.card)),
                "tutors": sum(1 for p in head if "tutor" in p.card.tags["roles"]),
                "combo": 0.0,
                "meta": (meta.get(frozenset(normalize(c.name) for c in cmds)) or {}).get("strength", 0.0),
            },
            "meta": meta.get(frozenset(normalize(c.name) for c in cmds)),
            "pool": len(pool),
            "themes": [label(t) for t in profile["themes"]] + [f"tribal {t}" for t in profile["typal"]],
            "key_cards": [{"name": p.card.name, "image": p.card.image, "underdog": p.underdog} for p in top[:6]],
            "weak_roles": [r for r, t in targets.items() if t and sum(1 for p in head if r in roles_of(p.card) and p.score >= 7.5) < t * 0.6],
            "combos": [], "_top": [p.card.name for p in picks[:590]],
        })

    evaluate([(c,) for c in singles], "comandantes")
    # partner pairs: only among the most promising partners, to keep it fast
    best_partners = [r["cmds"][0] for r in sorted(rows, key=lambda r: -r["m"]["quality"]) if r["cmds"][0] in partners][:10]
    pairs = {(a.name, b.name): (a, b) for a, b in combinations(best_partners, 2)}
    by_key = {normalize(c.name): c for c in singles}
    for key in meta:  # partner pairs that actually win cEDH tournaments, if you own both
        if len(key) == 2 and all(k in by_key for k in key):
            a, b = sorted(key)
            pairs[(by_key[a].name, by_key[b].name)] = (by_key[a], by_key[b])
    evaluate(list(pairs.values()), "parejas de partners")

    w_main = WEIGHTS[bracket]
    w_raw = {k: v for k, v in w_main.items() if k != "meta"}  # "underdog" score: only what your collection can do
    tot = sum(w_raw.values())
    w_raw = {k: v / tot for k, v in w_raw.items()}

    def rescore():
        for k in w_main:
            vals = sorted(r["m"][k] for r in rows)
            n = max(1, len(vals) - 1)
            for r in rows:
                r.setdefault("pct", {})[k] = r["m"][k] if k == "meta" else ((vals.index(r["m"][k])) / n if len(vals) > 1 else 1.0)
        for r in rows:
            r["score"] = round(100 * sum(w_main[k] * r["pct"][k] for k in w_main), 1)
            r["raw_score"] = round(100 * sum(w_raw[k] * r["pct"][k] for k in w_raw), 1)

    def is_underdog(r) -> bool:
        if bracket >= 5:
            return r["m"]["meta"] < 0.3
        return all((c.edhrec_rank or 99999) > 2000 for c in r["cmds"])

    def enrich(cands):
        for i, r in enumerate(cands):
            if r.get("_combos_done"):
                continue
            log(f"Buscando combos: {r['name']} ({i + 1} de {len(cands)})")
            try:
                found = with_sinks(find_combos(r["_top"], [c.name for c in r["cmds"]])["included"], r["cmds"])
            except Exception:
                return
            wins = sorted((c for c in found if c.wins or c.infinite), key=lambda c: (not c.wins, c.size, c.mana_value_needed))
            if bracket == 3:
                wins = [c for c in wins if c.size >= 3]
            r["combos"] = [{"cards": list(c.cards), "mana": c.mana_value_needed, "wins": c.wins} for c in wins[:3]]
            r["m"]["combo"] = sum(1.0 / (c.size + c.mana_value_needed / 4) for c in wins[:5])
            r["_combos_done"] = True

    def pick(key, filt, max_pairs=4):
        # each commander appears once (alone or with its best partner), few partner pairs
        seen, out, npairs = set(), [], 0
        for r in sorted((r for r in rows if filt(r)), key=lambda r: -r[key]):
            names = [c.name for c in r["cmds"]]
            if any(n in seen for n in names) or (len(names) > 1 and npairs >= max_pairs):
                continue
            seen.update(names)
            npairs += len(names) > 1
            out.append(r)
            if len(out) >= limit:
                break
        return out

    rescore()
    half = max(1, combos_for // 2)
    enrich(pick("score", lambda r: True)[:half] + pick("raw_score", is_underdog)[:half])
    rescore()
    proven = pick("score", lambda r: not is_underdog(r))
    under = pick("raw_score", is_underdog)

    def clean(lst, key):
        res = []
        for r in lst:
            d = {k: v for k, v in r.items() if k not in ("_top", "cmds", "pct", "m", "_combos_done")}
            m = r["m"]
            d.update({"score": r[key], "quality": round(m["quality"], 2), "coverage": round(100 * m["coverage"]), "on_plan": m["on_plan"],
                      "fast_mana": m["fast"], "tutors": m["tutors"], "underdog": is_underdog(r)})
            d["tier"] = next(t for lim, t in TIERS if d["score"] >= lim)
            res.append(d)
        return res

    return {"proven": clean(proven, "score"), "underdogs": clean(under, "raw_score"), "bracket": bracket,
            "meta_available": bool(meta)}

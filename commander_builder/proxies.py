"""Proxy planner: how many copies of each good card you own vs. how many your decks use.

"Good" = a staple (Game Changer or EDHREC rank <= STAPLE_RANK) or a card several of your decks share.
Missing copies = the most copies any set of your decks needs at once (sum over decks) minus what you own,
optionally raised to a minimum number of copies for every staple (to have them ready for new decks)."""
from __future__ import annotations

from collections import Counter

from .carddb import CardDB

STAPLE_RANK = 1000

# Lucas' table (7/12/2026): only the original dual lands may be proxies; everything else has to be real
ORIGINAL_DUALS = {"Underground Sea", "Volcanic Island", "Tropical Island", "Scrubland", "Badlands", "Bayou", "Plateau",
                  "Savannah", "Taiga", "Tundra"}
POLICIES = {"duals": "Solo las duals originales", "all": "Cualquier carta"}
DEFAULT_POLICY = "duals"


def proxy_ok(name: str, policy: str = DEFAULT_POLICY) -> bool:
    """May this card be a proxy at your table?"""
    return policy == "all" or name in ORIGINAL_DUALS


def is_staple(card) -> bool:
    return bool(card.game_changer) or (card.edhrec_rank or 10 ** 6) <= STAPLE_RANK


def proxy_report(db: CardDB, owned: Counter, decks: list[dict], min_staple: int = 0, policy: str = DEFAULT_POLICY) -> dict:
    """decks: [{"name", "cards": Counter}]. Returns rows sorted with the most-needed first, and a print list."""
    used: dict[str, list[tuple[str, int]]] = {}
    for d in decks:
        for raw, q in d["cards"].items():
            c = db.get(raw)
            if c is None or "Basic" in c.type_line:
                continue
            used.setdefault(c.name, []).append((d["name"], int(q)))
    names = set(used) | {n for n in owned if (c := db.get(n)) and is_staple(c)}
    rows = []
    for n in names:
        c = db.get(n)
        if c is None or "Basic" in c.type_line:
            continue
        staple = is_staple(c)
        in_decks = used.get(n, [])
        need = sum(q for _, q in in_decks)
        have = int(owned.get(n, 0))
        if not staple and len(in_decks) < 2 and need <= have:
            continue  # one deck plays it and your copy covers it: nothing to print
        want = max(need, min_staple if staple else 0)
        rows.append({"name": n, "owned": have, "decks": [d for d, _ in in_decks], "in_decks": need,
                     "missing": max(0, want - have), "staple": staple, "game_changer": bool(c.game_changer),
                     "rank": c.edhrec_rank, "proxy_ok": proxy_ok(n, policy)})
    rows.sort(key=lambda r: (-r["missing"], -r["in_decks"], r["rank"] or 10 ** 6, r["name"]))
    missing = [r for r in rows if r["missing"]]
    printable = [r for r in missing if r["proxy_ok"]]
    to_get = [r for r in missing if not r["proxy_ok"]]
    return {"rows": rows, "decks": [d["name"] for d in decks], "policy": policy, "policy_label": POLICIES.get(policy, policy),
            "print_list": "\n".join(f"{r['missing']} {r['name']}" for r in printable),
            "total_missing": sum(r["missing"] for r in printable),
            "buy_list": "\n".join(f"{r['missing']} {r['name']}" for r in to_get),
            "total_buy": sum(r["missing"] for r in to_get)}

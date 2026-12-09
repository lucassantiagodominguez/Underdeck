"""Proxy planner: how many copies of each good card you own vs. how many your decks use.

"Good" = a staple (Game Changer or EDHREC rank <= STAPLE_RANK) or a card several of your decks share.
Missing copies = the most copies any set of your decks needs at once (sum over decks) minus what you own,
optionally raised to a minimum number of copies for every staple (to have them ready for new decks)."""
from __future__ import annotations

from collections import Counter

from .carddb import CardDB

STAPLE_RANK = 1000

# Lucas' table: the original dual lands may always be proxies (7/12/2026), and so may any card you own at least one real
# copy of, to share it between your decks (9/12/2026). A card you don't own at all has to be bought.
ORIGINAL_DUALS = {"Underground Sea", "Volcanic Island", "Tropical Island", "Scrubland", "Badlands", "Bayou", "Plateau",
                  "Savannah", "Taiga", "Tundra"}
POLICIES = {"owned": "Las duals originales y cualquier carta de la que tengas una copia real",
            "duals": "Solo las duals originales", "all": "Cualquier carta"}
DEFAULT_POLICY = "owned"


def proxy_ok(name: str, policy: str = DEFAULT_POLICY, owned: int = 0) -> bool:
    """May this card be a proxy at your table? (owned = real copies you have)"""
    return policy == "all" or name in ORIGINAL_DUALS or (policy == "owned" and owned > 0)


def with_proxies(col, policy: str = DEFAULT_POLICY):
    """Your collection plus the cards your table lets you proxy without owning them (the original duals), for building
    and analysing. Returns (collection, names that are proxies). Cards you own are already there: their extra copies are
    proxies too, which the build marks when another deck of yours uses the real one."""
    from .collection import Collection
    if col is None:
        return col, set()
    extra = {n for n in ORIGINAL_DUALS if not col.qty.get(n)}
    extra = {n for n in extra if col.db.get(n)}
    if not extra:
        return col, set()
    out = Collection(col.db)
    out.qty = col.qty.copy()
    for n in extra:
        out.qty[n] = 1
    return out, extra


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
                     "rank": c.edhrec_rank, "proxy_ok": proxy_ok(n, policy, have)})
    rows.sort(key=lambda r: (-r["missing"], -r["in_decks"], r["rank"] or 10 ** 6, r["name"]))
    missing = [r for r in rows if r["missing"]]
    printable = [r for r in missing if r["proxy_ok"]]
    to_get = [r for r in missing if not r["proxy_ok"]]
    # per deck: the cards of that deck that some deck of yours has to play as a proxy (the duals you don't own, and the
    # cards whose real copies are already in other decks), so a single deck can be printed on its own
    by_deck = {d["name"]: [] for d in decks}
    for r in printable:
        for d in dict.fromkeys(r["decks"]):
            by_deck[d].append(r["name"])
    return {"rows": rows, "decks": [d["name"] for d in decks], "by_deck": {d: sorted(v) for d, v in by_deck.items()}, "policy": policy, "policy_label": POLICIES.get(policy, policy),
            "print_list": "\n".join(f"{r['missing']} {r['name']}" for r in printable),
            "total_missing": sum(r["missing"] for r in printable),
            "buy_list": "\n".join(f"{r['missing']} {r['name']}" for r in to_get),
            "total_buy": sum(r["missing"] for r in to_get)}

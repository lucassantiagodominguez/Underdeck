"""Saved card tags. Reading every card's text with the rules takes ~25 s for the whole Scryfall base (more in the
browser), so the result is saved once and reused while the rules (roles.py) and the card base stay the same."""
from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path

from . import roles

_HERE = Path(__file__).parent


def key(cards) -> str:
    h = hashlib.sha1()
    for f in ("roles.py", "carddb.py", "bracket.py", "tagcache.py"):
        p = _HERE / f
        if p.exists():
            h.update(p.read_bytes())
    for c in cards:  # a new Scryfall download (errata, new cards, EDHREC ranks) means new tags
        h.update(f"{c.name}|{c.oracle_text}|{c.edhrec_rank}|{c.type_line}|{c.power}\n".encode())
    return h.hexdigest()[:16]


def dump(cards) -> dict:
    out = {}
    seen = {}
    for c in cards:
        seen[c.name] = seen.get(c.name, 0) + 1
    for c in cards:
        if seen[c.name] > 1:
            continue  # two different cards with one name: let each be read on its own
        t = roles.tag_card(c).tags
        n = t["narrow"]
        out[c.name] = [sorted(t["roles"]), {k: [v["enabler"], v["payoff"]] + ([1] if v.get("type_only") else [])
                                         for k, v in t["themes"].items()},
                       t["power"], sorted(t["types"]), sorted(n["needs"]), sorted(n["roles"]), n["power"]]
    return {"key": key(cards), "tags": out}


def _theme(v) -> dict:
    d = {"enabler": v[0], "payoff": v[1]}
    if len(v) > 2 and v[2]:
        d["type_only"] = True  # enabler only by type line (weighs less in synergy)
    return d


def apply(cards, data: dict) -> int:
    """Fills card.tags from saved data. Returns how many cards it filled (0 if the data is from other rules/cards)."""
    if not data or data.get("key") != key(cards):
        return 0
    tags, n = data["tags"], 0
    for c in cards:
        t = tags.get(c.name)
        if t is None or c.tags:
            continue
        r, th, pw, ty, needs, nroles, npw = t
        c.tags = {"roles": set(r), "themes": {k: _theme(v) for k, v in th.items()},
                  "power": pw, "types": set(ty), "narrow": {"needs": set(needs), "roles": set(nroles), "power": npw}}
        n += 1
    return n


def save(cards, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=6) as f:
        json.dump(dump(cards), f, separators=(",", ":"))
    tmp.replace(path)


def load(cards, path: Path) -> int:
    try:
        with gzip.open(path, "rt", encoding="utf-8") as f:
            return apply(cards, json.load(f))
    except (OSError, ValueError, KeyError, TypeError):
        return 0

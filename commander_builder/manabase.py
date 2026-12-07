"""Colour sources: does the mana base cast the deck's spells on time?

Guide numbers adapted from Frank Karsten's "how many sources" tables to a 99-card Commander deck: how many sources of a
colour you want so a card with that many pips of it is castable on curve most of the time. One greedy card doesn't
set the bar for the whole deck (the second most demanding card does), but the commander always counts: you cast it
every game. Lands count fully (fetches for the colours they can actually find), basics by copies, and cheap rocks and
dorks that make the colour count half (they die and come down a turn later).
"""
from __future__ import annotations

import re
from collections import Counter

COLOR_NAME = {"W": "blanco", "U": "azul", "B": "negro", "R": "rojo", "G": "verde"}
BASIC_FOR = {"W": "Plains", "U": "Island", "B": "Swamp", "R": "Mountain", "G": "Forest"}
PIP_RE = re.compile(r"\{([WUBRG])\}")


def need_for(pips: int, mv: float) -> int:
    """Sources of one colour a card with `pips` pips of it and mana value `mv` wants (99 cards)."""
    if pips <= 0:
        return 0
    if pips == 1:
        return 16 if mv <= 2 else 14 if mv <= 4 else 12
    if pips == 2:
        return 22 if mv <= 3 else 19 if mv <= 5 else 17
    return 26 if mv <= 4 else 22


def color_needs(spells, commanders, identity) -> dict[str, dict]:
    """{colour: {"need": n, "card": the card that sets it}} for the colours of the identity."""
    out = {}
    for col in sorted(identity):
        reqs = []
        for c in spells:
            if c.is_land:
                continue
            n = len([p for p in PIP_RE.findall(c.mana_cost or "") if p == col])
            if n:
                reqs.append((need_for(n, c.cmc), c.name))
        reqs.sort(reverse=True)
        need, card = (reqs[1] if len(reqs) >= 2 else reqs[0]) if reqs else (0, "")
        for c in commanders:
            n = len([p for p in PIP_RE.findall(c.mana_cost or "") if p == col])
            if n and need_for(n, c.cmc) > need:
                need, card = need_for(n, c.cmc), c.name
        out[col] = {"need": need, "card": card}
    return out


def color_sources(cards, basics: Counter, identity) -> dict[str, float]:
    """Sources of each colour: lands, basics, fetches that find it, and half for cheap rocks/dorks."""
    from .engine import fetch_types, free_colors
    colors = set(identity)
    lands = [c for c in cards if c.is_land]
    typed = set()  # colours a fetch can find through a basic or a typed land in the deck
    for col, b in BASIC_FOR.items():
        if basics.get(b) or any(b in c.type_line for c in lands):
            typed.add(col)
    out = {col: 0.0 for col in colors}
    for c in lands:
        ft = fetch_types(c)
        made = (ft & typed) if ft is not None else free_colors(c)
        for col in colors & made:
            out[col] += 1
    for name, n in basics.items():
        for col, b in BASIC_FOR.items():
            if b in name and col in colors:
                out[col] += n
    for c in cards:
        if c.is_land or c.cmc > 2 or not re.search(r"\{t\}[^.\n]*: add", c.text or ""):
            continue
        for col in colors & free_colors(c):
            out[col] += 0.5
    return out


def check(cards, commanders, basics: Counter, identity) -> list[dict]:
    """Per colour: sources it has, sources it wants, and the card that wants them."""
    if len(identity) <= 1:
        return []  # every land makes the one colour (or none): nothing to balance
    needs = color_needs(cards, commanders, identity)
    have = color_sources(cards, basics, identity)
    return [{"color": col, "name": COLOR_NAME[col], "have": round(have[col], 1), "need": needs[col]["need"],
             "card": needs[col]["card"], "short": have[col] < needs[col]["need"] - 1}
            for col in sorted(identity) if col in COLOR_NAME]


def rebalance_basics(cards, commanders, basics: Counter, identity, log=None) -> int:
    """Move basics from colours with room to spare to colours short of sources. Returns how many moved."""
    moved = 0
    for _ in range(60):
        rows = {r["color"]: r for r in check(cards, commanders, basics, identity)}
        short = [r for r in rows.values() if r["have"] < r["need"] - 1]
        if not short:
            break
        worst = max(short, key=lambda r: r["need"] - r["have"])
        donors = [r for r in rows.values() if r["color"] != worst["color"] and basics.get(BASIC_FOR[r["color"]], 0) > 0
                  and r["have"] - 1 >= r["need"]]
        if not donors:
            break
        d = max(donors, key=lambda r: r["have"] - r["need"])
        basics[BASIC_FOR[d["color"]]] -= 1
        basics[BASIC_FOR[worst["color"]]] += 1
        moved += 1
    return moved


def notes(rows: list[dict]) -> list[str]:
    return [f"Pocas fuentes de {r['name']}: {r['have']:g}, conviene ~{r['need']} para castear a tiempo {r['card']}."
            for r in rows if r["short"]]

"""Read a public Deckbox set straight from its link (no login needed).

Deckbox only allows CSV export when logged in, so we read the public HTML pages
(30 cards per page) and cache the result as a CSV next to the app's data.
"""
from __future__ import annotations

import csv
import html
import re
import time
from collections import Counter
from pathlib import Path

from .carddb import CACHE_DIR, WEB, http_get

SET_RE = re.compile(r"deckbox\.org/sets/(\d+)")
ROW_RE = re.compile(r'<tr class="[^"]*" id="(\d+)">(.*?)</tr>', re.S)
NAME_RE = re.compile(r"href='https://deckbox.org/mtg/[^']*'[^>]*>([^<]+)</a>")
COUNT_RE = re.compile(r"inventory_count[^>]*>(\d+)<")


def set_id(url_or_id: str) -> str:
    s = url_or_id.strip()
    if s.isdigit():
        return s
    m = SET_RE.search(s)
    if not m:
        raise ValueError("Ese link no parece de un set de Deckbox (tiene que ser deckbox.org/sets/NÚMERO).")
    return m.group(1)


def cache_path(sid: str) -> Path:
    return CACHE_DIR / f"deckbox_{sid}.csv"


def _page(sid: str, p: int) -> str:
    return http_get(f"https://deckbox.org/sets/{sid}?s=n&o=a&p={p}", headers={"Accept": "text/html"}, timeout=60).decode("utf-8", "replace")


def fetch(url_or_id: str, progress=None, delay: float = 0.6) -> Counter:
    """Download every page of a public set. progress(done, total) is called after each page."""
    sid = set_id(url_or_id)
    first = _page(sid, 1)
    if "accounts/login" in first and "total_card_count" not in first:
        raise ValueError("Ese set de Deckbox es privado. Hacelo público en Deckbox o exportá el CSV.")
    pages = max([int(x) for x in re.findall(r"[?&;]p=(\d+)", first)] + [1])
    out: Counter = Counter()
    for p in range(1, pages + 1):
        page = first if p == 1 else _page(sid, p)
        for _, body in ROW_RE.findall(page):
            n, c = NAME_RE.search(body), COUNT_RE.search(body)
            if n and c:
                out[html.unescape(n.group(1)).strip()] += int(c.group(1))
        if progress:
            progress(p, pages)
        if p < pages and not WEB:  # on the web each page already goes through a slower relay
            time.sleep(delay)  # be gentle with Deckbox
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with open(cache_path(sid), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Count", "Name"])
        w.writerows([[q, n] for n, q in sorted(out.items())])
    return out


def cached(url_or_id: str) -> Counter | None:
    p = cache_path(set_id(url_or_id))
    if not p.exists():
        return None
    from .collection import parse_csv
    return parse_csv(p.read_text(encoding="utf-8"))

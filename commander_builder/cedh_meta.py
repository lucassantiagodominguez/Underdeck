"""Real cEDH tournament results from EDHTop16 (last 6 months), used to rank commanders for Bracket 5."""
from __future__ import annotations

import json
import math
import re
import time

from .carddb import CACHE_DIR, http_get, normalize

NODE_RE = re.compile(r'"name":"([^"]+)","colorId":"[A-Z]*","breakdownUrl":"[^"]*","stats":\{"conversionRate":([0-9.e-]+),"topCuts":(\d+),"count":(\d+)')
CACHE = CACHE_DIR / "edhtop16.json"


def _fetch() -> list[dict]:
    rows = {}
    for sort in ("POPULARITY", "TOP_CUTS", "CONVERSION"):
        html = http_get(f"https://edhtop16.com/?sortBy={sort}&timePeriod=SIX_MONTHS", headers={"Accept": "text/html"}).decode("utf-8", "replace")
        for name, conv, top, count in NODE_RE.findall(html):
            name = name.replace("\\u002F", "/")
            rows[name] = {"name": name, "conversion": float(conv), "top_cuts": int(top), "entries": int(count)}
    return list(rows.values())


def load(max_age_days: int = 7) -> dict[frozenset, dict]:
    """{frozenset(commander keys): stats with a 0-1 'strength'}. Empty dict if offline and no cache."""
    data = None
    if CACHE.exists() and time.time() - CACHE.stat().st_mtime < max_age_days * 86400:
        data = json.loads(CACHE.read_text())
    if data is None:
        try:
            data = _fetch()
            CACHE.parent.mkdir(parents=True, exist_ok=True)
            CACHE.write_text(json.dumps(data))
        except Exception:
            data = json.loads(CACHE.read_text()) if CACHE.exists() else []
    out = {}
    best = max((math.log1p(r["top_cuts"]) for r in data), default=1) or 1
    for r in data:
        # shrink conversion toward the field average for small samples, then mix with how often it top-cuts
        conv = (r["top_cuts"] + 0.18 * 20) / (r["entries"] + 20)
        r["strength"] = round(0.5 * min(1.0, conv / 0.3) + 0.5 * math.log1p(r["top_cuts"]) / best, 3)
        out[frozenset(normalize(n.strip()) for n in r["name"].split("/"))] = r
    return out

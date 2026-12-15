"""What the decks of THIS commander play on EDHREC (Lucas 8/12: "primero buscar online y después completar con las
reglas"). Free public JSON, no key. Used as a first push towards the cards that define the commander's plan (River Song:
Field of Ruin, Tomb Trawler), then the rules fill the rest and keep finding underdogs.

Only EDHREC's *synergy* counts (how much more this commander plays a card than the average deck of its colors), not
plain inclusion: Sol Ring is in every list and says nothing about the plan."""
from __future__ import annotations

import json
import re
import unicodedata
import time

from .carddb import CACHE_DIR, WEB, http_get

VARIANT = {3: "upgraded", 4: "optimized", 5: "cedh"}
MIN_DECKS = 25  # a bracket page with fewer lists than this is noise: use the commander's main page


def slug(names: list[str]) -> str:
    """EDHREC's page name: lower case, no punctuation, partners joined in alphabetical order."""
    def one(n):
        n = unicodedata.normalize("NFKD", n.split(" // ")[0]).encode("ascii", "ignore").decode()  # Éowyn -> eowyn
        n = n.lower().replace("'", "").replace(",", "")
        return re.sub(r"[^a-z0-9]+", "-", n).strip("-")
    return "-".join(one(n) for n in sorted(names))


def _get(url: str) -> dict | None:
    try:
        if WEB:
            from js import XMLHttpRequest  # json.edhrec.com allows any page to read it: no relay needed
            xhr = XMLHttpRequest.new()
            xhr.open("GET", url, False)
            xhr.timeout = 20000
            xhr.send(None)
            if xhr.status != 200:
                return None
            return json.loads(str(xhr.responseText))
        return json.loads(http_get(url, headers={"User-Agent": "Mozilla/5.0 (Underdeck)"}, timeout=30))
    except Exception:
        return None


def _tags(d: dict) -> dict:
    """The page's themes (EDHREC tags: "mill", "clones", "myr"…) as the share of the commander's decks that use them."""
    links = ((d or {}).get("panels") or {}).get("taglinks") or []
    total = sum(t.get("count") or 0 for t in links)
    return {t["slug"]: round((t.get("count") or 0) / total, 3) for t in links if t.get("slug") and total}


def _parse(d: dict) -> tuple[dict, dict, int]:
    syn, rate = {}, {}
    jd = (d or {}).get("container", {}).get("json_dict", {})
    for cl in jd.get("cardlists") or []:
        for v in cl.get("cardviews") or []:
            n, pot = v.get("name"), v.get("potential_decks") or 0
            if not n or not pot:
                continue
            rate[n] = round(v.get("num_decks", 0) / pot, 3)
            if v.get("synergy") is not None:
                syn[n] = round(float(v["synergy"]), 3)
    decks = (jd.get("card") or {}).get("num_decks") or max((v.get("potential_decks") or 0 for cl in jd.get("cardlists") or []
                                                            for v in cl.get("cardviews") or []), default=0)
    return syn, rate, int(decks)


def commander_cards(names: list[str], bracket: int, max_age_days: int = 7) -> dict:
    """{"synergy": {card: -1..1}, "rates": {card: 0..1}, "decks": n, "confidence": 0..1}. Empty when offline/unknown.

    A commander with few lists gets a low confidence: a handful of odd decks shouldn't steer the build."""
    key = slug(names)
    cache = CACHE_DIR / "edhrec_cmd" / f"{key}_{bracket}.json"
    if not WEB and cache.exists() and time.time() - cache.stat().st_mtime < max_age_days * 86400:
        cached = json.loads(cache.read_text())
        if "tags" in cached:  # older caches have no themes: read the page again
            return cached
    out = {"synergy": {}, "rates": {}, "decks": 0, "confidence": 0.0, "tags": {}}
    base = f"https://json.edhrec.com/pages/commanders/{key}"
    for url in (f"{base}/{VARIANT.get(bracket, 'optimized')}.json", f"{base}.json"):
        page = _get(url)
        syn, rate, decks = _parse(page)
        if syn and (decks >= MIN_DECKS or url.endswith(f"{key}.json")):
            out = {"synergy": syn, "rates": rate, "decks": decks, "confidence": round(min(1.0, decks / 100), 2),
                   "tags": _tags(page)}
            break
    if out["synergy"] and not WEB:
        try:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(out))
        except OSError:
            pass
    elif not out["synergy"] and not WEB and cache.exists():
        return json.loads(cache.read_text())
    return out

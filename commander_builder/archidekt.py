"""Read public Archidekt collections, folders and decks from their links."""
from __future__ import annotations

import csv
import json
import re
import time
from collections import Counter

from .carddb import CACHE_DIR, http_get

API = "https://archidekt.com/api"


def _get(url: str) -> dict:
    return json.loads(http_get(url, timeout=60))


def kind(url: str) -> tuple[str, str]:
    """('collection'|'folder'|'deck', id) from any Archidekt link."""
    for k, pat in (("collection", r"archidekt\.com/collection/(?:v2/)?(\d+)"), ("folder", r"archidekt\.com/folders/(\d+)"),
                   ("deck", r"archidekt\.com/decks/(\d+)")):
        m = re.search(pat, url)
        if m:
            return k, m.group(1)
    raise ValueError("No reconozco ese link de Archidekt (colección, carpeta o mazo).")


# ---------------------------------------------------------------- collection
def cache_path(cid: str):
    return CACHE_DIR / f"archidekt_{cid}.csv"


def fetch_collection(url: str, progress=None, delay: float = 0.3) -> Counter:
    _, cid = kind(url)
    out: Counter = Counter()
    page, total_pages = 1, None
    while True:
        try:
            d = _get(f"{API}/collection/{cid}/?page={page}")
        except RuntimeError as e:
            raise ValueError("No pude leer esa colección de Archidekt. ¿Es pública?") from e
        if total_pages is None:
            total_pages = max(1, -(-d.get("count", 0) // max(1, len(d.get("results") or [1]))))
        for r in d.get("results", []):
            c = r.get("card") or {}
            name = (c.get("oracleCard") or {}).get("name") or c.get("name")
            if name:
                out[name] += int(r.get("quantity") or 1)
        if progress:
            progress(page, total_pages)
        if not d.get("next"):
            break
        page += 1
        time.sleep(delay)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with open(cache_path(cid), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Quantity", "Name"])
        w.writerows([[q, n] for n, q in sorted(out.items())])
    return out


def cached_collection(url: str) -> Counter | None:
    _, cid = kind(url)
    p = cache_path(cid)
    if not p.exists():
        return None
    from .collection import parse_csv
    return parse_csv(p.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- decks
def list_decks(url: str) -> list[dict]:
    """All decks in a folder and its subfolders."""
    k, fid = kind(url)
    if k == "deck":
        d = fetch_deck(url)
        return [{"id": fid, "name": d["name"], "folder": "", "image": "", "commanders": d["commanders"]}]
    if k != "folder":
        raise ValueError("Pasame el link de una carpeta (archidekt.com/folders/…) o de un mazo.")
    out, todo, seen = [], [(fid, "")], set()
    while todo:
        f, path = todo.pop(0)
        if f in seen:
            continue
        seen.add(f)
        d = _get(f"{API}/decks/folders/{f}/")
        here = path
        for dk in d.get("decks", []):
            if dk.get("deckFormat") not in (3, None):  # 3 = Commander
                continue
            out.append({"id": str(dk["id"]), "name": dk["name"], "folder": here, "image": dk.get("featured") or "",
                        "updated": dk.get("updatedAt", "")})
        todo += [(str(s["id"]), f"{here} / {s['name']}" if here else s["name"]) for s in d.get("subfolders", [])]
    return out


def fetch_deck(url_or_id: str) -> dict:
    did = url_or_id if str(url_or_id).isdigit() else kind(url_or_id)[1]
    d = _get(f"{API}/decks/{did}/")
    excluded = {c["name"] for c in d.get("categories", []) if not c.get("includedInDeck", True)}
    cards: Counter = Counter()
    commanders = []
    for c in d.get("cards", []):
        cats = set(c.get("categories") or [])
        if cats & excluded:
            continue
        name = ((c.get("card") or {}).get("oracleCard") or {}).get("name")
        if not name:
            continue
        cards[name] += int(c.get("quantity") or 1)
        if "Commander" in cats:
            commanders.append(name)
    order = commanders + [n for n in cards if n not in commanders]
    text = "\n".join(f"{cards[n]} {n}" for n in order)
    return {"id": str(did), "name": d.get("name", ""), "commanders": commanders, "bracket": d.get("edhBracket"), "cards": cards, "text": text,
            "url": f"https://archidekt.com/decks/{did}"}

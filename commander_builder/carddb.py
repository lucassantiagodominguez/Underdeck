"""Card database backed by Scryfall's "Oracle Cards" bulk file (one entry per card)."""
from __future__ import annotations

import gzip
import json
import os
import re
import time
import unicodedata
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

USER_AGENT = "underdeck/0.1"
CACHE_DIR = Path(os.environ.get("COMMANDER_BUILDER_CACHE", Path.home() / ".commander-builder"))
BULK_META = "https://api.scryfall.com/bulk-data/oracle-cards"
MAX_AGE_DAYS = 7


# Scryfall marks some non-cards as Commander-legal (sticker sheets, type "Stickers"); a deck card has a real card type
DECK_TYPES_RE = re.compile(r"\b(Artifact|Creature|Enchantment|Instant|Sorcery|Land|Planeswalker|Battle|Kindred|Tribal)\b")

WEB = __import__("sys").platform == "emscripten"  # running in the browser (Pyodide)


def http_get(url: str, data: bytes | None = None, headers: dict | None = None, timeout: int = 120) -> bytes:
    if WEB:
        return _web_get(url, data, headers)
    h = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h)
    last = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # network hiccup: back off and retry
            last = e
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"No se pudo descargar {url}: {last}")


# Free public CORS relays, used when you haven't set up your own Cloudflare bridge. Only GET, only public pages.
DEFAULT_BRIDGE = "https://underdeck-puente.lucassantiagodominguez.workers.dev"  # Lucas's Cloudflare Worker (free)
PUBLIC_RELAYS = ("https://api.allorigins.win/raw?url={}", "https://api.codetabs.com/v1/proxy?quest={}")
_relay_ok: list[str] = []  # the relay that worked last, tried first next time


def web_progress(msg: str):
    """Web version: show a status line on the page while the engine is busy."""
    try:
        from js import Object, postMessage
        from pyodide.ffi import to_js
        postMessage(to_js({"type": "progress", "msg": msg}, dict_converter=Object.fromEntries))
    except Exception:
        pass


def _web_get(url: str, data: bytes | None, headers: dict | None) -> bytes:
    """In the browser, sites like Deckbox and Archidekt don't let other pages read them: go through a relay.

    Your own Cloudflare bridge if you set one (fast, reliable), otherwise free public relays."""
    from urllib.parse import quote
    from js import XMLHttpRequest  # Pyodide: synchronous requests are allowed inside the web worker
    own = os.environ.get("UNDERDECK_PROXY", "").strip()
    bridges = [b for b in dict.fromkeys([own.rstrip("/"), DEFAULT_BRIDGE]) if b]
    relays = [b + "/?url={}" for b in bridges] + ([] if data else list(PUBLIC_RELAYS))
    relays = sorted(relays, key=lambda r: r not in _relay_ok)
    if not relays:
        raise RuntimeError("esto necesita el puente de Cloudflare")
    errors = []
    for i, relay in enumerate(relays * 2):  # public relays are flaky: give each one a second chance
        host = relay.split("/")[2]
        if i or not _relay_ok:
            web_progress(f"Conectando a través de {host}" + (f" (intento {i // len(relays) + 1})" if i >= len(relays) else "") + "…")
        try:
            xhr = XMLHttpRequest.new()
            xhr.open("POST" if data else "GET", relay.format(quote(url, safe="")), False)
            xhr.overrideMimeType("text/plain; charset=utf-8")
            xhr.timeout = 30000  # a stuck relay must fail, not hang the app forever
            for k, v in (headers or {}).items():
                if k.lower() in ("content-type",) and data:
                    xhr.setRequestHeader(k, v)
            xhr.send(data.decode() if data else None)
            text = str(xhr.responseText)
            if xhr.status >= 400 or xhr.status == 0 or not text.strip():
                raise RuntimeError(f"respondió {xhr.status}")
            if relay not in _relay_ok:
                _relay_ok[:] = [relay]
            return text.encode("utf-8")
        except Exception as e:  # relay down or rate-limited: try the next one
            errors.append(f"{relay.split('/')[2]}: {str(e)[:80]}")
    raise RuntimeError("no pude leer " + url + " (" + "; ".join(errors) + ")")


def normalize(name: str) -> str:
    """Key used to match names across Deckbox / Archidekt / Scryfall."""
    n = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return " ".join(n.lower().replace("’", "'").split())


@dataclass
class Card:
    name: str
    mana_cost: str
    cmc: float
    type_line: str
    oracle_text: str
    color_identity: frozenset
    keywords: tuple
    legal: bool
    game_changer: bool
    edhrec_rank: int | None
    produced_mana: tuple
    power: str | None = None
    toughness: str | None = None
    price_usd: float | None = None
    image: str = ""        # Scryfall "normal" image (front face)
    image_back: str = ""   # back face for double-faced cards
    scryfall_uri: str = ""
    tags: dict = field(default_factory=dict)  # filled by roles.tag_card

    @property
    def is_land(self) -> bool:
        return "Land" in self.type_line.split("//")[0]

    @property
    def is_creature(self) -> bool:
        return "Creature" in self.type_line

    def can_be_commander(self) -> bool:
        front = self.type_line.split("//")[0]
        return ("Legendary" in front and ("Creature" in front or "Spacecraft" in front)) or \
            "can be your commander" in self.oracle_text

    @property
    def text(self) -> str:
        return self.oracle_text.lower()


def _card_from_json(d: dict) -> Card:
    faces = d.get("card_faces") or []
    text = d.get("oracle_text") or "\n//\n".join(f.get("oracle_text", "") for f in faces)
    mana = d.get("mana_cost") or (faces[0].get("mana_cost", "") if faces else "")
    price = (d.get("prices") or {}).get("usd")
    return Card(
        name=d["name"],
        mana_cost=mana,
        cmc=float(d.get("cmc") or 0),
        type_line=d.get("type_line", ""),
        oracle_text=text,
        color_identity=frozenset(d.get("color_identity", [])),
        keywords=tuple(d.get("keywords", [])),
        legal=(d.get("legalities") or {}).get("commander") == "legal" and bool(DECK_TYPES_RE.search(d.get("type_line", ""))),
        game_changer=bool(d.get("game_changer")),
        edhrec_rank=d.get("edhrec_rank"),
        produced_mana=tuple(d.get("produced_mana") or ()),
        power=d.get("power") or (faces[0].get("power") if faces else None),
        toughness=d.get("toughness") or (faces[0].get("toughness") if faces else None),
        price_usd=float(price) if price else None,
        image=_img(d, faces, 0),
        image_back=_img(d, faces, 1) if faces and not d.get("image_uris") else "",
        scryfall_uri=(d.get("scryfall_uri") or "").split("?")[0],
    )


def _img(d: dict, faces: list, i: int) -> str:
    uris = d.get("image_uris") if i == 0 else None
    if not uris and len(faces) > i:
        uris = faces[i].get("image_uris")
    return (uris or {}).get("normal", "")


# every creature type seen in the card pool (filled when the database loads; used to read commanders)
CREATURE_TYPES: set[str] = set()
NOT_CREATURE_TYPES = {"Equipment", "Food", "Time", "Saga", "Eye", "Vehicle", "Treasure", "Clue", "Aura", "Shrine", "Gate",
                      "Blood", "Map", "Powerstone", "Incubator", "Lord", "Card", "Token", "Attraction", "Contraption",
                      "The", "Background", "Wolverine"}


class CardDB:
    def __init__(self, cards: list[Card]):
        self.cards = cards
        for c in cards:
            front = c.type_line.split("//")[0]
            if "Creature" in front and "—" in front:
                CREATURE_TYPES.update(front.split("—", 1)[1].split())
        CREATURE_TYPES.difference_update(NOT_CREATURE_TYPES)
        self.by_key: dict[str, Card] = {}
        for c in cards:  # exact names first… and, when two objects share a name (a Scryfall "Theme card" called Savage
            k = normalize(c.name)  # Lands, Inferno, Blink…), the one legal in Commander wins
            old = self.by_key.get(k)
            if old is None or (not old.legal and c.legal) or (old.type_line == "Card" and c.type_line != "Card"):
                self.by_key[k] = c
        for c in cards:  # …then face names ("Fable of the Mirror-Breaker"), never stealing a real card's name
            if "//" in c.name:
                for part in c.name.split("//"):
                    self.by_key.setdefault(normalize(part), c)

    def get(self, name: str) -> Card | None:
        return self.by_key.get(normalize(name))

    @classmethod
    def load(cls, path: Path | None = None, refresh: bool = False, log=print) -> "CardDB":
        path = path or ensure_bulk(refresh=refresh, log=log)
        cards = []
        opener = gzip.open if str(path).endswith(".gz") else open
        with opener(path, "rt", encoding="utf-8") as f:
            for line in f:
                line = line.strip().rstrip(",")
                if not line.startswith("{"):
                    continue
                d = json.loads(line)
                if d.get("layout") in ("token", "double_faced_token", "emblem", "art_series", "vanguard", "scheme", "planar"):
                    continue
                if d.get("set_type") == "alchemy" or d["name"].startswith("A-"):
                    continue
                cards.append(_card_from_json(d))
        return cls(cards)


def ensure_bulk(refresh: bool = False, log=print) -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    target = CACHE_DIR / "oracle-cards.jsonl.gz"
    fresh = target.exists() and (time.time() - target.stat().st_mtime) < MAX_AGE_DAYS * 86400
    if fresh and not refresh:
        return target
    try:
        meta = json.loads(http_get(BULK_META))
        url = meta.get("jsonl_download_uri") or meta.get("download_uri")
        log("Descargando base de cartas de Scryfall…")
        tmp = target.with_suffix(".tmp")
        tmp.write_bytes(http_get(url, timeout=600))
        tmp.replace(target)
    except Exception as e:
        if target.exists():
            log(f"No se pudo actualizar Scryfall ({e}); uso la copia local.")
        else:
            raise
    return target

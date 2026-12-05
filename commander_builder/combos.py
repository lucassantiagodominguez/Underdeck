"""Combo detection via Commander Spellbook (finds every known combo, not just popular ones)."""
from __future__ import annotations

import json
from dataclasses import dataclass

from .carddb import http_get

API = "https://backend.commanderspellbook.com"
MAX_CARDS = 600  # API limit per request
ZONES = {"H": "mano", "B": "campo", "G": "cementerio", "E": "exilio", "L": "biblioteca", "C": "zona de mando"}


@dataclass
class Combo:
    id: str
    cards: tuple[str, ...]
    produces: tuple[str, ...]
    mana_value_needed: int
    bracket_tag: str
    description: str
    missing: tuple[str, ...] = ()
    mana_needed: str = ""
    prerequisites: str = ""
    zones: dict | None = None  # card -> where it must be (hand, battlefield, graveyard…)
    requires: tuple[str, ...] = ()
    group: str = ""  # how it's listed: "Comandante + 1 carta", "2 cartas", "3 cartas"…  # generic extra pieces ("a creature with persist") on top of the named cards

    @property
    def size(self) -> int:
        return len(self.cards) + len(self.requires)  # "Melira + Goblin Bombardment + a persist creature" is 3 cards

    @property
    def wins(self) -> bool:
        p = " ".join(self.produces).lower()
        return any(k in p for k in ("win the game", "loses the game", "lose the game", "infinite damage", "infinite lifeloss",
                                    "infinite life loss", "infinite combat", "infinite turns", "infinite mill",
                                    "infinite creature tokens with haste", "infinitely large creatures you control"))

    @property
    def infinite(self) -> bool:
        return any("infinite" in p.lower() for p in self.produces) or self.wins

    def short(self) -> str:
        return " + ".join(self.cards) + " → " + ", ".join(self.produces[:3])


def _parse(v: dict, owned: set[str] | None = None) -> Combo:
    cards = tuple(u["card"]["name"] for u in v.get("uses", []))
    missing = tuple(c for c in cards if owned is not None and c not in owned)
    return Combo(
        id=v["id"],
        cards=cards,
        produces=tuple(p["feature"]["name"] for p in v.get("produces", [])),
        mana_value_needed=int(v.get("manaValueNeeded") or 0),
        bracket_tag=v.get("bracketTag") or "",
        description=v.get("description", ""),
        missing=missing,
        mana_needed=v.get("manaNeeded") or "",
        prerequisites="\n".join(x for x in (v.get("easyPrerequisites"), v.get("notablePrerequisites")) if x),
        requires=tuple(r["template"]["name"] for r in (v.get("requires") or []) if r.get("template")),
        zones={u["card"]["name"]: [ZONES.get(z, z) for z in u.get("zoneLocations", [])] for u in v.get("uses", [])},
    )


# offline copy of every Spellbook combo (the web version can't call the API): card name -> combos using it
OFFLINE: dict[str, list[dict]] | None = None


def load_offline(path) -> int:
    """Load a combos.json(.gz) made by tools/fetch_combos.py (one combo per line); find_combos then works offline.

    Kept compact for phones: names are interned, and the long texts stay as raw bytes until a combo is shown."""
    import gzip
    import sys
    global OFFLINE
    opener = gzip.open if str(path).endswith(".gz") else open
    idx: dict[str, list[tuple]] = {}
    n = 0
    I = sys.intern
    with opener(path, "rt", encoding="utf-8") as f:
        for line in f:
            line = line.strip().rstrip(",")
            if not line.startswith("{"):
                continue
            r = json.loads(line)
            if len(r["c"]) > 6:
                continue
            text = json.dumps([r.get("d") or "", r.get("m") or "", r.get("pre") or ""]).encode()  # bytes: half the memory of str
            row = (tuple(I(c) for c in r["c"]), tuple(tuple(I(z) for z in zs) for zs in r["z"]),
                   tuple(I(c) for c in r.get("cmd", ())), tuple(I(p) for p in r["p"]), int(r.get("mv") or 0),
                   I(r.get("b") or ""), str(r.get("id")), text,
                   tuple(I(t) for t in r.get("t", ())))
            for c in set(row[0]):
                idx.setdefault(c, []).append(row)
            n += 1
    OFFLINE = idx
    return n


SITE_COMBOS = "https://lucassantiagodominguez.github.io/Underdeck/data/combos.json.gz"  # rebuilt every week


def ensure_offline(log=print, max_age_days: int = 7) -> int:
    """Desktop: keep a local copy of every Spellbook combo (the API only checks 600 cards at a time).

    Downloads the compact file the web version publishes (~10 MB), refreshed weekly; returns how many combos loaded."""
    import time
    from .carddb import CACHE_DIR
    target = CACHE_DIR / "combos.json.gz"
    fresh = target.exists() and time.time() - target.stat().st_mtime < max_age_days * 86400
    if not fresh:
        try:
            data = http_get(SITE_COMBOS, headers={"Accept": "*/*"}, timeout=300)
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            tmp = target.with_suffix(".tmp")
            tmp.write_bytes(data)
            tmp.replace(target)
        except Exception as e:
            if not target.exists():
                log(f"No pude bajar la lista de combos ({e}); uso la API de Commander Spellbook.")
                return 0
    return load_offline(target)


def is_loaded() -> bool:
    return OFFLINE is not None


def _offline_combo(r: tuple, have: set[str]) -> Combo:
    cards, zones, _cmd, produces, mv, btag, cid, text, req = r
    d, m, pre = json.loads(text)
    return Combo(id=cid, cards=cards, produces=produces, mana_value_needed=mv, bracket_tag=btag, description=d,
                 missing=tuple(c for c in cards if c not in have), mana_needed=m, prerequisites=pre,
                 zones={n: [ZONES.get(z, z) for z in zs] for n, zs in zip(cards, zones)}, requires=req)


def _find_offline(cards: list[str], commanders: list[str]) -> dict[str, list[Combo]]:
    have = set(cards) | set(commanders)
    seen, included, almost = set(), [], []
    for n in have:
        for r in OFFLINE.get(n, ()):
            if r[6] in seen:
                continue
            seen.add(r[6])
            missing = [c for c in r[0] if c not in have]
            if not missing and any(c not in commanders for c in r[2]):
                continue  # needs one of its cards as the commander
            if not missing:
                included.append(r)
            elif len(missing) == 1 and len(r[0]) >= 2:
                almost.append(r)
    key = lambda r: (len(r[0]), r[4])
    return {"included": [_offline_combo(r, have) for r in sorted(included, key=key)],
            "almost": [_offline_combo(r, have) for r in sorted(almost, key=key)[:400]]}


def find_combos(cards: list[str], commanders: list[str]) -> dict[str, list[Combo]]:
    """Returns {"included": [...], "almost": [...]} for the given card list (≤600 cards)."""
    if OFFLINE is not None:
        return _find_offline(cards, commanders)
    cards = list(dict.fromkeys(cards))[:MAX_CARDS]
    body = json.dumps({"main": [{"card": c} for c in cards], "commanders": [{"card": c} for c in commanders]}).encode()
    data = json.loads(http_get(f"{API}/find-my-combos", data=body, headers={"Content-Type": "application/json"}))
    res = data.get("results", {})
    have = set(cards) | set(commanders)
    return {
        "included": [_parse(v, have) for v in res.get("included", [])],
        "almost": [_parse(v, have) for v in res.get("almostIncluded", [])],
    }


def estimate_bracket(cards: list[str], commanders: list[str]) -> dict:
    """Spellbook's own bracket estimate, plus per-card flags (game changer, MLD, extra turn)."""
    body = json.dumps({"main": [{"card": c} for c in cards[:MAX_CARDS]], "commanders": [{"card": c} for c in commanders]}).encode()
    data = json.loads(http_get(f"{API}/estimate-bracket", data=body, headers={"Content-Type": "application/json"}))
    flags = {}
    for c in data.get("cards", []):
        flags[c["card"]["name"]] = {"game_changer": c.get("gameChanger"), "mld": c.get("massLandDenial"), "extra_turn": c.get("extraTurn")}
    return {"tag": data.get("bracketTag"), "flags": flags, "combos": [_parse(x["combo"]) for x in data.get("combos", []) if "combo" in x]}


def with_sinks(found: list[Combo], cmds, deck_sinks=()) -> list[Combo]:
    """Commanders with an ability you can activate over and over (Thrasios, Tasigur): an infinite mana combo that can pay
    for it wins the game (Lucas). Also a card of the deck whose repeatable ability draws or deals damage (Faerie
    Mastermind, Walking Ballista): it becomes one more piece of that combo. deck_sinks go best first.
    Returns copies marked as winning; the shared combo index is left untouched."""
    from dataclasses import replace
    from .roles import mana_pays, mana_sink, winning_sink
    sinks = [(c, mana_sink(c), True) for c in cmds if c is not None]
    sinks += [(c, winning_sink(c), False) for c in deck_sinks if c is not None]
    sinks = [(c, need, cmd) for c, need, cmd in sinks if need is not None]
    if not sinks:
        return found
    out = []
    for k in found:
        if not k.wins:
            for c, need, cmd in sinks:
                if mana_pays(k.produces, need):
                    short = c.name.split(",")[0]
                    extra = {} if cmd or c.name in k.cards else {"cards": tuple(k.cards) + (c.name,)}
                    k = replace(k, produces=(f"Win the game with {short}'s ability (infinite mana)",) + tuple(k.produces), **extra)
                    break
        out.append(k)
    return out

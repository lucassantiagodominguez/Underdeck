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

    @property
    def size(self) -> int:
        return len(self.cards)

    @property
    def wins(self) -> bool:
        p = " ".join(self.produces).lower()
        return any(k in p for k in ("win the game", "infinite damage", "infinite lifeloss", "infinite life loss", "infinite combat", "infinite turns", "infinite mill"))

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
        zones={u["card"]["name"]: [ZONES.get(z, z) for z in u.get("zoneLocations", [])] for u in v.get("uses", [])},
    )


def find_combos(cards: list[str], commanders: list[str]) -> dict[str, list[Combo]]:
    """Returns {"included": [...], "almost": [...]} for the given card list (≤600 cards)."""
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

"""App state + JSON serialization used by the web UI."""
from __future__ import annotations

import json
import re
import threading
import uuid
from collections import Counter
from pathlib import Path

from . import archidekt, deckbox
from .carddb import CACHE_DIR, WEB, Card, CardDB
from .collection import Collection, load_file, parse_csv, parse_deck, parse_text
from .combos import Combo
from .engine import ROLE_LABEL, ROLE_ORDER, Engine, Pick, roles_of
from .report import analysis_report, build_report, group_of
from .roles import label

SETTINGS = CACHE_DIR / "settings.json"
FEATURES_ES = [
    (r"^Win the game$", "Ganás la partida"),
    (r"^Win the game with (.+)'s ability \(infinite mana\)$", r"Ganás con la habilidad de \1 (maná infinito)"),
    (r"^Infinite (.*)$", r"\1 infinito"),
    (r"^Near-infinite (.*)$", r"\1 casi infinito"),
    (r"^Arbitrarily large (.*)$", r"\1 arbitrariamente grande"),
    (r"^Exile your library$", "Exiliás tu biblioteca"),
]
WORDS_ES = {
    "colorless mana": "maná incoloro", "mana": "maná", "damage": "daño", "lifeloss": "pérdida de vida", "lifegain": "ganancia de vida",
    "death triggers": "triggers de muerte", "sacrifice triggers": "triggers de sacrificio", "creature ETB": "ETB de criaturas",
    "creature LTB": "LTB de criaturas", "draw": "robo", "card draw": "robo de cartas", "mill": "mill", "storm count": "storm",
    "tokens": "tokens", "combat phases": "fases de combate", "turns": "turnos", "magecraft triggers": "triggers de magecraft",
    "tapped tokens": "tokens tapeados", "creature tokens": "tokens de criatura", "untap": "enderezar", "scry": "scry",
}


def feature_es(f: str) -> str:
    """Translate Spellbook result names when we know all the words; otherwise keep the English original."""
    for pat, rep in FEATURES_ES:
        m = re.match(pat, f)
        if not m:
            continue
        if not m.groups():
            return rep
        thing = m.group(1)
        es = WORDS_ES.get(thing) or WORDS_ES.get(thing.lower())
        if es:
            return (m.expand(rep).replace(thing, es))[0].upper() + m.expand(rep).replace(thing, es)[1:]
        return f
    return f


def combo_summary(c) -> str:
    """One-line Spanish summary: which pieces, where they must be, what it achieves."""
    zones = c.zones or {}
    parts = []
    for n in c.cards:
        z = zones.get(n) or []
        parts.append(f"{n} ({' o '.join(z)})" if z else n)
    res = ", ".join(feature_es(x) for x in c.produces[:3])
    parts += [f"además: {r}" for r in getattr(c, "requires", ())]
    return f"Necesitás {', '.join(parts[:-1])} y {parts[-1]}. Resultado: {res}." if len(parts) > 1 else f"{parts[0]}. Resultado: {res}."


class AppState:
    def __init__(self):
        self.db: CardDB | None = None
        self.col: Collection | None = None
        self.loading = "Cargando base de cartas…"
        self.sources: list[dict] = []
        self.jobs: dict[str, dict] = {}
        self.lock = threading.Lock()
        self.extra: dict = {}
        try:
            saved = json.loads(SETTINGS.read_text())
            self.sources = saved.get("sources", [])
            self.extra = saved.get("extra", {})
        except Exception:
            self.sources = []
        if WEB and self.extra.get("proxy"):
            import os
            os.environ["UNDERDECK_PROXY"] = self.extra["proxy"]

    # ------------------------------------------------------------ setup
    def load_db(self):
        try:
            import os
            cards = os.environ.get("UNDERDECK_CARDS")  # the web version ships its own slim copy
            self.db = CardDB.load(Path(cards) if cards else None, log=lambda m: setattr(self, "loading", m))
            _DB["db"] = self.db
            # card tags saved from an earlier run (or shipped with the web): no need to read every card's text again
            from . import tagcache
            saved = Path(os.environ.get("UNDERDECK_TAGS") or CACHE_DIR / "tags.json.gz")
            if not tagcache.load(self.db.cards, saved) and not WEB:
                threading.Thread(target=tagcache.save, args=(self.db.cards, CACHE_DIR / "tags.json.gz"), daemon=True).start()
            self.loading = ""
            self.rebuild_collection()
            if not WEB:  # all combos locally, so builds search the whole collection (in the background)
                from . import combos
                threading.Thread(target=combos.ensure_offline, daemon=True).start()
        except Exception as e:
            self.loading = f"Error cargando Scryfall: {e}"

    def save(self):
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        SETTINGS.write_text(json.dumps({"sources": self.sources, "extra": self.extra}, ensure_ascii=False, indent=1))

    def rebuild_collection(self):
        if not self.db:
            return
        col = Collection(self.db)
        for s in self.sources:
            counts = self._source_counts(s)
            if counts:
                col.add(counts)
            s["cards"] = sum(counts.values()) if counts else 0
        self.col = col

    def _source_counts(self, s: dict) -> Counter | None:
        if s["type"] == "deckbox":
            return deckbox.cached(s["url"])
        if s["type"] == "archidekt":
            return archidekt.cached_collection(s["url"])
        p = Path(s["path"])
        if not p.exists():
            return None
        return load_file(p)  # decides CSV vs. plain list by content, not by the file name

    # ------------------------------------------------------------ jobs
    def start_job(self, fn) -> str:
        jid = uuid.uuid4().hex[:8]
        job = {"status": "running", "progress": "", "result": None, "error": None}
        self.jobs[jid] = job

        def report(m):
            job["progress"] = m
            if WEB:  # the page can't ask while the engine is busy: push the progress to it
                try:
                    from js import Object, postMessage
                    from pyodide.ffi import to_js
                    postMessage(to_js({"type": "progress", "msg": str(m)}, dict_converter=Object.fromEntries))
                except Exception:
                    pass

        def run():
            try:
                job["result"] = fn(report)
                job["status"] = "done"
            except Exception as e:
                job["error"] = str(e)
                job["status"] = "error"
        if WEB:
            run()  # no threads in the browser: the web worker already keeps the page responsive
        else:
            threading.Thread(target=run, daemon=True).start()
        return jid

    # ------------------------------------------------------------ actions
    def state(self) -> dict:
        col = self.col
        return {
            "loading": self.loading,
            "sources": self.sources,
            "distinct": len(col) if col else 0,
            "total": sum(col.qty.values()) if col else 0,
            "unknown": sorted(col.unknown)[:50] if col else [],
            "archidekt_folder": self.extra.get("archidekt_folder", ""),
            "lan_url": getattr(self, "lan_url", ""),
            "proxy": self.extra.get("proxy", ""),
            "proxy_policy": self.proxy_policy(),
            "data_date": _data_date(),
        }

    def add_deckbox(self, url: str) -> str:
        sid = deckbox.set_id(url)
        def job(log):
            counts = deckbox.fetch(url, progress=lambda d, t: log(f"Leyendo Deckbox: página {d} de {t}"))
            with self.lock:
                self.sources = [s for s in self.sources if not (s["type"] == "deckbox" and deckbox.set_id(s["url"]) == sid)]
                self.sources.append({"type": "deckbox", "url": url, "name": f"Deckbox #{sid}"})
                self.save()
                self.rebuild_collection()
            return {"cards": sum(counts.values())}
        return self.start_job(job)

    def add_link(self, url: str) -> str:
        if "archidekt.com" in url:
            return self.add_archidekt(url)
        return self.add_deckbox(url)

    def add_archidekt(self, url: str) -> str:
        k, cid = archidekt.kind(url)
        if k != "collection":
            raise ValueError("Ese link es de un mazo o carpeta. Para la colección usá el link de tu colección; los mazos se cargan en «Analizar un mazo».")
        def job(log):
            counts = archidekt.fetch_collection(url, progress=lambda d, t: log(f"Leyendo Archidekt: página {d} de {t}"))
            with self.lock:
                self.sources = [s for s in self.sources if not (s["type"] == "archidekt" and archidekt.kind(s["url"])[1] == cid)]
                self.sources.append({"type": "archidekt", "url": url, "name": f"Archidekt #{cid}"})
                self.save()
                self.rebuild_collection()
            return {"cards": sum(counts.values())}
        return self.start_job(job)

    def refresh_link(self, idx: int) -> str:
        return self.add_link(self.sources[idx]["url"])

    def recommend(self, bracket: int, owned: bool) -> str:
        from .recommend import recommend
        def job(log):
            return recommend(Engine(self.db, self.col, log=log), bracket, owned_only=owned, log=log)
        return self.start_job(job)

    def archidekt_decks(self, url: str) -> list[dict]:
        decks = archidekt.list_decks(url)
        self.settings_set("archidekt_folder", url)
        return decks

    def archidekt_deck(self, deck_id: str) -> dict:
        d = archidekt.fetch_deck(deck_id)
        return {"name": d["name"], "commanders": d["commanders"], "text": d["text"], "url": d["url"]}

    def proxies(self, url: str, decks_text: list[str] | None = None, min_staple: int = 0, policy: str | None = None) -> str:
        """Copies owned vs. copies your decks use, for printing proxies (only what your table accepts as a proxy)."""
        from .proxies import POLICIES, proxy_report
        if policy in POLICIES:
            self.settings_set("proxy_policy_v2", True)
            self.settings_set("proxy_policy", policy)
        policy = self.proxy_policy()
        def job(log):
            decks = self._read_decks(url, decks_text, log)
            out = proxy_report(self.db, self.col.qty if self.col else Counter(), decks, int(min_staple or 0), policy)
            for r in out["rows"]:
                c = self.db.get(r["name"])
                r["image"] = c.image
                r["price"] = c.price_usd
            return out
        return self.start_job(job)

    def proxy_policy(self) -> str:
        """What your table accepts as a proxy. Until 9/12/2026 the default was "duals" (and the tab saved it on every run);
        that saved value means the old default, so it moves to the new rule (duals + any card you own a copy of)."""
        from .proxies import DEFAULT_POLICY, POLICIES
        p = self.extra.get("proxy_policy", DEFAULT_POLICY)
        if p == "duals" and not self.extra.get("proxy_policy_v2"):
            p = DEFAULT_POLICY
        return p if p in POLICIES else DEFAULT_POLICY

    def _read_decks(self, url: str, decks_text: list[str] | None, log, fresh: bool = False) -> list[dict]:
        """Every deck in an Archidekt folder (kept for 30 minutes, so asking about several cards is quick) + pasted lists."""
        import time
        decks = []
        if url:
            cache = self.__dict__.setdefault("_decks_cache", {})
            hit = cache.get(url)
            if hit and not fresh and time.time() - hit[0] < 1800:
                decks = list(hit[1])
            else:
                listed = archidekt.list_decks(url)
                self.settings_set("archidekt_folder", url)
                for i, d in enumerate(listed, 1):
                    log(f"Leyendo mazos de Archidekt: {i} de {len(listed)}")
                    try:
                        full = archidekt.fetch_deck(d["id"])
                    except Exception:
                        continue
                    decks.append({"name": full["name"] or d["name"], "cards": full["cards"], "commanders": full["commanders"],
                                  "bracket": full.get("bracket"), "url": full["url"]})
                cache[url] = (time.time(), list(decks))
        for i, t in enumerate(decks_text or [], 1):
            cards, _ = parse_deck(t)
            if cards:
                decks.append({"name": f"Lista pegada {i}", "cards": cards})
        return decks

    def card_fit(self, card: str, url: str, decks_text: list[str] | None = None, bracket: int = 4, fresh: bool = False) -> str:
        """«¿Dónde va esta carta?»: which of your decks it improves, and what it replaces."""
        from .cardfit import card_fit
        from .engine import Engine
        if not url and not decks_text:
            raise ValueError("Pegá el link de tu carpeta de Archidekt (o alguna lista).")
        if not self.db.get(card or ""):
            raise ValueError(f"No encuentro «{card}». Elegila de la lista que aparece al escribir.")
        def job(log):
            decks = self._read_decks(url, decks_text, log, fresh)
            if not decks:
                raise ValueError("No pude leer ningún mazo.")
            return card_fit(Engine(self.db, self.col, log=lambda m: None), card, decks, int(bracket or 4), log)
        return self.start_job(job)

    def search_cards(self, q: str) -> list[dict]:
        if not self.db:
            return []
        q = q.lower().strip()
        if len(q) < 2:
            return []
        out = []
        for c in self.db.cards:
            if q in c.name.lower() and "Basic" not in c.type_line:
                out.append({"name": c.name, "image": c.image, "identity": "".join(sorted(c.color_identity)),
                            "owned": bool(self.col and self.col.owns(c.name)), "starts": c.name.lower().startswith(q)})
        out.sort(key=lambda x: (not x["starts"], not x["owned"], len(x["name"]), x["name"]))
        return out[:30]

    def set_proxy(self, url: str) -> dict:
        import os
        url = (url or "").strip()
        if url and not url.startswith(("https://", "http://127.0.0.1")):
            raise ValueError("El puente tiene que ser un link https://… (el de tu Worker de Cloudflare).")
        self.settings_set("proxy", url)
        os.environ["UNDERDECK_PROXY"] = url
        return self.state()

    def settings_set(self, key, value):
        self.extra[key] = value
        self.save()

    def add_file(self, name: str, content: str) -> dict:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r"[^\w.-]", "_", name)[:80] or "coleccion.txt"
        path = CACHE_DIR / f"col_{uuid.uuid4().hex[:6]}_{safe}"
        path.write_text(content.lstrip("\ufeff"), encoding="utf-8")
        try:
            counts = load_file(path)
        except ValueError as e:
            path.unlink(missing_ok=True)
            raise ValueError(f"No pude leer «{name}»: {e}") from None
        known = sum(1 for n in counts if self.db and self.db.get(n))
        if not known:
            path.unlink(missing_ok=True)
            raise ValueError(f"No encontré cartas en «{name}». Tiene que ser el CSV exportado de Archidekt/Deckbox/Moxfield "
                             "o una lista tipo «1 Sol Ring».")
        with self.lock:
            self.sources.append({"type": "file", "path": str(path), "name": name})
            self.save()
            self.rebuild_collection()
        return self.state()

    def remove_source(self, idx: int) -> dict:
        with self.lock:
            if 0 <= idx < len(self.sources):
                self.sources.pop(idx)
                self.save()
                self.rebuild_collection()
        return self.state()

    def commanders(self, q: str, owned_only: bool) -> list[dict]:
        if not self.db:
            return []
        q = q.lower().strip()
        out = []
        for c in self.db.cards:
            if c.legal and c.can_be_commander() and (not q or q in c.name.lower()):
                owned = bool(self.col and self.col.owns(c.name))
                if owned_only and not owned:
                    continue
                out.append({"name": c.name, "image": c.image, "identity": "".join(sorted(c.color_identity)), "owned": owned,
                            "starts": c.name.lower().startswith(q)})
        out.sort(key=lambda x: (not x["starts"], not x["owned"], x["name"]))
        return out[:30]

    def themes(self, commander: str, partner: str | None) -> dict:
        """Detected themes for a commander, and every theme the player can choose instead."""
        from .roles import PICKABLE_THEMES, commander_profile
        cmds = [c for c in (self.db.get(commander), self.db.get(partner) if partner else None) if c]
        if not cmds:
            return {"detected": [], "options": []}
        prof = commander_profile(*cmds)
        detected = list(prof["themes"]) + [f"typal:{t}" for t in sorted(prof["typal"])]
        opts = [{"key": t, "label": label(t)} for t in PICKABLE_THEMES]
        opts += [{"key": f"typal:{t}", "label": f"tribal {t}"} for t in sorted(prof["typal"])]
        return {"detected": detected, "options": opts}

    def deck_usage(self, log, skip_commanders: set[str] = frozenset()) -> tuple[Counter, dict[str, list[str]]]:
        """Copies of each card your Archidekt folder's decks use, and which decks (the deck of the same commander you're
        rebuilding doesn't count). Empty when no folder is known or it can't be read."""
        used, where = Counter(), {}
        folder = self.extra.get("archidekt_folder")
        if not folder:
            return used, where
        try:
            decks = self._read_decks(folder, None, log)
        except Exception as e:
            log(f"No pude leer tu carpeta de Archidekt ({e}); sigo sin mirar tus otros mazos.")
            return used, where
        for d in decks:
            if skip_commanders and {(self.db.get(n).name if self.db.get(n) else n) for n in d.get("commanders") or []} & skip_commanders:
                continue
            for raw, q in d["cards"].items():
                c = self.db.get(raw)
                if c is None or "Basic" in c.type_line:
                    continue
                used[c.name] += int(q)
                where.setdefault(c.name, []).append(d["name"])
        return used, where

    def build(self, commander: str, partner: str | None, bracket: int, themes: list[str] | None = None,
              must: list[str] | None = None, never: list[str] | None = None, free_only: bool = False) -> str:
        def job(log):
            cmd_names = {c.name for n in (commander, partner) if n and (c := self.db.get(n))}
            from .proxies import proxy_ok, with_proxies
            policy = self.proxy_policy()
            used, where = self.deck_usage(log, cmd_names)
            col = self.col
            if free_only and used and col:
                # only the copies no other deck of yours is using (Lucas 7/12: "esta carta ya está en tu Thrasios")
                col = Collection(self.db)
                col.qty = Counter({n: q - used[n] for n, q in self.col.qty.items() if q - used[n] > 0})
            col, dual_proxies = with_proxies(col, policy)  # the original duals are always welcome as proxies
            eng = Engine(self.db, col, log=log)
            res = eng.build(commander, bracket, partner, themes=themes, must=must or [], never=never or [])
            self.last_build = (eng, res)
            out = serialize_build(res)
            owned = self.col.qty if self.col else Counter()
            busy = proxies = 0
            for c in out["cards"]:
                if c["name"] in dual_proxies:
                    c["proxy"] = "dual"
                    proxies += 1
                elif c["name"] in where and owned.get(c["name"], 0) - used[c["name"]] < 1:
                    c["in_decks"] = where[c["name"]]
                    busy += 1
                    if proxy_ok(c["name"], policy, owned.get(c["name"], 0)):
                        c["proxy"] = "shared"  # your real copy stays in the other deck (or moves here): print one
                        proxies += 1
            out["usage"] = {"read": bool(self.extra.get("archidekt_folder")), "busy": busy, "proxies": proxies,
                            "free_only": bool(free_only and used)}
            out["pins"] = {"must": must or [], "never": never or []}
            log("Probando arranques (1000 partidas solo)…")
            out["goldfish"] = run_goldfish([p.card for p in res.picks] + [self.db.get(b) for b, n in res.basics.items() for _ in range(n)],
                                           res.commanders, res.combos)
            return out
        return self.start_job(job)

    def replacements(self, deck_text: str, card: str, commander: str | None, partner: str | None, bracket: int,
                     themes: list[str] | None = None, exclude: list[str] | None = None) -> dict:
        """Options from your collection for a card you chose to cut from your deck."""
        deck, named = parse_deck(deck_text)
        named = [self.db.get(n).name for n in named if self.db.get(n)]
        if named and not commander:
            commander, partner = (named + [None, None])[:2]
        eng = Engine(self.db, self.col, log=lambda m: None)
        r = eng.replacements(deck, card, commander, bracket, partner, themes, exclude or [])
        return {"out": pick_json(r["out"]), "same_job": r["same_job"],
                "options": [dict(pick_json(q), why_in=why, same=same) for q, why, same in r["options"]]}

    def why_not(self, name: str) -> dict:
        from .explain import why_not
        if not getattr(self, "last_build", None):
            raise ValueError("Primero armá un mazo.")
        eng, res = self.last_build
        return why_not(name.strip(), res, eng)

    def keep_key(self, commanders: list[str]) -> str:
        return " + ".join(sorted(commanders))

    def keep_for(self, commanders: list[str]) -> dict[str, str]:
        v = self.extra.get("keep", {}).get(self.keep_key(commanders), {})
        return {n: "" for n in v} if isinstance(v, list) else dict(v)  # old settings stored a plain list

    def set_keep(self, commanders: list[str], card: str, reason: str | None = None, remove: bool = False) -> dict:
        keep = self.keep_for(commanders)
        if remove:
            keep.pop(card, None)
        else:
            keep[card] = (reason or "").strip()
        self.extra.setdefault("keep", {})[self.keep_key(commanders)] = dict(sorted(keep.items()))
        self.save()
        return keep

    def analyze(self, deck_text: str, commander: str | None, partner: str | None, bracket: int,
                themes: list[str] | None = None) -> str:
        def job(log):
            text = deck_text or ""
            m = re.search(r"archidekt\.com/(?:api/)?decks/(\d+)", text)
            if m and len(text.strip().split()) <= 3:  # a link to an Archidekt deck instead of the list
                log("Leyendo el mazo de Archidekt…")
                d = archidekt.fetch_deck(m.group(1))
                text = "\n".join(f"{q} {n}" + (" [Commander]" if n in d["commanders"] else "") for n, q in d["cards"].items())
            deck, named = parse_deck(text)
            from .proxies import with_proxies
            col, dual_proxies = with_proxies(self.col, self.proxy_policy())
            eng = Engine(self.db, col, log=log)
            names_in_deck = {(self.db.get(n).name if self.db.get(n) else n) for n in deck}
            commander_, partner_ = commander, partner
            if commander_ and self.db.get(commander_) and self.db.get(commander_).name not in names_in_deck:
                commander_ = partner_ = None  # the sidebar commander isn't in this list: detect it from the list
            named = [self.db.get(n).name for n in named if self.db.get(n)]
            if named and not commander_:  # the list says who the commander is ("[Commander]", "Commander" section)
                commander_, partner_ = (named + [None, None])[:2]
            if not commander_:
                found = eng.detect_commanders(list(deck))
                commander_, partner_ = (found + [None, None])[:2]
            keep = self.keep_for([n for n in (commander_, partner_) if n])
            # one proposal per target bracket: what to change to take this deck to B3, B4 or B5
            plans = {}
            for b in (3, 4, 5):
                log(f"Analizando para Bracket {b}…")
                plans[b] = eng.analyze(deck, commander_, b, partner_, keep=keep, themes=themes)
            out = serialize_analysis(plans[bracket])
            out["target"] = bracket
            a = plans[bracket]
            cmd_set = {c.name for c in a["commanders"]}
            ninety_nine = [c for n, q in deck.items() if (c := self.db.get(n)) and c.name not in cmd_set for _ in range(int(q))]
            log("Probando arranques (1000 partidas solo)…")
            out["goldfish"] = run_goldfish(ninety_nine, a["commanders"], a["combos"])
            # the list as the app read it: the UI edits it with your own cuts and keeps (sacar / dejar / reemplazar)
            names = {}
            for n, q in deck.items():
                c = self.db.get(n)
                if c:
                    names[c.name] = names.get(c.name, 0) + int(q)
            out["deck_list"] = [{"name": n, "n": q, "commander": n in cmd_set} for n, q in names.items()]
            out["commander_names"] = [c.name for c in a["commanders"]]
            out["plans"] = {str(b): {k: v for k, v in serialize_analysis(x).items()
                                     if k in ("swaps", "weakest", "cuts", "roles", "violations", "verdict", "categories")}
                            for b, x in plans.items()}
            for sw in out["swaps"] + [x for pl in out["plans"].values() for x in pl["swaps"]]:
                if sw["in"]["name"] in dual_proxies:
                    sw["in"]["proxy"] = "dual"
            for cat in out["categories"] + [c for pl in out["plans"].values() for c in pl["categories"]]:
                for o in cat["options"] + [x for r in cat["rows"] for x in r["options"]]:
                    if o["name"] in dual_proxies:
                        o["proxy"] = "dual"
            return out
        return self.start_job(job)


def _data_date() -> str:
    """When the Scryfall card base was downloaded (desktop); the web reads data/version.json instead."""
    import time
    p = CACHE_DIR / "oracle-cards.jsonl.gz"
    try:
        return time.strftime("%Y-%m-%d", time.localtime(p.stat().st_mtime)) if p.exists() and not WEB else ""
    except OSError:
        return ""


def run_goldfish(cards, commanders, combos) -> dict:
    from . import goldfish
    try:
        g = goldfish.simulate(cards, commanders, combos)
    except Exception as e:  # a guide: never break a build over it
        return {"error": str(e)}
    if g:
        g["summary"] = goldfish.summary(g)
    return g


# ------------------------------------------------------------------ serialization
def card_json(c: Card) -> dict:
    return {"name": c.name, "image": c.image, "image_back": c.image_back, "cmc": c.cmc, "mana_cost": c.mana_cost,
            "type": c.type_line, "url": c.scryfall_uri, "gc": c.game_changer, "text": c.oracle_text,
            "price": c.price_usd}


def pick_json(p: Pick) -> dict:
    d = card_json(p.card)
    d.update({"score": p.score, "synergy": p.synergy, "reasons": [label(r) for r in p.reasons], "underdog": p.underdog,
              "why": p.forced_by, "group": group_of(p.card), "roles": sorted(roles_of(p.card) - {'removal', 'counter'})})
    return d


def combo_json(c: Combo, db: CardDB | None = None) -> dict:
    cards = []
    for n in c.cards:
        card = db.get(n) if db else None
        cards.append({"name": n, "image": card.image if card else "", "zones": (c.zones or {}).get(n, []), "missing": n in c.missing})
    steps = [s.strip() for s in c.description.split("\n") if s.strip()]
    return {"summary": combo_summary(c), "cards": cards, "produces": [feature_es(f) for f in c.produces], "produces_en": list(c.produces),
            "steps": steps, "mana": c.mana_needed, "prerequisites": c.prerequisites, "missing": list(c.missing),
            "url": "" if c.id.startswith("chain") else f"https://commanderspellbook.com/combo/{c.id}/", "size": c.size, "wins": c.wins, "requires": list(c.requires), "group": c.group, "offplan": c.offplan}


def _roles_block(counts: dict, targets: dict) -> list[dict]:
    return [{"key": r, "label": ROLE_LABEL[r], "n": counts.get(r, 0), "target": targets[r]} for r in ROLE_ORDER]


def serialize_build(res) -> dict:
    from .explain import why_in
    from .roles import commander_profile
    prof = res.profile or commander_profile(*res.commanders)
    return {
        "commanders": [card_json(c) for c in res.commanders],
        "bracket": res.bracket,
        "themes": [label(t) for t in prof["themes"]] + [f"tribal {t}" for t in prof["typal"]],
        "cards": [dict(pick_json(p), explain=why_in(p, res)) for p in res.picks],
        "basics": [{"name": b, "n": n} for b, n in sorted(res.basics.items()) if n],
        "roles": _roles_block(res.role_counts, res.targets),
        "lands": res.role_counts.get("land", 0),
        "curve": [res.curve.get(i, 0) for i in range(8)],
        "combos": [combo_json(c, _DB.get("db")) for c in res.combos],
        "combo_alts": [combo_json(c, _DB.get("db")) for c in res.combo_alts],
        "violations": res.violations, "notes": res.notes, "plan": res.plan, "mana": res.mana,
        "upgrades": [pick_json(p) for p in res.upgrades],
        "stand_ins": [{"missing": card_json(d["missing"]), "rate": d["rate"], "source": d["source"],
                       "stand_in": card_json(d["stand_in"]) if d["stand_in"] else None, "in_deck": d["in_deck"], "why": d["why"]}
                      for d in res.stand_ins],
        "decklist": res.decklist(), "report": build_report(res), "size": res.size,
    }


def serialize_analysis(a: dict) -> dict:
    db = _DB.get("db")
    return {
        "commanders": [card_json(c) for c in a["commanders"]],
        "themes": [label(t) for t in a["profile"]["themes"]] + [f"tribal {t}" for t in a["profile"]["typal"]],
        "size": a["size"], "lands": a["lands"], "avg_cmc": round(a["avg_cmc"], 2),
        "curve": [a["curve"].get(i, 0) for i in range(8)],
        "bracket_estimate": a["bracket_estimate"], "bracket_reasons": a.get("bracket_reasons", []), "violations": {str(k): v for k, v in a["violations"].items()},
        "roles": _roles_block(a["role_counts"], a["targets"]),
        "strengths": a["strengths"], "weaknesses": a["weaknesses"], "plan": a.get("plan", {}), "mana": a.get("mana", []),
        "unknown": a["unknown"], "illegal": a["illegal"],
        "combos": [combo_json(c, db) for c in a["combos"]],
        "almost": [combo_json(c, db) for c in a["almost"]],
        "collection_combos": [combo_json(c, db) for c in a.get("collection_combos", [])],
        "swaps": [{"out": pick_json(w), "in": pick_json(c), "why": why, "better": better,
                   "gap": bool(why) and why[0].startswith("Al mazo le falta")} for w, c, why, better in a["swaps"]],
        "cuts": [{"out": pick_json(p), "why": why, "in": pick_json(r) if r else None} for p, why, r in a.get("cuts", [])],
        "weakest": [dict(pick_json(p), why_weak=why) for p, why in a["weakest"]],
        "verdict": a.get("verdict", {"ok": False, "text": "", "short": []}),
        "categories": [{"role": c["role"], "label": c["label"], "have": c["have"], "target": c["target"],
                        "status": c["status"], "note": c["note"],
                        "rows": [{"out": pick_json(o), "options": [pick_json(x) for x in opts]} for o, opts in c["rows"]],
                        "options": [pick_json(x) for x in c["options"]]} for c in a.get("categories", [])],
        "protected": [{"name": n, "why": w, "mine": n in a["keep"], "reason": a["keep"].get(n, ""),
                       "reply": a["notes"].get(n, {}).get("reply", []), "kind": a["notes"].get(n, {}).get("kind", "")}
                      for n, w in sorted(a["protected"].items())],
        "cards": [pick_json(p) for p in a["picks"]],
        "report": analysis_report(a),
    }


_DB: dict = {}

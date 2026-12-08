"""The /api/* routes, shared by the desktop server (app.py) and the web version (Pyodide worker)."""
from __future__ import annotations

from urllib.parse import parse_qs, urlparse


def route(state, method: str, path: str, body: dict | None = None) -> tuple[int, dict | list]:
    """Return (http status, JSON-able result) for one API call."""
    u = urlparse(path)
    q = {k: v[0] for k, v in parse_qs(u.query).items()}
    b = body or {}
    p = u.path
    try:
        if method == "GET":
            if p == "/api/state":
                return 200, state.state()
            if p == "/api/themes":
                return 200, state.themes(q.get("commander", ""), q.get("partner") or None)
            if p == "/api/cards":
                return 200, state.search_cards(q.get("q", ""))
            if p == "/api/commanders":
                return 200, state.commanders(q.get("q", ""), q.get("owned") == "1")
            if p.startswith("/api/job/"):
                job = state.jobs.get(p.rsplit("/", 1)[-1])
                return 200, job or {"status": "error", "error": "Trabajo inexistente"}
            return 404, {"error": "not found"}
        if state.db is None and p != "/api/state":
            return 400, {"error": "La base de cartas todavía se está cargando."}
        if p == "/api/link":
            return 200, {"job": state.add_link(b["url"])}
        if p == "/api/link/refresh":
            return 200, {"job": state.refresh_link(int(b["index"]))}
        if p == "/api/recommend":
            return 200, {"job": state.recommend(int(b.get("bracket", 4)), bool(b.get("owned", True)))}
        if p == "/api/keep":
            return 200, state.set_keep(b["commanders"], b["card"], b.get("reason"), bool(b.get("remove")))
        if p == "/api/archidekt/decks":
            return 200, state.archidekt_decks(b["url"])
        if p == "/api/archidekt/deck":
            return 200, state.archidekt_deck(str(b["id"]))
        if p == "/api/proxies":
            return 200, {"job": state.proxies(b.get("url", ""), b.get("decks") or [], int(b.get("min_staple", 0)),
                                                 b.get("policy"))}
        if p == "/api/card_fit":
            return 200, {"job": state.card_fit(b.get("card", ""), b.get("url", ""), b.get("decks") or [], int(b.get("bracket", 4)),
                                               bool(b.get("fresh")))}
        if p == "/api/proxy":
            return 200, state.set_proxy(b.get("url", ""))
        if p == "/api/file":
            return 200, state.add_file(b["name"], b["content"])
        if p == "/api/source/remove":
            return 200, state.remove_source(int(b["index"]))
        if p == "/api/build":
            return 200, {"job": state.build(b["commander"], b.get("partner") or None, int(b.get("bracket", 3)), b.get("themes"),
                                               b.get("must") or [], b.get("never") or [], bool(b.get("free_only")))}
        if p == "/api/why_not":
            return 200, state.why_not(b["name"])
        if p == "/api/replace":
            return 200, state.replacements(b["deck"], b["card"], b.get("commander"), b.get("partner"),
                                           int(b.get("bracket", 3)), b.get("themes"), b.get("exclude") or [])
        if p == "/api/analyze":
            return 200, {"job": state.analyze(b["deck"], b.get("commander"), b.get("partner"), int(b.get("bracket", 3)), b.get("themes"))}
        return 404, {"error": "not found"}
    except Exception as e:
        return 400, {"error": str(e)}

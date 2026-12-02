"""Download every Commander Spellbook combo into a compact JSON (one combo per line) for the web version."""
import json, sys, time, urllib.request

OUT = sys.argv[1]
API = "https://backend.commanderspellbook.com/variants/?limit=100&offset={}"
BULK = "https://json.commanderspellbook.com/variants.json"


def get(url):
    for i in range(5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "underdeck/0.1", "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read())
        except Exception as e:
            time.sleep(3 * (i + 1)); last = e
    raise last


def slim(v):
    if v.get("status") not in (None, "OK", "E"):
        return None
    if (v.get("legalities") or {}).get("commander") is False:
        return None
    uses = v.get("uses") or []
    return {
        "c": [u["card"]["name"] for u in uses],
        "z": [u.get("zoneLocations") or [] for u in uses],
        "cmd": [u["card"]["name"] for u in uses if u.get("mustBeCommander")],
        "t": [r["template"]["name"] for r in (v.get("requires") or []) if r.get("template")],
        "p": [p["feature"]["name"] for p in (v.get("produces") or [])],
        "d": v.get("description") or "",
        "m": v.get("manaNeeded") or "",
        "mv": v.get("manaValueNeeded") or 0,
        "pre": "\n".join(x for x in (v.get("easyPrerequisites"), v.get("notablePrerequisites")) if x),
        "b": v.get("bracketTag") or "",
        "id": v.get("id"),
    }


rows = []
try:
    data = get(BULK)
    variants = data.get("variants", data) if isinstance(data, dict) else data
    rows = [s for s in map(slim, variants) if s]
except Exception as e:
    print("bulk not reachable, paging the API:", e, file=sys.stderr)
    off = 0
    while True:
        d = get(API.format(off))
        rows += [s for s in map(slim, d["results"]) if s]
        if not d.get("next"):
            break
        off += 100
        if off % 5000 == 0:
            print(off, len(rows), file=sys.stderr, flush=True)
with open(OUT, "w", encoding="utf-8") as f:
    f.write("[\n" + ",\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in rows) + "\n]\n")
print("combos:", len(rows))

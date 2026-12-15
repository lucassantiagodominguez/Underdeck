"""Blind battery (Lucas 15/12: "que para un comandante nuevo sugiera lo que corresponde"): commanders the rules were
never tuned on, with a frozen copy of what their EDHREC pages say, so the battery runs offline and gives the same
numbers every time.

    python tools/blind_snapshot.py pick      # choose the control set (once; it's then fixed in tests/blind/commanders.json)
    python tools/blind_snapshot.py fetch     # (re)download the EDHREC pages of every commander in the battery

Two sets: "ajuste" (commanders we look at while fixing) and "control" (picked at random and NOT looked at one by one:
a fix counts only if it also holds there)."""
import gzip
import json
import random
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / "tests" / "blind"
TUNED = OUT / "tuned.txt"  # commanders that already have hand lists, analysis tests or rules written for them


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Underdeck)"})
    return json.loads(urllib.request.urlopen(req, timeout=60).read())


def pick():
    cfg = json.loads((OUT / "commanders.json").read_text())
    seen = set(cfg["ajuste"]) | {l.strip() for l in TUNED.read_text().splitlines() if l.strip()}
    names = []
    for page in ("commanders/year", "commanders/year-past2years-1", "commanders/year-past2years-2"):
        d = get(f"https://json.edhrec.com/pages/{page}.json")
        views = d["cardviews"] if "cardviews" in d else [v for cl in d["container"]["json_dict"]["cardlists"] for v in cl["cardviews"]]
        names += [v["name"] for v in views]
        time.sleep(0.5)
    pool = [n for n in dict.fromkeys(names) if n not in seen and n.split(" // ")[0] not in seen]
    rnd = random.Random(20261215)
    cfg["control"] = sorted(rnd.sample(pool, 30))
    (OUT / "commanders.json").write_text(json.dumps(cfg, indent=1, ensure_ascii=False))
    print(cfg["control"])


def fetch():
    from commander_builder import edhrec_meta
    from commander_builder.carddb import CardDB
    db = CardDB.load(None, log=lambda m: None)
    cfg = json.loads((OUT / "commanders.json").read_text())
    snap = {}
    for name in cfg["ajuste"] + cfg["control"]:
        c = db.get(name)
        if not c:
            print("no está en Scryfall:", name)
            continue
        for b in (3, 4, 5):
            d = edhrec_meta.commander_cards([c.name], b, max_age_days=0)
            snap[f"{c.name}|{b}"] = d
        print(c.name, snap[f"{c.name}|4"]["decks"], flush=True)
    with gzip.open(OUT / "edhrec.json.gz", "wt", encoding="utf-8") as f:
        json.dump(snap, f, ensure_ascii=False)


if __name__ == "__main__":
    {"pick": pick, "fetch": fetch}[sys.argv[1]]()

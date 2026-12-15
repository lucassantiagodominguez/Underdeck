"""Second opinion on roles (15/12/2026): Scryfall Tagger's community function tags vs Underdeck's rules, over a
collection. Lists the cards Tagger calls a board wipe / counterspell / removal / ramp that the rules don't, to find
families of wordings the rules miss. Tagger is broader than Underdeck's roles (its "board-wipe" includes artifact
wipes and Warp World; "tutor" includes land tutors), so it's an audit, not a source of roles.

    python tools/tagger_audit.py [collection.txt.gz]"""
import gzip
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
PAIRS = {"board-wipe": "wipe", "counterspell": "counter", "removal": "removal", "ramp": "ramp", "tutor": "tutor"}


def tagged(tag: str) -> set[str]:
    names, url = set(), "https://api.scryfall.com/cards/search?" + urllib.parse.urlencode({"q": f"otag:{tag} f:commander"})
    while url:
        req = urllib.request.Request(url, headers={"User-Agent": "underdeck/0.1", "Accept": "application/json"})
        d = json.loads(urllib.request.urlopen(req, timeout=60).read())
        names |= {c["name"] for c in d["data"]}
        url = d.get("next_page")
        time.sleep(0.12)  # Scryfall asks for 50-100 ms between requests
    return names


def main():
    from commander_builder.carddb import CardDB
    from commander_builder.engine import roles_of
    db = CardDB.load(None, log=lambda m: None)
    path = sys.argv[1] if len(sys.argv) > 1 else ROOT / "tests" / "real" / "coleccion.txt.gz"
    with gzip.open(path, "rt") as f:
        own = {c.name for n in f if (c := db.get(n.strip())) and c.legal and not c.is_land}
    for tag, role in PAIRS.items():
        miss = sorted(tagged(tag) & own - {n for n in own if role in roles_of(db.get(n))},
                      key=lambda n: db.get(n).edhrec_rank or 10**9)
        print(f"\n{tag} -> {role}: {len(miss)} que Tagger marca y las reglas no")
        for n in miss[:30]:
            print("  ", n, "|", db.get(n).oracle_text.replace("\n", " / ")[:120])


if __name__ == "__main__":
    main()

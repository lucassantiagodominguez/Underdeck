"""Run the blind battery and print the numbers per set (see tests/blind/bench.py).

    UNDERDECK_COMBOS=combos.json python tools/bateria_ciega.py [datos|reglas] [ajuste|control|todo] [out.json]"""
import gzip
import json
import os
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
os.environ.setdefault("UNDERDECK_NO_TOURNEY", "1")

from blind import bench  # noqa: E402
from commander_builder import combos, engine as eng  # noqa: E402
from commander_builder.carddb import CardDB  # noqa: E402
from commander_builder.collection import Collection  # noqa: E402


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "datos"
    which = sys.argv[2] if len(sys.argv) > 2 else "todo"
    db = CardDB.load(os.environ.get("UNDERDECK_CARDS"), log=lambda m: None)
    combos.load_offline(os.environ["UNDERDECK_COMBOS"])
    col = Collection(db)
    with gzip.open(ROOT / "tests" / "real" / "coleccion.txt.gz", "rt") as f:
        col.add(Counter({n.strip(): 1 for n in f if n.strip() and db.get(n.strip())}))
    owned = {c.name for c in col.cards() if c}
    snap = bench.load_snapshot()
    eng.edhrec_weights = bench.snapshot_weights(snap) if mode == "datos" else (lambda *a, **k: ({}, {}))
    eng.edhrec_tags = bench.snapshot_tags(snap) if mode == "datos" else (lambda *a, **k: {})
    e = eng.Engine(db, col, log=lambda m: None)
    sets = bench.load_set()
    out = {}
    for s in (["ajuste", "control"] if which == "todo" else [which]):
        rows = {}
        for n in sets[s]:
            rows[n] = bench.measure(e, db, owned, snap, n)
            v = rows[n]
            print(f"{n[:34]:34s} clave {v['clave_ok']:2d}/{v['clave']:2d}  oscuras {len(v['oscuras']):2d}  "
                  f"combo {'ok' if v['linea_ok'] else 'NO'}  faltan {v['faltan'][:4]}", flush=True)
        out[s] = {"resumen": bench.summary(rows), "filas": rows}
        print(s.upper(), out[s]["resumen"], flush=True)
    if len(sys.argv) > 3:
        Path(sys.argv[3]).write_text(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()

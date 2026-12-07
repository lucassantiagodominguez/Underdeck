"""Build the static web version of Underdeck (GitHub Pages) into a folder.

    python tools/build_web.py OUT_DIR [--cards oracle-cards.jsonl.gz] [--combos combos.json] [--edhtop16 edhtop16.json]

Missing inputs are downloaded (Scryfall bulk, Commander Spellbook, EDHTop16). Your collection is never included:
the site loads it from a CSV you pick in the browser.
"""
from __future__ import annotations

import argparse
import gzip
import io
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "commander_builder"
sys.path.insert(0, str(ROOT))

SKIP_LAYOUTS = ("token", "double_faced_token", "emblem", "art_series", "vanguard", "scheme", "planar")
KEEP = ("name", "mana_cost", "cmc", "type_line", "oracle_text", "color_identity", "keywords", "game_changer", "edhrec_rank",
        "produced_mana", "power", "toughness", "scryfall_uri", "layout")


def slim_cards(src: Path, dst: Path) -> int:
    n = 0
    with gzip.open(src, "rt", encoding="utf-8") as f, gzip.open(dst, "wt", encoding="utf-8", compresslevel=9) as g:
        for line in f:
            line = line.strip().rstrip(",")
            if not line.startswith("{"):
                continue
            d = json.loads(line)
            if d.get("layout") in SKIP_LAYOUTS or d.get("set_type") == "alchemy" or d["name"].startswith("A-"):
                continue
            s = {k: d[k] for k in KEEP if d.get(k) not in (None, "", [], False)}
            s["legalities"] = {"commander": (d.get("legalities") or {}).get("commander")}
            if d.get("image_uris"):
                s["image_uris"] = {"normal": d["image_uris"]["normal"]}
            if d.get("card_faces"):
                s["card_faces"] = [{k: fc[k] for k in ("oracle_text", "mana_cost", "power", "toughness") if fc.get(k)}
                                   | ({"image_uris": {"normal": fc["image_uris"]["normal"]}} if fc.get("image_uris") else {})
                                   for fc in d["card_faces"]]
            if (d.get("prices") or {}).get("usd"):
                s["prices"] = {"usd": d["prices"]["usd"]}
            g.write(json.dumps(s, ensure_ascii=False, separators=(",", ":")) + "\n")
            n += 1
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--cards")
    ap.add_argument("--combos")
    ap.add_argument("--edhtop16")
    ap.add_argument("--pyodide", help="folder with Pyodide's core files (default: npm pack pyodide@0.26.4)")
    a = ap.parse_args()
    out = Path(a.out)
    (out / "data").mkdir(parents=True, exist_ok=True)

    # 1) cards
    if a.cards:
        cards = Path(a.cards)
    else:
        from commander_builder.carddb import ensure_bulk
        cards = ensure_bulk(refresh=True)
    print("cartas:", slim_cards(cards, out / "data" / "cards.jsonl.gz"))

    # 1b) card tags, read once here so the browser doesn't spend a minute reading every card's text
    import os
    os.environ["UNDERDECK_CARDS"] = str(out / "data" / "cards.jsonl.gz")
    from commander_builder.carddb import CardDB
    from commander_builder import tagcache
    tagcache.save(CardDB.load(out / "data" / "cards.jsonl.gz", log=lambda m: None).cards, out / "data" / "tags.json.gz")
    print("etiquetas:", (out / "data" / "tags.json.gz").stat().st_size // 1024, "KB")

    # 2) combos
    combos = Path(a.combos) if a.combos else out / "combos.tmp.json"
    if not a.combos:
        subprocess.run([sys.executable, str(ROOT / "tools" / "fetch_combos.py"), str(combos)], check=True)
    with open(combos, "rb") as f, gzip.open(out / "data" / "combos.json.gz", "wb", compresslevel=9) as g:
        shutil.copyfileobj(f, g)
    if not a.combos:
        combos.unlink()

    # 3) cEDH tournament data
    if a.edhtop16:
        shutil.copy(a.edhtop16, out / "data" / "edhtop16.json")
    else:
        from commander_builder import cedh_meta
        (out / "data" / "edhtop16.json").write_text(json.dumps(cedh_meta._fetch()))

    # 4) the Python engine, zipped for Pyodide
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(PKG.glob("*.py")):
            z.write(p, f"commander_builder/{p.name}")
    (out / "py.zip").write_bytes(buf.getvalue())

    # 5) Python for the browser (Pyodide core only: the engine needs nothing outside the standard library)
    pyo = Path(a.pyodide) if a.pyodide else None
    if pyo is None:
        tmp = out / "pyodide.tmp"
        tmp.mkdir(exist_ok=True)
        subprocess.run(["npm", "pack", "pyodide@0.26.4"], cwd=tmp, check=True)
        subprocess.run(["tar", "xzf", "pyodide-0.26.4.tgz"], cwd=tmp, check=True)
        pyo = tmp / "package"
    (out / "pyodide").mkdir(exist_ok=True)
    for name in ("pyodide.js", "pyodide.asm.js", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"):
        shutil.copy(pyo / name, out / "pyodide" / name)
    if not a.pyodide:
        shutil.rmtree(out / "pyodide.tmp")

    # 6) the page: the desktop UI plus the bridge to the worker
    ui = PKG / "ui"
    for name in ("style.css", "app.js", "icon.svg"):
        shutil.copy(ui / name, out / name)
    import time as _t
    stamp = str(int(_t.time()))
    for name in ("worker.js", "bridge.js"):
        text = (ROOT / "web_src" / name).read_text()
        text = text.replace('new Worker("worker.js")', f'new Worker("worker.js?v={stamp}")')
        text = text.replace('download("py.zip"', f'download("py.zip?v={stamp}"')
        (out / name).write_text(text)
    manifest = json.loads((ui / "manifest.json").read_text())
    manifest["start_url"] = "./"
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
    html = (ui / "index.html").read_text()
    boot = ('<div id="bootScreen" class="boot"><div class="boot-card"><div class="logo">⚔</div><h1>Underdeck</h1>'
            '<p id="bootMsg">Cargando…</p><p class="muted small">La primera vez baja unos 25 MB (motor, cartas y combos). '
            'Después queda en el navegador.</p></div></div>')
    html = html.replace("<body>", "<body>\n" + boot, 1)
    import time
    v = str(int(time.time()))  # cache-busting: phones keep old copies of the page's files otherwise
    html = re.sub(r'(<script[^>]*src="app\.js"[^>]*></script>)', r'<script src="bridge.js"></script>\n\1', html, count=1)
    html = html.replace('src="app.js"', f'src="app.js?v={v}"').replace('src="bridge.js"', f'src="bridge.js?v={v}"')
    html = html.replace('href="style.css"', f'href="style.css?v={v}"')
    if "bridge.js" not in html:
        raise SystemExit("no encontré <script src=app.js> en index.html")
    (out / "index.html").write_text(html)
    css = (out / "style.css").read_text()
    css += """
/* ---------- web: first-load screen ---------- */
.boot { position: fixed; inset: 0; z-index: 100; display: grid; place-items: center; background: var(--bg); padding: 24px; }
.boot[hidden] { display: none; }
.boot-card { max-width: 380px; text-align: center; }
.boot-card .logo { font-size: 42px; color: var(--accent); }
.boot-card h1 { margin: 6px 0 14px; font-size: 26px; }
#bootMsg { min-height: 2.8em; }
"""
    (out / "style.css").write_text(css)
    (out / ".nojekyll").write_text("")
    (out / "data" / "version.json").write_text(json.dumps({"date": _t.strftime("%Y-%m-%d", _t.gmtime())}))
    print("listo:", out)


if __name__ == "__main__":
    main()

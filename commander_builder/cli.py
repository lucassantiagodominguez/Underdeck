"""Command line: python -m commander_builder build|analyze ..."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .carddb import CardDB
from .collection import Collection, load_file
from .engine import Engine
from .report import analysis_report, build_report


def main(argv=None):
    ap = argparse.ArgumentParser(prog="commander-builder", description="Arma y analiza mazos Commander con tu colección.")
    ap.add_argument("--collection", "-c", action="append", default=[], help="CSV/TXT de tu colección (Deckbox, Archidekt, Moxfield o lista). Se puede repetir.")
    ap.add_argument("--bracket", "-b", type=int, choices=(3, 4, 5), default=3)
    ap.add_argument("--partner", help="Segundo comandante (partner/background)")
    ap.add_argument("--out", "-o", help="Guardar el reporte en este archivo")
    ap.add_argument("--scryfall", help=argparse.SUPPRESS)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="Modo A: armar un mazo")
    b.add_argument("commander")
    a = sub.add_parser("analyze", help="Modo B: analizar un mazo")
    a.add_argument("deck", help="Lista del mazo (txt/csv)")
    a.add_argument("--commander")
    args = ap.parse_args(argv)

    db = CardDB.load(Path(args.scryfall) if args.scryfall else None, log=lambda m: print(m, file=sys.stderr))
    col = Collection(db)
    for f in args.collection:
        col.add_file(f)
    if args.collection:
        print(f"Colección: {len(col)} cartas distintas ({len(col.unknown)} sin reconocer).", file=sys.stderr)
    eng = Engine(db, col, log=lambda m: print(m, file=sys.stderr))
    if args.cmd == "build":
        res = eng.build(args.commander, args.bracket, args.partner)
        text = build_report(res) + "\n\n## Para copiar en Archidekt/Moxfield\n```\n" + res.decklist() + "\n```"
    else:
        res = eng.analyze(load_file(args.deck), args.commander, args.bracket, args.partner)
        text = analysis_report(res)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()

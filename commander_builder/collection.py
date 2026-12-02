"""Import a collection from Deckbox CSV, Archidekt CSV, Moxfield CSV or a plain text list."""
from __future__ import annotations

import csv
import io
import re
from collections import Counter
from pathlib import Path

from .carddb import CardDB, normalize

QTY_COLS = ("count", "quantity", "qty", "amount")
NAME_COLS = ("name", "card name", "card")
LINE_RE = re.compile(r"^\s*(\d+)\s*x?\s+(.+?)\s*$", re.I)


def _strip_set_info(name: str) -> str:
    # "Sol Ring (C21) 263 *F*" -> "Sol Ring"
    name = re.sub(r"\s+\*[A-Z]+\*$", "", name)
    name = re.sub(r"\s+\([A-Za-z0-9]{2,6}\)(\s+[\w-]+)?$", "", name)
    name = re.sub(r"\s+\[[^\]]*\]$", "", name)
    return name.strip()


def parse_text(text: str) -> Counter:
    """Decklist / text list: '1 Sol Ring' or '1x Sol Ring (C21) 263'. Lines without a number count as 1."""
    out: Counter = Counter()
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", "//")) or line.endswith(":") or line.lower() in ("deck", "sideboard", "commander", "maybeboard"):
            continue
        m = LINE_RE.match(line)
        qty, name = (int(m.group(1)), m.group(2)) if m else (1, line)
        out[_strip_set_info(name)] += qty
    return out


def parse_csv(text: str) -> Counter:
    text = text.lstrip("\ufeff")  # files exported on Windows/phones often start with a BOM
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    rows = list(reader)
    if not rows:
        return Counter()
    header = [h.strip().lower() for h in rows[0]]
    qi = next((header.index(c) for c in QTY_COLS if c in header), None)
    ni = next((header.index(c) for c in NAME_COLS if c in header), None)
    if ni is None:
        raise ValueError(f"No encuentro la columna de nombre de carta. Columnas: {rows[0]}")
    out: Counter = Counter()
    for r in rows[1:]:
        if len(r) <= ni or not r[ni].strip():
            continue
        try:
            q = int(float(r[qi])) if qi is not None and r[qi].strip() else 1
        except ValueError:
            q = 1
        out[r[ni].strip()] += q
    return out


def load_file(path: str | Path) -> Counter:
    p = Path(path)
    text = p.read_text(encoding="utf-8-sig", errors="replace").lstrip("\ufeff")
    first = text.lstrip().splitlines()[0].lower() if text.strip() else ""
    if p.suffix.lower() in (".csv", ".tsv") or any(c in first for c in ("count", "quantity", "name")) and ("," in first or ";" in first or "\t" in first):
        return parse_csv(text)
    return parse_text(text)


class Collection:
    """Owned cards resolved against Scryfall. Merges several sources (keeps the max qty per source merge)."""

    def __init__(self, db: CardDB):
        self.db = db
        self.qty: Counter = Counter()  # canonical card name -> copies owned
        self.unknown: Counter = Counter()

    def add(self, counts: Counter, merge: str = "max"):
        for raw, q in counts.items():
            card = self.db.get(raw) or self.db.get(_strip_set_info(raw))
            if card is None:
                self.unknown[raw] += q
                continue
            if merge == "sum":
                self.qty[card.name] += q
            else:  # the same card in Deckbox and Archidekt is usually the same physical copy
                self.qty[card.name] = max(self.qty[card.name], q)

    def add_file(self, path, merge: str = "max"):
        self.add(load_file(path), merge)

    def owns(self, name: str) -> bool:
        return self.qty.get(name, 0) > 0

    def cards(self):
        return [self.db.get(n) for n in self.qty]

    def __len__(self):
        return len(self.qty)


BASIC_NAMES = {"plains", "island", "swamp", "mountain", "forest", "wastes"}


def is_basic(name: str) -> bool:
    return normalize(name) in BASIC_NAMES or normalize(name).startswith("snow-covered ")

"""Plain-text / Markdown reports for both modes (used by the CLI and the GUI)."""
from __future__ import annotations

from .engine import ROLE_LABEL, ROLE_ORDER, DeckResult
from .roles import label


def J(tags):
    return ", ".join(label(t) for t in tags)


def _curve(curve) -> str:
    return "  ".join(f"{k if k < 7 else '7+'}:{curve.get(k, 0)}" for k in range(0, 8))


GROUPS = [("Land", "Tierras"), ("Creature", "Criaturas"), ("Planeswalker", "Planeswalkers"), ("Battle", "Batallas"),
          ("Instant", "Instantáneos"), ("Sorcery", "Conjuros"), ("Artifact", "Artefactos"), ("Enchantment", "Encantamientos")]


def group_of(card) -> str:
    front = card.type_line.split("//")[0]
    return next((g for t, g in GROUPS if t in front), "Otros")


def build_report(res: DeckResult) -> str:
    L = []
    L.append(f"# {' + '.join(c.name for c in res.commanders)} · Bracket {res.bracket}")
    L.append(f"{res.size} cartas · tierras {res.role_counts['land']} · curva {_curve(res.curve)}")
    L.append("")
    L.append("## Roles")
    for r in ROLE_ORDER:
        mark = "✓" if res.role_counts[r] >= res.targets[r] else "⚠"
        L.append(f"- {mark} {ROLE_LABEL[r]}: {res.role_counts[r]} / {res.targets[r]}")
    if res.violations:
        L.append("\n## ⚠ No cumple el bracket")
        L += [f"- {v}" for v in res.violations]
    if res.combos:
        L.append("\n## Combos incluidos")
        L += [f"- {c.short()}" for c in res.combos]
    if res.combo_alts:
        L.append("\n## Otras líneas de combo con tu colección")
        L += [f"- {c.short()}" for c in res.combo_alts]
    if res.notes:
        L.append("\n## Notas")
        L += [f"- {n}" for n in res.notes]
    under = [p for p in res.picks if p.underdog]
    if under:
        L.append(f"\n## ⭐ Underdogs ({len(under)})")
        L.append("Cartas poco jugadas en general que acá rinden por sinergia:")
        for p in sorted(under, key=lambda p: -p.score)[:25]:
            L.append(f"- {p.card.name} — {J(p.reasons)}")
    L.append("\n## Lista")
    groups = {}
    for p in res.picks:
        g = group_of(p.card)
        groups.setdefault(g, []).append(p)
    for g, ps in sorted(groups.items()):
        L.append(f"\n### {g} ({len(ps)})")
        for p in sorted(ps, key=lambda p: (p.card.cmc, p.card.name)):
            star = " ⭐" if p.underdog else ""
            if p.card.is_land:
                L.append(f"- {p.card.name}" + (f"  ·  {J(p.reasons)}" if p.reasons else ""))
            else:
                L.append(f"- {p.card.name}{star}  ·  {p.score:.1f}  ·  {J(p.reasons) or '-'}")
    if res.basics:
        L.append("\n### Básicas")
        L += [f"- {n} {b}" for b, n in sorted(res.basics.items()) if n]
    if res.stand_ins:
        L.append("\n## Cartas clave que no tenés, y con qué las cubrís")
        for d in res.stand_ins:
            pct = f"{round(100 * d['rate'])}% de las listas de {d['source']}"
            if d["stand_in"] is None:
                L.append(f"- {d['missing'].name} ({pct}): no tenés nada que haga lo mismo.")
            else:
                where = "ya está en el mazo" if d["in_deck"] else "la tenés en la colección"
                L.append(f"- {d['missing'].name} ({pct}) → {d['stand_in'].name} ({where}): {d['why']}.")
    if res.upgrades:
        L.append("\n## Mejoras que no tenés")
        for p in res.upgrades:
            L.append(f"- {p.card.name} ({p.score:.1f}) — {J(p.reasons)}")
    return "\n".join(L)


def analysis_report(a: dict) -> str:
    L = []
    cm = " + ".join(c.name for c in a["commanders"])
    L.append(f"# Análisis: {cm}")
    L.append(f"{a['size']} cartas · {a['lands']} tierras · CMC promedio {a['avg_cmc']:.2f} · curva {_curve(a['curve'])}")
    L.append(f"Bracket estimado: **{a['bracket_estimate']}**")
    themes = J(a["profile"]["themes"]) or "sin tema claro"
    if a["profile"]["typal"]:
        themes += " · typal " + "/".join(sorted(a["profile"]["typal"]))
    L.append(f"Plan del comandante detectado: {themes}")
    if a["unknown"]:
        L.append(f"\n⚠ No reconocí: {', '.join(a['unknown'])}")
    if a["illegal"]:
        L.append(f"⚠ Fuera de identidad o ilegales: {', '.join(a['illegal'])}")
    L.append("\n## Fortalezas")
    L += [f"- {s}" for s in a["strengths"]] or ["- (nada destacado)"]
    L.append("\n## Debilidades")
    L += [f"- {s}" for s in a["weaknesses"]] or ["- (nada grave)"]
    L.append("\n## Roles")
    for r in ROLE_ORDER:
        L.append(f"- {ROLE_LABEL[r]}: {a['role_counts'][r]} / {a['targets'][r]}")
    for b in (3, 4):
        if a["violations"][b]:
            L.append(f"\n## Para Bracket {b} habría que sacar")
            L += [f"- {v}" for v in a["violations"][b]]
    if a["combos"]:
        L.append("\n## Combos en el mazo")
        L += [f"- {c.short()}" for c in a["combos"]]
    if a.get("collection_combos"):
        L.append("\n## Los mejores combos de tu colección para este comandante")
        L += [f"- {c.short()}" + (f" (sumá {', '.join(c.missing)})" if c.missing else "") for c in a["collection_combos"]]
    if a["almost"]:
        L.append("\n## Combos a una carta (y la tenés)")
        L += [f"- Agregá {', '.join(c.missing)}: {c.short()}" for c in a["almost"]]
    if a.get("cuts"):
        L.append("\n## Para que entre en Bracket 3 hay que sacar")
        L += [f"- **{p.card.name}**: {why}" + (f" → poné **{r.card.name}**" if r else " → poné una básica") for p, why, r in a["cuts"]]
    if a.get("verdict"):
        L.append("\n## Veredicto")
        L.append(a["verdict"]["text"])
    short = [c for c in a.get("categories", []) if c["status"] == "floja"]
    if short:
        L.append("\n## Categorías flojas")
        for c in short:
            L.append(f"- **{c['label']}**: {c['have']} de {c['target']}." + (f" {c['note']}" if c["note"] else ""))
            for out, opts in c["rows"]:
                L.append(f"  - Sacá **{out.card.name}** → poné **{opts[0].card.name}**"
                         + (f" (o {', '.join(o.card.name for o in opts[1:])})" if len(opts) > 1 else ""))
            if not c["rows"] and c["options"]:
                L.append("  - Las mejores de tu colección: " + ", ".join(o.card.name for o in c["options"]))
    optional = [x for x in a["swaps"] if not (x[2] and x[2][0].startswith("Al mazo le falta"))]
    if optional:
        L.append("\n## Mejoras opcionales de eficiencia (no hacen falta)")
        for weak, cand, why, better in optional:
            star = " ⭐" if cand.underdog else ""
            L.append(f"- Sacá **{weak.card.name}** → poné **{cand.card.name}**{star}")
            L.append(f"  - Por qué sacarla: {' '.join(why)}")
            if better:
                L.append(f"  - Por qué la otra: {' '.join(better)}")
    L.append("\n## Cartas más flojas (y por qué)")
    for p, why in a["weakest"]:
        L.append(f"- {p.card.name}: {' '.join(why)}")
    if a["protected"]:
        L.append("\n## Cartas que no toco (y por qué)")
        for n, why in sorted(a["protected"].items()):
            L.append(f"- {n}: {why}")
            for r in a.get("notes", {}).get(n, {}).get("reply", []):
                L.append(f"  - Underdeck: {r}")
    return "\n".join(L)

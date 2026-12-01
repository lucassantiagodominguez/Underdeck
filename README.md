# Commander Builder

App de escritorio para armar y analizar mazos de Commander **con tu propia colección**, apuntando a Bracket 3 o 4.

La idea central: elegir cartas por **lo que hacen** (texto Oracle, rol, sinergia con el comandante, eficiencia), no por cuánta gente las juega. Por eso aparecen *underdogs* (⭐): cartas con poca presencia en EDHREC que en ese mazo puntual rinden.

## Cómo se usa

Necesitás Python 3.10+.

- **Windows:** doble clic en `iniciar_windows.bat`
- **Mac:** doble clic en `iniciar_mac.command` (la primera vez: clic derecho → Abrir)

La primera vez instala lo necesario y descarga la base de cartas de Scryfall (~25 MB, se actualiza sola cada 7 días).

1. **Agregar CSV/TXT de colección**: exports de Deckbox, Archidekt, Moxfield o una lista de texto (`1 Sol Ring`). Si una carta está en dos archivos se cuenta una sola vez.
2. Escribí el **comandante** (y partner si tiene) y elegí **Bracket 3 o 4**.
3. **A · Armar mazo**: arma los 100 desde tu colección. Botón para copiar la lista y pegarla en Archidekt/Moxfield.
4. **B · Analizar mazo**: pegás una lista y te da fortalezas, debilidades, combos, bracket real y cambios sugeridos con cartas que ya tenés.

También hay línea de comandos:

```
python -m commander_builder -c coleccion.csv -b 3 build "Judith, the Scourge Diva"
python -m commander_builder -c coleccion.csv -b 4 analyze mi_mazo.txt
```

## Cómo decide

| Paso | Qué hace |
|---|---|
| Identidad y legalidad | Solo cartas legales en Commander dentro de la identidad de color. |
| Roles | Clasifica cada carta (ramp, robo, interacción, board wipes, tutores, protección, recursión, wincons) leyendo su texto. |
| Plan del comandante | Detecta temas del comandante (tokens, sacrificio, +1/+1, landfall, castear criaturas, instants/sorceries, cementerio, artefactos, tribal, etc.) y si es *enabler* o *payoff*. |
| Sinergia | Una carta suma si alimenta al comandante (enabler para un payoff) o si cobra lo que el comandante genera (payoff para un enabler). |
| Eficiencia | Costo vs. efecto, velocidad instantánea, efectos repetibles, escala en multijugador, cartas multi-rol. |
| Combos | Busca en Commander Spellbook todos los combos que existen entre tus cartas, incluso los oscuros. |
| Cupos | Llena primero los mínimos de cada rol y después el resto por puntaje, con rendimientos decrecientes para no pasarse de un rol. |
| Tierras | Cantidad según la curva y el ramp; prioriza duales que entran sin tapear y tierras con utilidad para el plan. Completa con básicas según los símbolos de maná. |

### Brackets

- **Bracket 3**: máx. 3 Game Changers, sin destrucción masiva de tierras, máx. 1 carta de turno extra, sin combos infinitos de 2 cartas, máx. 3 tutores.
- **Bracket 4**: solo la banlist.

## Fuentes de datos

- [Scryfall](https://scryfall.com) – datos de cartas, legalidad y lista de Game Changers.
- [Commander Spellbook](https://commanderspellbook.com) – combos.
- EDHREC (vía el ranking que publica Scryfall) – solo para marcar ⭐ underdogs, nunca para elegir.

## Estructura

```
commander_builder/
  carddb.py      base de cartas (Scryfall)
  collection.py  importar CSV/listas
  roles.py       roles, temas, sinergia y eficiencia
  combos.py      Commander Spellbook
  bracket.py     reglas de bracket
  engine.py      modo A (armar) y modo B (analizar)
  report.py      reportes
  gui.py         interfaz (PySide6)
  cli.py         línea de comandos
tools/deckbox_public_export.py   baja una colección pública de Deckbox sin login
```

# Underdeck

*Tu colección, tus underdogs, tu mazo.*

App (web y escritorio) para armar y analizar mazos de Commander **con tu propia colección**, apuntando a Bracket 3, 4 o 5 (cEDH).

📖 **Documentación completa:** [guía de uso](docs/GUIA.md) · [cómo funciona por dentro](docs/TECNICO.md)

La idea central: elegir cartas por **lo que hacen** (texto Oracle, rol, sinergia con el comandante, eficiencia), no por cuánta gente las juega. Por eso aparecen *underdogs* (⭐): cartas con poca presencia en EDHREC que en ese mazo puntual rinden.

## Cómo se usa

Necesitás Python 3.10+.

- **Windows:** doble clic en `iniciar_windows.bat`
- **Mac:** doble clic en `iniciar_mac.command` (la primera vez: clic derecho → Abrir)

Se abre una ventana (o tu navegador, si la ventana nativa no está disponible). La primera vez descarga la base de cartas de Scryfall (~25 MB, se actualiza sola cada 7 días).

1. **Tu colección**: pegá el link de tu colección pública de Deckbox o de Archidekt y tocá *Importar* (lee todas las páginas, tarda un par de minutos; después queda guardada y la podés re-leer con ⟳). También podés subir CSV/TXT de Archidekt, Moxfield o una lista `1 Sol Ring`. Si una carta está en dos fuentes se cuenta una vez.
2. **Comandante**: buscalo por nombre (con imagen; por defecto muestra solo los que tenés). Partner opcional.
3. **Bracket** 3 o 4 y **Armar mazo**.

Pestañas:
- **Comandantes**: rankea tus comandantes (y parejas de partners) según lo competitivo que queda el mazo con tu colección, en el bracket elegido. Dos listas: los conocidos/probados (en cEDH, con resultados reales de torneos de EDHTop16) y los ⭐ underdogs.
- **Mazo**: las cartas con su imagen, agrupadas por tipo. Pasá el mouse para verla grande, clic para ver por qué entró. Filtros por rol, ⭐ underdogs y Game Changers. Copiar lista (para Archidekt/Moxfield) y descargar reporte.
- **Combos**: cada combo con las imágenes de las piezas, en qué zona tiene que estar cada una, qué logra, qué necesitás antes, maná necesario y el paso a paso.
- **Mejoras**: cartas que no tenés y que más subirían el mazo.
- **Analizar un mazo**: pegás el link de tu carpeta de Archidekt y elegís un mazo con un clic, o pegás una lista y te da bracket estimado, fortalezas, debilidades, combos (y los que te faltan por una carta que ya tenés) y cambios sugeridos con imágenes.

Línea de comandos (opcional):

```
python -m commander_builder -c coleccion.csv -b 3 build "Judith, the Scourge Diva"
python -m commander_builder -c coleccion.csv -b 4 analyze mi_mazo.txt
```

## Versión web

**https://lucassantiagodominguez.github.io/Underdeck/** — se abre desde cualquier celu o PC, sin instalar nada. El motor corre entero en tu navegador (Python vía Pyodide); la base de cartas de Scryfall, los combos de Commander Spellbook y los torneos de EDHTop16 se actualizan solos cada lunes.

La colección se carga con el link de Deckbox o Archidekt (a través del [puente de Underdeck en Cloudflare](web_src/PUENTE.md), gratis, sin configurar nada) o subiendo/pegando el CSV. Queda guardada en ese navegador. Los mazos se analizan con el link de Archidekt o pegando la lista.

La primera carga baja unos 25 MB. Para tenerla como app: en Chrome, ⋮ → «Agregar a la pantalla principal».

Para armarla a mano: `python tools/build_web.py carpeta_salida`.

## Desde el celular (Android)

Dos formas, las dos gratis:

1. **La PC hace el trabajo, el celu la muestra.** En la PC abrí `iniciar_para_celu_windows.bat` (o `iniciar_para_celu_mac.command`). La ventana muestra una dirección tipo `http://192.168.0.23:8765/`: abrila en Chrome del celular, conectado a la misma Wi-Fi. En Chrome tocá ⋮ → «Agregar a la pantalla principal» y queda como una app. Mientras esté abierta, cualquiera en esa Wi-Fi puede entrar.
2. **Todo en el celular, con Termux.** Instalá Termux desde F-Droid, copiá la carpeta de Underdeck al celu y en Termux corré `termux-setup-storage`, después `cd ~/storage/downloads/underdeck && bash iniciar_android.sh`. La primera vez baja la base de Scryfall (~30 MB) y tarda un par de minutos; después abre Chrome solo. Necesita ~400 MB de RAM libres.

## Tus motivos

En el análisis, «Explicar por qué la juego» guarda tu motivo para esa carta (por comandante) y no la vuelve a sugerir. Underdeck lee el motivo con reglas, sin IA ni costo: si nombrás otra carta del mazo («combo con Protean Hulk») protege las dos; si decís el rol («stax», «protege al comandante») la cuenta en ese rol; y si para ese mismo trabajo tenés algo claramente mejor en la colección, te lo dice. Si el motivo es tu mesa o gusto personal, manda tu criterio.

## Cómo decide

| Paso | Qué hace |
|---|---|
| Identidad y legalidad | Solo cartas legales en Commander dentro de la identidad de color. |
| Roles | Clasifica cada carta (ramp, robo, interacción, board wipes, tutores, protección, recursión, wincons) leyendo su texto. |
| Plan del comandante | Detecta temas del comandante (tokens, sacrificio, +1/+1, landfall, castear criaturas, instants/sorceries, cementerio, artefactos, tribal, etc.) y si es *enabler* o *payoff*. |
| Sinergia | Una carta suma si alimenta al comandante (enabler para un payoff) o si cobra lo que el comandante genera (payoff para un enabler). |
| Eficiencia | Costo vs. efecto, velocidad instantánea, efectos repetibles, escala en multijugador, cartas multi-rol. |
| Combos | Busca en toda tu colección los ~125.000 combos de Commander Spellbook, incluso los oscuros, y los ordena: que ganen; comandante + 1 carta; 2 cartas; 3 cartas; baratos de armar. |
| Cupos | Llena primero los mínimos de cada rol y después el resto por puntaje, con rendimientos decrecientes para no pasarse de un rol. |
| Tierras | Cantidad según la curva y el ramp; prioriza duales que entran sin tapear y tierras con utilidad para el plan. Completa con básicas según los símbolos de maná. |

### Brackets

- **Bracket 3**: máx. 3 Game Changers, sin destrucción masiva de tierras, máx. 1 carta de turno extra, sin combos infinitos de 2 cartas ni de turnos infinitos; tutores sin límite (regla oficial desde octubre 2025).
- **Bracket 4**: solo la banlist.
- **Bracket 5 (cEDH, acotado a tu colección)**: mismas reglas que 4, pero el puntaje premia maná rápido, tutores, interacción barata/gratis, Game Changers y combos compactos; 27–30 tierras y casi nada de 5+ de maná.

## Fuentes de datos

- [Scryfall](https://scryfall.com) – datos de cartas, legalidad y lista de Game Changers.
- [Commander Spellbook](https://commanderspellbook.com) – combos.
- EDHREC (vía el ranking que publica Scryfall) – solo para marcar ⭐ underdogs, nunca para elegir.
- [EDHTop16](https://edhtop16.com) – resultados de torneos cEDH, solo para el ranking de comandantes.
- [Archidekt](https://archidekt.com) y [Deckbox](https://deckbox.org) – tu colección y tus mazos (públicos).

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
  deckbox.py     leer colección pública de Deckbox por link
  archidekt.py   leer colección, carpetas y mazos de Archidekt por link
  recommend.py   ranking de comandantes
  cedh_meta.py   datos de torneos (EDHTop16)
  motives.py     interpreta tus motivos para jugar una carta
  router.py      rutas /api/* (escritorio y web)
  api.py, app.py servidor local + ventana (pywebview)
  ui/            interfaz (HTML/CSS/JS)
  cli.py         línea de comandos
web_src/         versión web (Pyodide en un worker) y puente de Cloudflare
tools/           build_web.py (arma el sitio), fetch_combos.py
docs/            GUIA.md y TECNICO.md
```

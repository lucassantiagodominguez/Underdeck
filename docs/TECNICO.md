# Underdeck: documentación técnica

Cómo está hecho por dentro, para poder seguir desarrollándolo. Para el uso, ver [GUIA.md](GUIA.md).

## Principios (decisiones de Lucas)

- Las cartas se eligen por **lo que hacen** (texto Oracle) y su **sinergia** con el comandante. La popularidad general de EDHREC (rank global, nunca la del comandante) se usa para: marcar ⭐ underdogs (`edhrec_rank` > 3000), **frenar** sugerencias de sacar staples (Modo B) y, desde el 3/12/2026 (decisión de Lucas: «sí, como un peso moderado»), **subir** la calidad de cartas que las reglas de texto subvaloran (`with_popularity`). Nunca baja a una carta poco jugada.
- **Reglas generales, no casos uno por uno** (pedido de Lucas, 3/12/2026): cada error que aparece se convierte en una regla que cubre la familia entera y en una prueba general sobre todos los mazos de referencia.
- **Costo cero**: nada de APIs pagas ni IA. Hosting en GitHub Pages (repo público), datos públicos (Scryfall, Commander Spellbook, EDHTop16).
- El usuario elige el comandante. La app tiene que **entender al comandante** (temas, tribal, si pone criaturas gratis, etc.) de forma genérica, no comandante por comandante.
- Combos: buscar en toda la colección; orden = ganan → comandante + 1 → 2 cartas → 3 cartas.
- Paleta naranja (`--accent #ff8a3d` sobre carbón cálido). Textos de la interfaz en español rioplatense.

---

## Arquitectura

```
                ┌───────────── ui/ (HTML + CSS + JS, igual en todas las versiones)
                │      api("/api/...")
                ▼
  escritorio:  app.py (ThreadingHTTPServer + pywebview)  ─┐
  web:         bridge.js → worker.js (Pyodide)            ─┼─► router.route() ─► api.AppState ─► engine / recommend
                                                          ─┘
```

- **Un solo motor en Python** (`commander_builder/`), solo biblioteca estándar. Corre igual en CPython (escritorio, Termux, CLI) y en Pyodide (navegador).
- `router.route(state, method, path, body)` atiende todas las rutas `/api/*`. `app.py` lo llama desde HTTP; `worker.js` lo llama desde JavaScript.
- `api.AppState` guarda el estado (base de cartas, colección, fuentes, trabajos en curso, motivos, ajustes) y serializa resultados a JSON.
- Trabajos largos (armar, analizar, importar, recomendar) son *jobs*: `POST` devuelve `{job}` y la UI consulta `GET /api/job/<id>`. En escritorio corren en un hilo; en la web corren sincrónicos (el worker ya mantiene la página fluida).

### Rutas de la API (`router.py`)

| Método | Ruta | Qué hace |
|---|---|---|
| GET | `/api/state` | estado: carga, fuentes, cantidad de cartas, proxy, IP de LAN |
| GET | `/api/commanders?q=&owned=1` | búsqueda de comandantes |
| GET | `/api/job/<id>` | progreso/resultado de un trabajo |
| POST | `/api/link`, `/api/link/refresh` | importar/releer un link de Deckbox o Archidekt |
| POST | `/api/file` | cargar un CSV/TXT (nombre + contenido) |
| POST | `/api/source/remove` | quitar una fuente |
| POST | `/api/build` | armar mazo (`commander`, `partner`, `bracket`, `themes`, `must`, `never`, `free_only`) |
| POST | `/api/analyze` | analizar (`deck`, `commander?`, `partner?`, `bracket`) |
| POST | `/api/recommend` | ranking de comandantes |
| POST | `/api/keep` | guardar/quitar un motivo para una carta |
| POST | `/api/archidekt/decks`, `/api/archidekt/deck` | listar mazos de una carpeta / leer uno |
| POST | `/api/proxy` | guardar la URL del puente de Cloudflare (web) |

---

## Módulos

| Archivo | Responsabilidad |
|---|---|
| `carddb.py` | Base de cartas de Scryfall (bulk *oracle-cards*, se renueva cada 7 días en `~/.commander-builder/`). `Card`, `CardDB.get()` por nombre normalizado. `http_get()` (en la web va por el puente vía XHR sincrónico). Lista de tipos de criatura (`CREATURE_TYPES`) y palabras que no son tipos (`NOT_CREATURE_TYPES`). |
| `collection.py` | Parseo de CSV (Deckbox, Archidekt, Moxfield) y listas `1 Carta`; quita BOM; `Collection` combina fuentes con la cantidad máxima. |
| `deckbox.py`, `archidekt.py` | Leen colecciones/carpetas/mazos públicos por link (con caché en disco). |
| `roles.py` | Todo lo que "entiende" una carta: roles, temas, poder, perfil del comandante, sinergia, tribal, haymakers, comandantes que ponen criaturas gratis, puntaje cEDH. |
| `combos.py` | Commander Spellbook: índice offline de todos los combos (`load_offline`, `ensure_offline`) o API `find-my-combos` (límite 600 cartas). Clase `Combo`. |
| `bracket.py` | Reglas de Brackets 3/4/5, `combo_allowed`, `check_deck`, `estimate`. |
| `engine.py` | Modo A `build()`, modo B `analyze()`, `upgrades()`, puntaje de combos, explicaciones. |
| `motives.py` | Interpreta el motivo que escribe el jugador (reglas, sin IA). |
| `recommend.py` | Ranking de comandantes propios y parejas de partners. |
| `cedh_meta.py` | Resultados de torneos de EDHTop16 (caché 7 días). |
| `edhrec_meta.py` | Página de EDHREC del comandante (JSON público, CORS abierto: la web la lee directo; caché 7 días en escritorio). Solo la sinergia por carta: `Engine.score` suma `EDHREC_WEIGHT (3) × sinergia × confianza` (sinergia ≥ 0.2, confianza = listas/100; en B5 solo si no hay datos de torneo) y `learn_plan` agrega como tema (peso 0.5/1.0) lo que comparten ≥ 25% (mín. 5) de las cartas clave (sinergia ≥ 0.25) por lo que hacen, nunca por tipo. Se apaga con `UNDERDECK_NO_EDHREC` o `UNDERDECK_NO_TOURNEY` (pruebas). |
| `cardfit.py` | «¿Dónde va esta carta?»: `card_fit(engine, carta, mazos)` corre `Engine.analyze` en cada mazo con una colección que solo tiene esa carta. Si aparece como cambio (mismos frenos que Analizar), la carta **entra** y se muestra qué sale; si no, **encaja** (sinergia > 0, con la carta más floja del mismo plan que no esté protegida como rival) o **no**. Los cortes obligatorios de B3 no cuentan como "entra". Bracket = `edhBracket` de Archidekt o el elegido. `quality()` = percentil del `power` contra todas las cartas legales. Rutas `GET /api/cards?q=` (buscador) y `POST /api/card_fit` (job). Los mazos de la carpeta se cachean 30 min (`AppState._read_decks`, compartido con Proxies). |
| `proxies.py` | `proxy_report()`: copias propias vs. copias que usan los mazos (suma de todos), staples = Game Changer o EDHREC ≤ 1000, mínimo opcional por staple, qué se puede proxear en tu mesa (`policy`); ruta `POST /api/proxies` (job). |
| `manabase.py` | Fuentes de color contra lo que piden los hechizos; reparte las básicas. |
| `goldfish.py` | Simulación de arranques (1000 partidas solo). |
| `report.py` | Reportes Markdown (descarga y CLI). |
| `api.py`, `router.py`, `app.py` | Estado, rutas, servidor de escritorio (`--celu`/`--lan` sirve en la red local, puerto 8765). |
| `cli.py` | `python -m commander_builder -c coleccion.csv -b 4 build "Comandante"` / `analyze mazo.txt`. |
| `ui/` | `index.html`, `app.js`, `style.css`, `manifest.json` (PWA), `icon.svg`. |
| `web_src/` | `worker.js`, `bridge.js` (web), `cloudflare-worker.js` + `PUENTE.md` (puente). |
| `tools/` | `build_web.py` (arma el sitio), `fetch_combos.py` (baja todos los combos). |

---

## Cómo puntúa una carta

### 1. Roles (`roles.ROLE_PATTERNS`)
Regex sobre el texto Oracle: `ramp`, `draw`, `removal`, `counter`, `wipe`, `tutor`, `stax`, `protection`, `recursion`, `wincon` (+ `land`). `removal`/`counter` se muestran juntos como **interacción**.

Las habilidades de maná que cuestan tanto maná como el que dan (`{1}, {T}: Add one mana of any color`, por ejemplo Arcum's Astrolabe) son filtros: no cuentan como ramp (`_really_ramps`). Las cartas con costo de nieve `{S}` llevan −4 (`needs_snow`), porque el armado no planifica tierras nevadas.

**Calidad de ramp e interacción** (`power_score`): +1.5 a lo que tapea por 2+ sin costo (Sol Ring, Mana Crypt), +0.5 a rocas de ≤2 que arreglan; +1 a respuestas de ≤3 sin condiciones (Counterspell, Swords, Beast Within). `effective_cmc` cuenta el kicker de las cartas de costo 0 (Everflowing Chalice = 2). Las tierras con "{N}, {T}: Add one mana of any color" solo cuentan los colores que dan gratis (`engine.free_colors`).

**Texto de nicho** (`narrow_parts`, `narrow_ok`): las oraciones que solo funcionan con un tipo de criatura ("Dinosaur spells cost {1} less", "for each Elf", "whenever a Dragon enters") o con una mecánica de nicho ("whenever you win a coin flip", "whenever you roll") se separan. Los roles y el poder que salen solo de ese texto cuentan únicamente si el comandante cuida ese tipo (tribal) o esa mecánica (`profile['refs']`); si no, la carta queda marcada `narrow` y se puntúa como si ese texto no existiera. "non-Human" no cuenta como nicho (sirve con casi todo). Los tutores siempre cuentan como tutores. "Whenever an Assassin you control…" en una carta que es Assassin (Etrata) se dispara con ella misma: no es nicho.

**Familias que antes quedaban sin rol** (auditoría de las 3.000 cartas más jugadas): auras de tierra y duplicadores de maná (Wild Growth = ramp; Mana Reflection, Nyxbloom, Omniscience = enabler de `big_mana`, porque a 6+ no cuentan como ramp), Land Tax (ramp), impulse draw repetido también de bibliotecas rivales (Mind's Dilation, Charred Foyer, Sunbird's Invocation = draw), impuestos y pillowfort (Defense Grid, Crawlspace, No Mercy = stax y enabler de goad), multiplicadores de daño y "pierde la mitad" (Fiery Emancipation, Grievous Wound = wincon), Divine Visitation (payoff de tokens). Una criatura de poder 6+ es wincon solo si conecta (vuela, arrolla, prisa, amenaza, doble golpe, infect, imbloqueable…) o tiene poder 10+: Rampaging Baloths sí, Uro o Sun Titan no. Para repetir la auditoría: recorrer `db.cards` por `edhrec_rank` y listar las que quedan sin roles, temas ni `narrow`.

**Lectura guardada** (`tagcache.py`): leer el texto de toda la base (~34.000 cartas, ~190 regex por carta) tarda ~25 s en PC y más de un minuto en el navegador, y pasaba la primera vez que se armaba un mazo (las mejoras y el ranking de comandantes miran toda la base). Se guarda en `CACHE_DIR/tags.json.gz` (escritorio, en segundo plano la primera vez) y en `data/tags.json.gz` (web, generado por `build_web.py`; ~0,8 MB). La clave es un hash de `roles.py`, `carddb.py`, `bracket.py`, `tagcache.py` y del texto/rank de cada carta: si cambian las reglas o la base, se vuelve a leer. Medido: primer armado en la web de ~11 s a ~2 s.

**Destrucción masiva de tierras** (`is_mld`): cuenta como `stax`, es haymaker si cuesta 3+, y suma +2 de sinergia (`mld_board`) con comandantes que ganan desde la mesa (temas ataque/voltron/tokens/stax/contadores, o que ponen criaturas gratis). En B3 sigue prohibida. Tope de 2 por mazo al armar (`MAX_MLD`).

**Motores de los rivales** (`OPPONENT_ENGINE_RE`): "whenever an opponent casts/draws/searches/activates/attacks…" que te da cartas, fichas, maná o vida (Rhystic Study, Esper Sentinel, Mystic Remora, Smothering Tithe, The Queen of Dale) suma +1 de poder, porque lo alimentan tres rivales, y +1 más en cEDH si cuesta 2 o menos. Un robo a través de una acción con nombre ("you recruit — draw a card…") cuenta como robo.

**Cartas baratas que rinden en toda la mesa** (cEDH, `cedh_power`): +1 a robo repetido de ≤2 manás (Dark Confidant, Ledger Shredder), +1.5 a clones de ≤2 (Phantasmal Image; `CLONE_RE`, +0.6 de poder general), y los motores de rivales incluyen daño y amass (Orcish Bowmasters). Robo: "you draw a card", "you gain 1 life and draw a card" (Faerie Mastermind, Archivist of Oghma) y "otherwise, draw a card" (Thrasios). Removal: robos permanentes ("exchange control", "gain control of target …" sin "until end of turn", "you control enchanted creature"): Volatile Stormdrake, Control Magic; Threaten no.

**Texto de recordatorio** (`_keep_action_reminder`): se borra, salvo cuando sigue a una habilidad disparada (When/Whenever/At) o activada (`…:`). Ahí explica una acción con nombre propio que las reglas no conocen (recruit, connive, explore, investigate, Food, Treasure). Después de una palabra clave fija (Flying, Ward, Kicker) solo repite reglas y se ignora. Lo que se conserva queda dentro de la misma oración ("… create two Treasure tokens — {T}, sacrifice…"), así una oración de nicho ("whenever you win a coin flip") sigue siendo de nicho.

### 2. Temas (`roles.THEMES`)
Cada tema tiene un regex de **enabler** (genera el recurso) y uno de **payoff** (lo cobra). Una carta queda con `{tema: {enabler, payoff}}`.

### 3. Perfil del comandante (`commander_profile`, `apply_themes`)
- **Temas elegidos por el jugador** (`apply_themes`, ruta `GET /api/themes`, campo `themes` en `/api/build` y `/api/analyze`): reemplazan los temas y tribus detectados; cada tema elegido vale como enabler 1.0 y payoff 1.5; `typal:X` elige tribu (peso 2). `PICKABLE_THEMES` es la lista que ofrece la UI.
- Temas del comandante (y partner): enabler = 1.0, payoff = 1.5.
- **Tribal**: peso 2.0 para tipos que el texto "cuida" (propios mencionados, "X you control", "other X", listas de tipos, "sacrifice a X", etc.), 1.0 para tipos que solo crea como tokens. Maneja plurales irregulares.
- **attack_not**: "whenever a non-Human creature you control attacks" (Winota) → las criaturas baratas que **no** son de ese tipo son los gatillos (`trigger_attacker`, +1, +0.5 si tienen prisa/evasión) y las de ese tipo no cuentan para el tema ataque (son los golpes).
- **cheat** (`cheat_profile`): si el comandante pone criaturas en juego sin castearlas (biblioteca, mano o cementerio), con tipos, poder mínimo y si les fija P/T (Admiral Brass).

Tema `big_power`: payoff = el texto usa el poder ("greatest power", "power X or greater", "equal to its power", ferocious…); enabler = criatura con poder ≥ 5, con extra `big_for_cost` = min(3, (poder − cmc)/2 + 1 si poder ≥ 8). Si el comandante es enabler de `big_mana`: +hasta 2.5 a cartas de 6+ que ganan/roban (`big_mana_payoff`) y +7 al tope de cartas de 6+. Haymakers: +1 en B3/B4. `profile["big_power_types"]`: tipos de criatura nombrados en la oración del comandante que usa el poder (Minn → Illusion); si hay, el enabler de `big_power` solo cuenta para criaturas de esos tipos (o Changeling).

Tema `artifact_tokens` (clues y tokens de artefacto): enabler = investigate o crear clue/food/treasure/blood/map/junk/etc.; payoff = sacrificar artefactos o tokens, "whenever you sacrifice", artefacto que va al cementerio, "create or sacrifice a token", token que se va, artefacto que entra, "clues you control". Ejemplo: The Rani (investiga) → Mirkwood Bats, Marionette Apprentice, Reckless Fireweaver, Sage of Lat-Nam, Bjorna.

**Goad** (The Rani, Kardur, 6/12): enabler = goad, "attack a player other than you", forzar ataques de todo el tablero (War's Toll), pillowfort ("can't attack you", Propaganda, Vow of Lightning, Marchesa's Decree) y **monarca** (con la mesa goadeada nadie te saca la corona). No cuentan los ataques forzados que te pueden pegar a vos (Bident of Thassa: "attack this turn if able"). Payoff = "goaded", criaturas rivales que atacan o pegan a otros rivales; no cuenta achicar a los atacantes (Jace, Architect of Thought).
- `profile["goad_damage"]`: el comandante cobra cuando criaturas rivales se pegan entre ellas (The Rani: "a goaded creature deals combat damage"; Kardur). Entonces: pumpear una criatura ajena (auras +X/+X, double strike, trucos de combate, "can't attack you") suma +1.2 (`pump_goaded`; no auras que dan robo al dueño de la criatura ni las de −X); robar criaturas hasta el fin del turno (Mob Rule, Threaten) suma +1 (`steal_goaded`); el cupo de barridas baja a 1 (`engine.plan_targets`), y las barridas o "creatures don't untap" (Intruder Alarm) restan 1 (`anti_plan`).
- `profile["goaded_payoff"]`: el comandante cobra criaturas *goadeadas*: las cartas que goadean de verdad suman +0.5 (`goad_true`) sobre las que solo obligan a atacar (Kardur no genera clues de The Rani).
- En un comandante con payoff de goad, las piezas de goad son **plan central** (como los atacantes de Winota): su sinergia no se recorta en B4 aunque la carta sola sea floja (Bjorna).
- **Aura token en otra criatura** (Mark of the Rani, `AURA_TOKEN_RE`): no hace del comandante un plan de tokens ni de encantamientos, salvo que el resto de su texto los pida.

Tema `untap_cmd`: payoff = comandante con habilidad `{T}:`; enabler = untapear criatura/permanente (threatens: "gain control… untap"), copiar habilidades activadas (Bracers), `{Q}`. Para este tema sólo cuentan los enablers: otra carta con `{T}` no untapea al comandante. Tema `life_loss`: enabler = perder/pagar vida, maná phyrexiano, daño a vos o a cada jugador; payoff = "life you lost this turn". `big_mana`: "cost {X} less" es enabler, y cualquier carta con `{X}` en el costo es payoff.

### 4. Sinergia (`synergy`)
- Carta enabler + comandante payoff: suma `payoff + 0.4·enabler`. Carta payoff + comandante enabler: `enabler + 0.6·payoff`.
- Tribal: su tipo o changeling → peso del tipo; menciona el tipo → 1.8; apoyo tribal ("choose a creature type") → 1.5.

### 5. Poder (`power_score`, 0–10, + `with_popularity`)
**Peso de popularidad** (`with_popularity`): `popular_quality = 10 − 1.25·log10(rank)` (#1 → 10, #100 → 7.5, #1000 → 6.25, #10000 → 5). Si es mayor que la calidad por reglas, la calidad sube el 60 % de la diferencia (`POPULARITY_WEIGHT`); si es menor, no cambia. Así Lightning Greaves pasa de 4.95 a ~7.7 y Soulshriek queda igual.


Base 4; barato suma, caro (>5) resta; instant/flash, efectos repetibles, que escalan, "each opponent", robo múltiple, modos, multi‑rol, wincon, Game Changer suman; hosers de color y defensores restan. `effective_cmc` trata X como 2, alternativos gratis como 1 y convoke/delve/affinity como más baratos.

### 6. Puntaje final (`Engine.score`)
- Brackets 3/4: `poder + 1.3·sinergia + 0.6 (si tiene rol) + bonus`; en B4 stax +1.2.
- **Coherencia** (6/12, The Rani): destrucción masiva de tierras sin un plan que gane desde la mesa (`mld_board`) resta 2 (`mld_offplan`); castigar tierras no básicas (Back to Basics, Blood Moon) en 3+ colores resta 3 (`self_hate`); "devotion to <un color>" no es wincon en 3+ colores (Gray Merchant); el maná de una vez (Dark Ritual, Lotus Petal, High Tide: `one_shot_ramp`) no cuenta como ramp en B3/B4 salvo temas de spellslinger/maná grande/robo; un cuerpo grande sin evasión que cuesta 8+ no es wincon (Void Winnower).
- **Arquetipos** (6/12, catálogo F1-F12 con Yawgmoth, Niv-Mizzet, Reyav, Windgrace, Muldrotha y Lathril; pruebas en `tests/test_arquetipos.py` con las listas de `tests/decks/`):
  - Texto normalizado (`roles._text` → `normalize_text`): "another target" = "target", el nombre corto se lee como `~`, "each other player sacrifices" = "each opponent sacrifices". Así Shriekmaw, Hostage Taker y Grave Pact son removal, Fog es protección.
  - Costo efectivo (`effective_cmc`): evoke con ETB (Shriekmaw 2, Solitude 1), flashback caro +1.
  - Perfil del comandante sobre `plan_text`: no lee "protection from Humans", el ultimate de un planeswalker (−7 o menos), los costos de descartar o pagar vida, ni el "you gain N life" de un drenaje. Tema nuevo `permanent_recast` (Muldrotha, Lurrus): resta 0.5 a instants/sorceries que no son counter, protección ni tutor.
  - En B4, una carta que alimenta un tema que el comandante paga (equipo para Reyav) conserva al menos 0.75 de su sinergia.
  - Daño o drenaje repetido a cada rival con sinergia = wincon (Guttersnipe).
  - Una criatura de 8+ que se castea a mano no es haymaker en B3/B4 salvo cheat o maná grande, y el bonus de stax de B4 es solo para piezas de 5 o menos (Lucas, Void Winnower en The Rani). Jugar desde arriba de la biblioteca es robo (Bolas's Citadel, Future Sight).
  - Comandante que no es criatura (`profile["cmd_creature"]`): la protección solo de criaturas (Boots, Greaves) pierde el rol y resta 1.5 (`creature_prot`).
  - Plan de tablero propio (`own_board_plan`: typal, o payoff de voltron/tokens/aristocrats): 1 barrida en el cupo y las barridas simétricas restan 1 (`own_board`).
  - Exiliar cartas de tu cementerio (Necropotence) resta 2 si el comandante cobra cementerio, reanimación o recast (`own_gy`); exiliar el cementerio entero con 3+ recursiones es `self_conflict`.
  - Un tema elegido a mano es plan central: no se recorta en B4.
- **Arquetipos, tanda 2** (6/12, catálogo N1-N8 con Lavinia, Hamza, Jinnie Fay, Sharuum, Zur y Kynaios; `tests/test_arquetipos2.py`):
  - Temas de tipo (`TYPE_THEMES`): un artefacto o encantamiento es enabler de su tema por `type_line`, aunque su texto no lo diga (Battle Mastery para Zur).
  - Velocidad (`instant_speed`): instant, flash (keyword o texto) o habilidad activada de interacción sin "only as a sorcery" (Cast Out, Glen Elendra). Se usa en `why_weak`, `why_better`, motivos, `power_score` y la estimación de bracket.
  - Densidad de objetivos (`scaling_needs`): tutores con filtro (`tutor_finds(card, None)` falso) piden 6 objetivos en el mazo; aventuras (Edgewall) piden 8 cartas con aventura; Skullclamp pide 15 cuerpos.
  - Stax: familia ampliada (triggers apagados, velocidad de conjuro para rivales, Kataki, "artifacts and lands enter tapped", Damping Sphere, exiliar cementerios). Un comandante stax (Lavinia) tiene stax como payoff. `stax_victims`: una pieza simétrica que pega en más del 30 % del propio mazo (60 % si es un impuesto o un límite de "uno por turno") es `self_conflict`.
  - Group hug: el comandante que reparte a "each player/opponent" (Kynaios, Phelddagrif) tiene `wheels` como enabler y payoff; las piezas que cortan el robo restan 2 (`anti_hug`).
  - Perfil: el comandante que busca o devuelve un tipo de carta es payoff de ese tema (Zur, Sharuum); reemplazar tokens (Jinnie) es payoff de tokens; los tipos que el comandante solo crea como token ya no son tribal; "for each creature you control with a +1/+1 counter" no es tokens.
  - Combos (`combos.chain_lines`, `TRIGGER_PAYOFF_RE`): un combo de disparos infinitos (muertes, ETB, LTB, sacrificios) que no gana solo, más una carta del mazo que drena o hace daño por cada disparo (Marionette Apprentice, Blood Artist), es una línea ganadora. Ese payoff es una pieza de apoyo (`Combo.payoff`): para ordenar, si el loop es del comandante la línea cuenta como el loop más media carta (en otros combos el payoff es una carta más), así comandante + 1 + payoff (Sharuum + Metamorph + Marionette Apprentice) va justo después de los comandante + 1 que ganan solos y antes de los de 2 cartas, y el armado la mete por su cuenta con su payoff. Se muestra como «Comandante + 1 carta + payoff».
  - Cupos (`plan_targets` con las cartas del mazo, al analizar): curva ≤ 2.5 con comandante ≤ 3 pide ramp ≤ 8 (10 en B5); 6+ counters (o pillowfort, que cuenta doble) con un comandante que no es wincon bajan la protección a 1; si robar es el plan (payoff de wheels o draw_matters), el comandante no descuenta robo.
- **Listas de referencia** (6/12, Lucas: "quiero que la app me genere listas como la tuya"; `tests/test_referencias.py`): la app arma en B4 los 13 comandantes de `tests/decks/*.txt` y mide cuántos hechizos de la lista a mano elige (coincidencia) y cuánta basura agrega (cartas que la lista a mano no juega, con ranking EDHREC > 8000 y que no vienen de un combo). Los umbrales son lo medido menos un margen: si una regla nueva empeora las listas, no se publica. Con la colección de Lucas pasó de 398/843 a 461/843 y la basura de 101 a 39. Reglas que salieron de ahí:
  - Enablers solo por tipo (`type_only`: artefacto o encantamiento que no dice nada del tema, cualquier criatura para `creature_spells`, cualquier instant/sorcery para `spellslinger`, cualquier permanente para `permanent_recast`) suman 0.4× de sinergia: encajar por tipo no alcanza para entrar. El texto de artefactos/encantamientos solo cuenta como enabler si crea tokens de ese tipo; los payoffs incluyen reducciones de costo y "artifact creatures you control", "for each aura", "enchanted by".
  - B4 también baja: si la popularidad general es menor que el poder por reglas, el poder baja `B4_DOWN ×` la diferencia (la mitad si la carta tiene sinergia ≥ 1). Así relleno desconocido no le gana a staples (antes en B4 la popularidad solo subía).
  - Combos en B3/B4 (`combo_pieces_ok`): las piezas que no son el comandante necesitan puntaje ≥ 5.5 y promedio ≥ 6.5; un combo de cartas malas ya no entra solo por ser combo.
  - Bonus chicos: ramp verde que pone tierras con costo ≤ 3 (+0.4), Talisman/Signet que da 2+ colores de la identidad (+0.6). Hosers de un color (Pyroblast, Red Elemental Blast: solo apuntan a hechizos o permanentes de un color) restan 1.5 (`color_hoser`).
  - Haymaker: una criatura solo cuenta como haymaker si su texto lo es, si el comandante la pone en juego o si es enabler de "big"; las condiciones de "you win the game" (Revel in Riches) no son haymaker.
  - `mld_board` pide un payoff de ataque o stax ≥ 1.5 (o un comandante que hace trampa con el costo).
  - Un comandante que recicla solo tierras (Windgrace) no es tema cementerio/reanimación sino landfall payoff; los tipos básicos de tierra cuentan como enabler de landfall.
  - Cupos de rol: cuentan por `Pick.reasons` (el rol por el que entra la carta), no por todos los roles que tiene.
  - Cartas que no son cartas: Scryfall marca hojas de stickers como legales; `carddb.DECK_TYPES_RE` exige un tipo de carta real.
  - El cache de tags (`tagcache`, la web) guarda también `type_only`.
- **Listas de referencia, segunda vuelta** (6/12, Lucas: "corregir todo"): con todas las cartas disponibles la app llenaba el tema principal (Reyav 59 equipos/auras de 67 hechizos contra 34 a mano; The Rani 31 cartas de goad contra 11) y dejaba afuera staples (Boots, Talismans). Reglas:
  - Calidad en B4 (`Engine._b4_quality`): para escalar la sinergia, el poder por reglas se lleva hasta la popularidad general si esta es menor (`B4_QPOP = 1.0`). Piso 0.4 para lo que alimenta al comandante (`B4_FEEDS_FLOOR`) y 0.7 para el plan central (`B4_CORE_FLOOR`; antes el plan central no se escalaba).
  - Rendimiento decreciente por tema en el relleno (`THEME_CAP = 20`, `THEME_SAT = 1.0`): con 20 cartas de un tema, una más resta su sinergia (hasta 3).
  - `B4_DOWN = 0.8`: el relleno casi no jugado baja más.
  - Stax que no es el plan (`STAX_CAP = 4`): sin payoff de stax en el comandante, desde la quinta pieza que solo es stax resta 1.5 en el relleno (Cursed Totem, Meekstone, Ferocidon).
  - Ganar con la biblioteca vacía (Laboratory Maniac, Jace) no es haymaker: es pieza de combo y entra por el combo.
  - Criaturas de 8+ manás que se castean a mano no entran en B3/B4 (Ulamog en Niv-Mizzet), salvo por combo, si el comandante las pone en juego o si genera mucho maná.
  - Un tema elegido a mano no se escala ni tiene límite por tema.
  - Jugar o devolver tierras del cementerio (Crucible, Ramunap, Splendid Reclamation) es enabler de landfall.
  - Resultado: con la colección de Lucas 475/843 y basura 8; con todas las cartas 306 coincidencias y basura 19 (antes 229 y 115).
- **Prueba a ciegas** (7/12): 6 comandantes y arquetipos nuevos armados a mano desde la colección de Lucas (Nekusar castigo de robo, Chulane valor con criaturas, Hapatra contadores -1/-1, Selvala maná grande, Sisay legendarias, Purphoros tokens + daño). Coincidencia inicial 183/382 (48 %), basura 4. Reglas que salieron:
  - Tema `minus_counters` (contadores -1/-1, wither, infect, persist, proliferate; payoff "whenever you put one or more -1/-1 counters").
  - Tokens de criatura (`themes.tokens.creature_only`): si el payoff del comandante cuenta criaturas que entran (Purphoros), Treasures/Clues/Food no son enablers. Jinnie (reemplaza cualquier token) no cambia.
  - Disparos de lanzamiento (`creature_spells`, `spellslinger`): un hechizo o criatura de costo ≤ 2 vale 0.7× en vez de 0.4× (Chulane roba por cada criatura).
  - Bonus de maná grande: 2.5 como máximo solo para haymakers; un cuerpo grande que no gana (Ancient Stone Idol) suma hasta 1.0.
  - Criaturas de 8+ manás a mano: entra igual una con texto que gana la partida (Craterhoof) si el mazo es ancho (tokens, criaturas, ataque, sacrificio, blink, tribal).
  - Resultado: 187/382 en los ciegos sin empeorar los 13 de referencia (477/843). Las 6 listas están en `tests/decks/` y en la prueba de referencia.
- **Formas de ganar que salen del plan** (7/12, Lucas: "casi todos tienen Thassa's Oracle"): en B3/B4 cada pieza de un combo (salvo el comandante) tiene que servir sola en el mazo (salvo en los combos que usan al comandante, que ya son el plan): sinergia ≥ 1 con el plan o un trabajo propio (`STANDALONE_JOBS`: ramp, robo, interacción, tutor, protección, recursión, stax, wipe). Thassa's Oracle y Laboratory Maniac no son haymakers (ganan solo con lo que vacía la biblioteca). Los combos que no pasan no entran al armar: se ofrecen marcados (`Combo.offplan`, grupo «Otra línea posible en estos colores», hasta `OFFPLAN_SHOWN = 3` que ganan) al final de las alternativas; al analizar, las sugerencias de combos también se marcan en vez de mezclarse. En B5 no cambia nada. Prueba: Thassa's Oracle en 3 de los 19 mazos de referencia como mucho, y Ezuri (Simic de contadores) no recibe Hermit Druid + Oracle.
- **B3 y cEDH medidos con listas a mano** (8/12, Lucas: "medir B3 y cEDH como con B4"; `tests/test_referencias_b3_b5.py`, listas en `tests/decks/b3` y `tests/decks/b5`): la app arma con la colección de Lucas (`tests/real/coleccion.txt.gz`) 5 comandantes en B3 (Krenko, Teysa Karlov, Tatyova, Sai, Syr Konrad), 5 en cEDH (Kess, Tivit, Godo, K'rrik y su Thrasios/Tymna real) y sus 4 mazos Casual en B3. Misma medida que B4 (coincidencia de hechizos y basura = ranking EDHREC > 8000 que la lista no juega y no viene de combo); umbrales = medido − 3 / + 2 por mazo y totales. Antes: B3 99/57, cEDH 138/54, Casual 46/70; ahora 131/17, 165/18, 51/26. Reglas:
  - Popularidad por bracket (`POP_LIFT`, `POP_DOWN`): el relleno genérico casi no jugado baja en B3, B4 y B5 (0.8 × la diferencia, la mitad con sinergia ≥ 1); los staples suben en B4 (0.6) y B5 (0.6), no en B3 (los underdogs con sinergia siguen mandando). `_b4_quality` (poder llevado a la popularidad) escala la sinergia también en B3: plan central con piso `CORE_FLOOR[3] = 0.6` (los Piratas de Brass con 150 opciones), tema genérico `THEME_FLOOR[3] = 0.5`, lo que alimenta al comandante `FEEDS_FLOOR[3] = 0.7`.
  - Familias de temas (`roles.THEME_FAMILY`): artifacts/artifact_tokens/treasure y graveyard/reanimator suman el mayor completo y el resto × 0.3.
  - Perfil: "creature dying causes a triggered ability" es payoff de aristócratas (Teysa Karlov); un payoff de artefactos que es solo "whenever you cast an artifact spell" (`themes.artifacts.cast_only`, Sai) no cuenta tokens ni cartas que no son artefactos, y un artefacto de costo ≤ 2 vale 0.7×; un comandante que crea tokens de criatura con {T}, "whenever" o "at the beginning" (`profile["fodder"]`, Krenko) suma el bonus de outlet gratis de sacrificio.
  - `cedh_power`: `net_fast_mana` (maná en el turno, por menos de lo que cuesta: rocas y dorks con {T}: add sin maná en el costo, auras de tierra, rituales que dan más de lo que cuestan, Spirit Guides) se lleva el +2 de 1 maná y el +1 de 2; lo demás +0.5/+0.3 y sin el plus por barato. `narrow_cheap_removal` (daño 1-3 o -N/-N a criaturas, "toughness ≤", 1-2 de daño a cualquier objetivo) no recibe el +1.2 de interacción barata instantánea. Sin rol, lo barato no suma.
  - Stax que no es el plan (`STAX_CAP`) también en B5.
  - Combos: al elegir la 2.ª/3.ª línea, `(comparte una pieza con otra elegida, …combo_order)`: una línea que solo cambia el final (Consultation + Laboratory Maniac junto a Consultation + Oracle) va después de cualquier línea distinta.
- **¿Dónde va?** (`cardfit.card_fit`): si el análisis usó el hueco para otra carta de la colección pero la carta consultada le gana por `CLEAR_WIN = 1.5` a la más floja que cumple su rol o plan (y supera el piso del mazo), la respuesta es «entra» en lugar de ella.
- Bracket 5: `cedh_power + (poder ajustado por popularidad − poder) + 0.6·sinergia + 0.4 + bonus` (premia maná rápido de verdad, tutores baratos, interacción gratis; castiga lo caro salvo haymakers).
- **bonus de cheat**: si el comandante la pone en juego, se le devuelve la penalidad por costo y se suma `bomb_score` (+1 si es haymaker; ×0.4 si es chica). Criaturas chicas sin rol en comandantes de biblioteca: −2 de sinergia (`cheat_dud`).

---

### Sinergia efectiva y B4

`Engine.score` (B3/B4): sinergia > 2.5 suma la mitad del exceso (temas superpuestos), salvo razones de plan central (`typal*`, `trigger_attacker`, `cheat`, `recur_target`, `mld_board`). En B4, sin plan central, la sinergia se multiplica por `clamp((power − 3.5)/3, 0.4, 1)`, el peso es 1.0 (B3: 1.3) y el poder base sube `B4_POPULARITY (0.6) × (popular_quality − poder)` si la popularidad general es mayor, o baja `B4_DOWN (0.8)` (la mitad con sinergia ≥ 1) si es menor; la sinergia se escala por `_b4_quality` (poder llevado a la popularidad), también en el plan central (piso 0.7). `tools/edhrec_audit.py` compara un armado con la página de EDHREC del comandante (solo diagnóstico).

### Mazos de torneo (`cedh_meta.commander_cards`, `engine.tourney_weights`)

Lee la pestaña *staples* de `edhtop16.com/commander/<nombre>` (parejas: `A / B`, con la barra codificada): las 100 cartas más jugadas con su `playRateLastYear`, y la cantidad de eventos. Caché 7 días en `edhtop16_cmd/`. Confianza = min(1, 0.4 + eventos/40). Peso en `Engine.score`: `TOURNEY_WEIGHT (2.0) × (1 en B5, 0.75 en B3/B4) × playRate × confianza × (0.5 si es staple)`, razón `tournament`. Se ignoran cartas con playRate < 15%. Las pruebas lo apagan con `UNDERDECK_NO_TOURNEY=1` (conftest) e inyectan `profile["tourney"]`.

### Líneas que Spellbook lista por separado (`combos.chain_lines`)
Spellbook no une combos entre sí. `chain_lines` arma dos tipos de línea con piezas del mazo (al analizar) o del pool (al armar). 1) Un auto-molido infinito ("Infinite self-mill": Cephalid Illusionist + Nomads en-Kor) más una criatura que gana con la biblioteca vacía (`ORACLE_RE`: Thassa's Oracle, Laboratory Maniac) da un combo ganador. 2) Un tutor al morir (`DEATH_TUTOR_RE`: Protean Hulk, "total mana value 6 or less") más una línea ganadora hecha solo de criaturas que entran en ese valor da la línea Hulk. Si en el mazo hay un copiador de texto del cementerio (`TEXT_COPIER_RE`: Volrath's Shapeshifter), entra como pieza. Los requisitos nombran las formas de que muera que hay en el mazo: Volrath, Flash, outlet de sacrificio gratis, reanimación. Estas líneas tienen id `chain-…` y no llevan link a Spellbook.

### Comandantes mana sink (`roles.mana_sink`, `combos.with_sinks`)

Líneas `{costo}: efecto` del comandante con maná, sin `{T}`/`{Q}`/costos extra, sin «once each turn», y que no sean solo dar una habilidad o regenerar. `mana_sink` devuelve los símbolos de color que pide la más barata; `mana_pays` mira si el `produces` de Spellbook (colored / colorless / de un color / «mana … can produce») la paga. `with_sinks` devuelve copias de los combos con «Win the game with X's ability (infinite mana)» al frente, así `Combo.wins` es verdadero; el índice compartido no se toca. Se aplica en build, analyze y recommend.

**Mana sinks del mazo** (`roles.winning_sink`): una carta con una habilidad que se activa solo con maná, sin {T} ni límite por turno, y que roba, hace daño, drena o mollea (Faerie Mastermind, Walking Ballista vía sus contadores). `with_sinks(found, cmds, deck_sinks)` convierte un combo de maná infinito que puede pagarla en combo ganador y le suma la carta como pieza (al armar: los 5 mejores sinks del pool; al analizar: los del mazo). Con comandantes de mucho maná (enabler de `big_mana`, Selvala) suman +1 de sinergia (`mana_sink`).

**Lecturas corregidas** (Lucas: "en cEDH me sugiere Ember Swallower"): un sacrificio de tierras no es board wipe; una destrucción masiva de tierras es haymaker solo si cuesta 7 o menos en total contando la activación (`activation_mana`: Ember Swallower = 4 + monstrosity 7, no); las cartas sin costo de maná con suspend (Wheel of Fate, Ancestral Vision) valen suspend N + su costo en `effective_cmc`, no 0; "whenever an opponent discards" no es motor de rivales (Waste Not); el bonus de motor de robo barato exige que el disparo robe o ponga cartas en la mano; "destroy X target artifacts" (By Force) es removal.

**Boca abajo y muertes** (Lucas, Missy): "turn all other creatures face down" (Ixidron) cuenta como board wipe y como enabler de `face_down`; "face-down creatures you control have…" (Etrata) suma +1.5 con comandantes de boca abajo; morbid / "if a creature died this turn" (Reaper from the Abyss) es payoff de aristócratas.

**Outlets gratis** (`roles.free_outlets`): una habilidad cuyo único costo es sacrificar otra criatura (Viscera Seer, Ashnod's Altar), descartar (Wild Mongrel) o pagar vida (Mischievous Poltergeist, Necropotence), sin maná ni {T} ni sacrificarse a sí misma. Si el comandante cobra ese tema (payoff de `aristocrats`, `discard` o `life_loss`), suma +1.5 de sinergia (`free_outlet`).

**Pingers con untappers** (`PINGER_RE`): si el comandante endereza criaturas (enabler de `untap_cmd`: Saryth, Ioreth), las cartas con {T} suman sinergia y las que hacen daño al girarse (Prodigal Sorcerer, Rod of Ruin) +1 más. Con un comandante que solo se endereza a sí mismo (Rowan) no suman.

## Modo A: armar (`Engine.build`)

1. **Pool**: cartas de la colección legales, dentro de la identidad, sin básicas; se puntúan todas.
2. **Combos** (ver abajo): mete 1/2/3 líneas según bracket (B3/B4/B5).
3. **Cupos por rol** (`TARGETS[bracket]`, ajustados por el plan en `plan_targets`): llena el mínimo de cada rol con las mejores, con bonus a ramp barato e interacción instantánea. Límites del bracket (`can_add`): Game Changers, turnos extra (los tutores ya no tienen tope en ningún bracket desde la actualización oficial del 21/10/2025), y **cartas que rompen el propio mazo** (`self_conflict`: hate de no básicas en 3+ colores, hate de cementerio simétrico con recursión propia, y al revés). Las cartas cuyo texto no hace nada acá (`DUD_REASONS`: narrow, cheat_dud, needs_snow) nunca llenan un lugar; los combos las siguen viendo.
4. **Relleno por puntaje**, con rendimientos decrecientes si un rol ya se pasó (+2 sobre el objetivo) y tope de cartas de 6+ (`MAX_TOP`). Las criaturas que el comandante pone gratis no cuentan para ese tope (tienen el suyo: 6 en B5, 18 en el resto) y una bomba mejor reemplaza a la peor.
4a. **Roles del comandante** (`commander_targets`): si el comandante ramp/roba/interactúa/tutorea (`roles_of` o los regex más permisivos de `CMD_ROLE_RE`, porque siempre está disponible), el objetivo de ese rol baja según `CMD_ROLE_CREDIT` (2; 1 en protección y wipes). Se usa al armar y al analizar, y se muestra como nota/fortaleza. Comandantes de maná grande: tope de cartas de 6+ = `MAX_TOP` + 3.
4b. **Reparación de roles**: si al final un rol quedó por debajo del 75 % del objetivo (por ejemplo, al cambiar bombas), entra lo mejor de ese rol en lugar del relleno más flojo. En el cupo de ramp, las rocas que tapean por 2 (Sol Ring, Thran Dynamo) llevan +2.
5. **Tierras** (`rec_land_count`, la misma cuenta al analizar): base por bracket (37/36/30) menos 1 si la curva < 3, < 2.5, menos 1 cada 3 dorks/rocas de 1-2 manás (hasta 4), más 4 si el plan es de tierras (landfall en el comandante o elegido). Mínimo 32 (27 en cEDH). Las bombas "gratis" no cuentan en la curva.
5b. **Densidad que escala** (`scaling_needs`, `unmet_need`): una carta que cobra por algo que el mazo no tiene (equipo con menos de 8 portadores, "for each creature" con menos de 15 criaturas o generadores de tokens, "Swamps you control" con menos de 8, devoción, descarte rival) se cambia por el mejor hechizo que no tenga ese problema. Al analizar, tampoco se sugieren.
6. **Base de maná** (`_manabase`): duales y fetches valen más en 2+ colores (+1 si la tierra tiene dos tipos básicos del mazo: la encuentran las fetches, así una dual original le gana a una filter land o a Tainted Field); las que entran tapeadas restan (más en B4/5), pero no las shock (pagás 2 vidas); tierras con utilidad o sinergia suman. Una fetch que no encuentra ningún tipo de la identidad (`fetch_types`) o una tierra con condición que el mazo no cumple (`land_condition_met`: Aether Hub sin energía, Spire of Industry sin 10 artefactos) no entra. Completa con básicas según los símbolos de maná.
0. **Fijadas y excluidas** (`build(must=, never=)`, 7/12): las excluidas salen del pool (tampoco cuentan para combos); las fijadas entran primero con `forced_by="fijada"`, aunque no estén en la colección o rompan el límite del bracket (queda en `violations`), y ningún paso las saca (bombas, recorte por tierras, 5b). Las fijadas fuera de identidad o ilegales no entran y se avisa en `notes`. La UI las guarda en `localStorage` por comandante (`ud_pins:<comandante>`).
6b. **Fuentes de color** (`manabase.py`): `color_needs` = fuentes que pide cada color según la segunda carta más exigente (pips × valor de maná, tabla `need_for` adaptada de Karsten a 99 cartas; el comandante siempre cuenta); `color_sources` = tierras (fetches solo para los colores que encuentran en el mazo) + básicas + 0.5 por roca/dork de ≤ 2. `rebalance_basics` mueve básicas del color que sobra al que falta (sin dejar corto al donante). `check`/`notes` van a `DeckResult.mana` y a las debilidades del análisis. En mazos de un color no hay nada que balancear.
7. **Mejoras**: cartas que no tenés que superan por +1 a las 15 más flojas (hasta 40; la UI filtra por precio `price_usd` de Scryfall).
8. **Cartas en otros mazos** (`AppState.deck_usage`): con la carpeta de Archidekt guardada (`extra.archidekt_folder`, caché de 30 min compartida con Proxies), suma las copias que usan los otros mazos (no el del mismo comandante). `free_only` arma con una `Collection` que solo tiene las copias libres; si no, las cartas sin copia libre salen con `in_decks` y, si la política de proxies lo permite (`proxy_ok`), con `proxy="shared"`. `proxies.with_proxies` suma al pool (al armar y al analizar) las duals originales que no tenés, marcadas `proxy="dual"` (en el análisis, en `swaps[].in`). `usage.proxies` cuenta ambas.
9. **Goldfish** (`goldfish.py`, en `api.run_goldfish`, una vez por armado o análisis): 1000 partidas con semilla fija; mulligan de Londres con el primero gratis (se queda con 2-5 tierras), una tierra por turno (las que entran giradas dan maná al turno siguiente), ramp de ≤ 3 (rocas, dorks, buscar tierras) apenas alcanza, comandante con colores (`castable`). Mide mulligan, tierras jugadas por turno, 4 fuentes en T3, screw (< 3 tierras en T4), flood (≥ 9 tierras en las primeras 17 cartas), turno del comandante y piezas de combo vistas (solo y con un tutor como comodín de una pieza). No castea robo ni tutores.

### Combos (`Engine.combo_value`, `combo_order`, `pick_alternatives`)
- Busca en **toda** la colección con el índice offline (si no está cargado, cae a la API con las 600 mejores cartas).
- Filtra: infinitos, permitidos por el bracket (`bracket.combo_allowed`: en B3 nada de infinitos de 2 cartas ni turnos infinitos), y que todas las piezas estén en tu colección/identidad.
- **Orden** (`combo_order`): `(no gana, piezas a robar, no usa comandante, −valor)`. "Piezas a robar" = cartas que no son el comandante + requisitos genéricos de Spellbook (`requires`, por ejemplo "a creature with persist").
- **Valor** (`combo_value`): `7·gana + 2·infinito − 4·(tamaño−2) − w·costo + 0.35·puntaje medio + 4·usa comandante − 0.8·tiene requisitos − 1.5·cada requisito genérico` (w = 0.45; 0.8 en cEDH). Costo = maná de las piezas que tienen que estar en campo + maná que pide la ejecución.
- Segunda y tercera línea: penaliza compartir piezas con las ya elegidas (un removal no corta todo).
- **Alternativas**: hasta 6 líneas cortas (≤ 2 piezas) y 4 de 3+, "distintas" (no la misma base con una pieza cambiada). Se muestran agrupadas por `Combo.group`.
- `Combo.wins` = produce ganar, que pierdan, daño/pérdida de vida infinita, combate infinito, turnos infinitos, mill infinito, tokens con prisa infinitos o criaturas infinitamente grandes.

---

## Modo B: analizar (`Engine.analyze`)

1. `api.analyze`: si el texto es un link de mazo de Archidekt lo baja (`archidekt.fetch_deck`). `collection.parse_deck` devuelve cartas + comandantes nombrados (`[Commander…]`, sección Commander). Si no hay, `detect_commanders` (identidad que cubre el mazo; desempata por identidad exacta y por estar primero/último).
2. **Plan del mazo** (`add_deck_themes`, si no elegiste temas): además de los temas del comandante, los que la lista misma construye: un tema de dos lados con 5+ payoffs, 2+ enablers y 8+ cartas, o una acción que el mazo repite (goad con 8+ enablers). Pesan menos que los del comandante (0.5/0.75) y aparecen como nota («Plan del mazo…»). Puntúa el mazo y los candidatos de la colección.
3. Interpreta tus motivos (`motives.interpret`) y suma los roles que declares.
4. Roles, tierras, curva, cartas en plan, combos (incluidos, a una carta, y **los mejores de la colección**), bracket estimado, violaciones de B3/B4.
5. **Protegidas** (no se sugiere sacarlas): comandantes, cartas con motivo, cartas que tu motivo nombra, piezas de combo, piezas de líneas casi completas cuya pieza faltante tenés en la colección, tutores restringidos que encuentran una pieza de combo (`tutor_finds`).
6. Las 10 más flojas no protegidas, con `why_weak`, y un **cambio sugerido** desde la colección. El puntaje es una heurística, así que sugerir sacar algo exige pruebas (frenos generales, probados en `test_suggested_swaps_are_sane` sobre todos los mazos de referencia):
   - **Mismo trabajo**: el reemplazo comparte un rol según este comandante (`pick_roles`; romper tierras es su propio trabajo, `mld`). Si la carta no tiene rol, solo se cambia por otra del mismo tema y del mismo lado enabler/payoff (`same_job`); si además es muy jugada (rank ≤ 1500), no se sugiere sacarla.
   - **El reemplazo tiene que funcionar acá**: nunca se ofrece algo marcado `cheat_dud`, `narrow` o `needs_snow`, ni algo que rompa el mazo (`self_conflict` con la cantidad real de tierras no básicas de la lista), ni algo contra el plan (`anti_plan`, salvo para llenar el cupo de barridas).
   - **Margen**: +1.5 de puntaje; +3 si la carta es probada (Game Changer o rank EDHREC ≤ 1500) o si ya cumple un rol dentro del plan; y una probada solo sale por algo con `power` igual o mayor.
   - **Staples** (rank ≤ 300: Sol Ring, Swords, Top…) solo se cambian por otro staple (Mana Vault por un Signet en cEDH).
   - **Finishers del plan** (haymaker con sinergia, como Armageddon en Winota) nunca se sugieren sacar.
6b. **Categorías flojas** (`Engine._category_offers`, Lucas 11/12): por cada rol de `CATEGORY_ROLES` (robo, ramp, interacción, tutor, protección, wipe, wincon) el estado contra el objetivo del bracket y el plan: `floja` (faltan 2 o más), `justa` (falta 1) o `bien`. En las flojas, ordenadas por lo vacías que están, las opciones son cartas de la colección "buenas": puntaje ≥ promedio del mazo, `power` ≥ `CATEGORY_POWER` (5.5), probadas (rank ≤ 1500) o con sinergia ≥ 1, costo efectivo ≤ `CATEGORY_MAX_CMC[_CEDH]`, sin regalar recursos, sin romper el mazo, dentro de Game Changers y tutores del bracket; en robo además `real_draw` (motor o 2+ cartas, no cantrips/loots/Top) y en wincon sinergia ≥ 2. Cada opción entra solo por una carta floja (rol conocido, sinergia ≤ 0, puntaje ≤ promedio − 0.75, no protegida/probada/GC/PW/haymaker/torneo/EDHREC, sin rol escaso ni elegido, no interacción instantánea), con candidato ≥ floja + 1.5, a lo sumo 2 de costo más, sin ser más débil y respetando lo que cuenta el comandante. Una fila por categoría (2 si faltan 5 o más), `MAX_GAP_ROWS` = 4 en total, hasta 3 opciones por fila. Si la categoría tiene la mitad o menos de lo que pide, puede usar la carta de una mejora opcional (y esa mejora se descarta). `deck_verdict` arma el veredicto: "está bien" si no hay categorías flojas, cortes de B3, problema de tierras ni ilegales.
   - Frenos extra en los cambios: una carta con sinergia ≥ 1.5 solo sale por otra con igual o más sinergia y las mismas razones de plan (`plan_of`).
7. En Bracket 3, `_bracket3_cuts`: Game Changers de más (los de menor puntaje), destrucción masiva de tierras, turnos extra de más y una pieza (la más floja) de cada combo no permitido, cada una con reemplazo de la colección del mismo rol (una básica si es tierra).

### Frenos de los cambios (Lucas: "que no me recomiende pavadas": mejor no sugerir nada que sugerir algo dudoso)
- Protegidas: piezas de combos del mazo y cartas nombradas en los requisitos o pasos de un combo del mazo (Apprentice Necromancer en la línea de Hulk).
- Un counter se cambia por un counter, un removal por removal.
- Un motor de robo ("whenever", "at the beginning of": Dark Confidant) no se cambia por un robo de una vez (Brainstorm).
- Nada que cueste más de 2 manás más que la carta que sale (salvo haymaker por haymaker).
- Una carta del plan (sinergia ≥ 1.5) solo sale por otra con más sinergia.
- **Comandante caro** (5 o más de valor de maná, sin ser de maná grande): el límite de curva baja 0.2 por cada maná arriba de 4 (hasta −0.4: Missy en B4 pide ≤ 2.7), y el pase de curva mira cartas de 4 o más (no 5). El pase de curva solo cambia por algo que hace **todo** el trabajo de la carta (Relic of Sauron, ramp y robo → Deadly Dispute) y nunca saca un finisher del plan (wincon con sinergia) por debajo de cEDH; en el pase principal, ese finisher solo sale por otra wincon (Lucas, Missy 6/12: "el Reaper es de bracket 4").
- **Cambios por cupo** ("Al mazo le falta tutor"): nunca sacan un finisher (wincon), un haymaker, una carta que juegan las listas de torneo del comandante ni una carta sin rol entendido (esas se preguntan, no se cortan); solo sacan cartas con puntaje bajo el promedio del mazo. Un trabajo cuenta como "elegido" (no se toca) si tiene 3 o más cartas y al menos el doble de lo que pide el bracket, contando las cartas que entran por los cambios (Lucas, cEDH 6/12).
- **cEDH**: nunca se sugiere una carta de 5 o más de valor efectivo que el comandante no ponga en juego.
- Un **finisher** (wincon: Craterhoof, Reaper from the Abyss) solo sale por otro finisher, en todos los brackets; `why_weak` lo presenta como finisher, no como "sin rol claro".
- En B3, el **plan de juego** se calcula sin los combos que rompen los cortes obligatorios (así no dice "gana con Consultation + Oracle" mientras sugiere sacar Consultation).
- Una carta que hace un rol **y** además el plan (Ixidron: wipe que deja criaturas boca abajo para Missy; Reaper from the Abyss: removal con morbid en aristócratas) solo sale por otra que comparta esa razón de plan, también en el pase de curva (Lucas, Missy 6/12).
- Nunca entra por un cambio una carta marcada contra el plan (`anti_plan`, `own_gy`, `own_board`, `creature_prot`) en lugar de una que no lo está, ni una que necesita una densidad que el mazo no tiene (`unmet_need`).
- Los cambios por un rol que falta no sacan cartas de un trabajo que el mazo eligió (3 o más de stax, tutores, interacción, robo o ramp).

- **Medición con los mazos reales de Lucas** (`tests/test_analisis_real.py`, `tests/real/`: 14 mazos de Archidekt + su colección, cada uno en B3/B4/B5). `VARA` guarda la nota a mano (bueno/dudoso/malo) de cada cambio visto y `VARA_CORTES` la de cada reemplazo de corte de B3. Bloquean la publicación: ningún cambio `malo` vuelve a salir, se conservan al menos `MIN_BUENOS` buenos, y los invariantes valen en todos los mazos y brackets. Medido: en el bracket propio de cada mazo, de 82 cambios (28 buenos / 26 dudosos / 28 malos) a 51 (29 / 22 / 0); en los otros dos brackets, 31 buenos / 69 dudosos / 0 malos. Al agregar una regla, correr `tests/test_analisis_real.py` y calificar a mano los cambios nuevos.
- Tope de cambios: `MAX_SWAPS` = 6 mejoras opcionales por análisis (ordenadas por ganancia), más como mucho `MAX_GAP_ROWS` = 4 de categorías flojas, que van primero.
- Frenos generales nuevos (pase principal y de curva): `stronger` (nunca sale una carta con más de 1.0 de `power` que la que entra), `answers_less` (removal de criaturas → solo removal de criaturas, `hits_creatures`; respuesta real → nunca solo un rebote, `only_bounces`), `gifts` (nunca entra algo que alimenta a los rivales, `feeds_opponents`, salvo tema wheels), `one_shot_for_engine` (un planeswalker cuyo + hace el trabajo solo sale por un permanente que lo repite), stax solo por un stax igual o más fuerte, `keeps_count` (si el comandante cuenta un tipo de criatura, `counted_body`), y una barrida que respeta el propio tablero (`spares_own`) no sale por una que no.
- Pieza del plan sin rol: solo sale por otra sin rol, de la misma familia (`card_family`), con al menos 0.5 más de sinergia y 1.0 más de `power`. Los haymakers y las wincons del plan nunca se cambian.
- Cambios por cupo: la carta que sale tiene sinergia ≤ 0, puntaje ≤ promedio − 0.75 y ≤ candidato − 1.5, no es más fuerte que el candidato, no es interacción instantánea, ni `big_mana_payoff`, ni planeswalker, ni Game Changer; el candidato cuesta a lo sumo 2 más y, salvo que el comandante lo haga trampa, menos de 6 (5 en cEDH). El motivo empieza con «Aporta X, que es lo que le falta al mazo». Si al mazo no le queda ninguna carta de ese trabajo (0 tutores), puede tomar la carta de una mejora simple del pase principal (mismo rol, no barrida ni instantánea: Dreadbore → Plaguecrafter pasa a Dreadbore → tutor). Un trabajo "elegido" cuenta también las cartas que entran por los cambios (un hatebear cambiado por otro sigue siendo elegido).
- Reemplazos de cortes de B3 (`_bracket3_cuts`, `fits`): comparten un rol (no wincon/stax/mld), no cuestan más de 1 extra, misma familia, sin `anti_plan`/`own_gy`/`anti_hug`, mismos frenos de arriba; si no hay ninguno, el corte va sin reemplazo.
- Los flags contra el plan (`anti_plan`, `creature_prot`, `anti_hug`, `own_gy`, `own_board`, `mld_offplan`, `self_hate`) ahora se aplican también en B5.
- Lectura de cartas (`roles.py`): removal que no cuenta si solo apunta a lo propio, devuelve la carta o es "blocking it"; removal por daño "equal to", boca abajo y "sacrifices the rest"; los modos al azar no dan roles; roles que salen solo de ultimates (−6 o más), de pagar vida o de "when this creature dies" no cuentan, salvo tutor (Academy Rector, Arena Rector: morir se elige con un outlet o un bloqueo); buscar un tipo de criatura (Forerunners, Goblin Matron) es tutor de criatura que solo encuentra ese tipo o changelings (`tutor_finds`, `tutor_kind`); sacrificar una tierra como costo no es ramp; "cards named" no es tutor. `effective_cmc`: costo alternativo pagado, activadas caras (+N en no criaturas), split/Rooms por la mitad barata.

**Motores de maná para comandantes mana sink** (`MANA_ENGINE_RE`, `profile['sink']`): enderezar todas las tierras o permanentes, duplicar maná, abaratar activaciones (Wilderness Reclamation, Seedborn Muse, Training Grounds) suma +1.5 de sinergia (`sink_engine`) con Thrasios, Tasigur, etc.

**Gratis condicional** (`CONDITIONAL_FREE_RE`): "raid", "if you attacked", "if you control a <tipo>", metalcraft… no cuentan como gratis (ni en `effective_cmc` ni en `cedh_power`). Fierce Guardianship ("if you control a commander") sí.

### Curva y plan de juego (`gameplan.py`)
- B4: −0.4 por cada maná de valor efectivo por encima de 3, hasta −1.2. No aplica a haymakers, a cartas que pone el comandante ni a mazos de comandantes que hacen mucho maná.
- Analizar: `CURVE_MAX` = 3.6 / 3.1 / 2.4 (B3/B4/B5), +0.8 con comandante de maná grande. Si la curva está por encima, aparece una debilidad y hasta 3 cambios de cartas de 5+ (sin sinergia fuerte, no staples ni protegidas) por otra del mismo rol que cueste 2 menos y puntúe igual o más.
- `game_plan()` (al armar y al analizar) arma el resumen "Plan de juego": cómo gana (combo ganador o finishers), velocidad (ramp barato y rápido, y el turno aproximado en que se arma la línea más rápida, contando el costo de cada pieza), con qué lo encuentra (tutores, robo) y con qué lo protege (protección, counters). En B4/B5 también lista las cartas sin rol ni relación con el plan. Si son más de 8, avisa que puede ser un plan que la app no detecta.

### Explicaciones (`explain.py`)
- `DeckResult` guarda lo que vio el armado: `scored` (todas las cartas puntuadas), `profile`, `identity`, `max_top`.
- `why_in(pick, res)`: por qué entró (`forced_by`: cupo de rol, sinergia, calidad, combo, tierra), qué hace (`pick_roles`), plan (temas), razones especiales (haymaker, cheat, narrow…), underdog y desglose del puntaje (`score_line`: calidad propia + sinergia + ajustes, con `quality_notes`). Tierras: colores gratis (`free_colors`), tapeada, utilidad. Va en cada carta de `serialize_build` como `explain`.
- `why_not(name, res, engine)` (ruta `POST /api/why_not`, usa el último armado guardado en `AppState.last_build`): no existe (busca por prefijo), es legal, identidad, no la tenés, reglas del bracket (Game Changers, tutores, turnos extra, MLD en B3), nieve, tierras filtro/tapeadas, rol y plan, puntaje contra la más floja de su rol que entró, tope de cartas de 6+.
- UI: el hover muestra «Por qué está» debajo de la imagen; el modal lo repite; la pestaña Mazo tiene el cuadro «¿Por qué no está…?».

`api.analyze` corre el análisis tres veces (B3, B4, B5) y devuelve `plans[b] = {swaps, weakest, cuts, roles, violations}`; la UI muestra el plan del bracket que elijas («¿A qué bracket lo querés llevar?»).

### Motivos (`motives.py`)
Diccionarios de palabras por rol (español e inglés) y regex de combo/meta/gusto/presupuesto. Devuelve `{roles, linked, reply, kind}` con `kind` ∈ `discusión`, `acuerdo`, `anotado`. Se guardan en `settings.json` por combinación de comandantes.

---

## Recomendar comandantes (`recommend.py`)
Para cada comandante propio (y las 10 mejores parejas de partners + parejas que ganan torneos): calidad media de las 62 mejores cartas, cobertura de roles, cartas en plan, poder del comandante, maná rápido, tutores, combos (de las 590 mejores) y, en B4/5, fuerza en torneos (EDHTop16). Cada métrica se pasa a percentil entre tus comandantes y se pondera según `WEIGHTS[bracket]`. Underdog = sin presencia en torneos (B5) o rank EDHREC > 2000.

---

## Versión web

- **Build** (`tools/build_web.py OUT`): base de Scryfall reducida (`data/cards.jsonl.gz`), todos los combos (`data/combos.json.gz`, una línea por combo con `c` cartas, `z` zonas, `cmd`, `t` requisitos, `p` resultados, `d` pasos, `m` maná, `mv`, `pre`, `b`, `id`), torneos (`data/edhtop16.json`), el motor zipeado (`py.zip`), Pyodide 0.26.4 (copiado del paquete npm, no de un CDN), la lectura de las cartas ya hecha (`data/tags.json.gz`, ver `tagcache.py`), la UI con pantalla de carga y `?v=timestamp` para que los celulares no usen archivos viejos.
- **Runtime** (`worker.js`): carga Pyodide, monta IDBFS en `/data` (colección, motivos y ajustes persisten en el navegador), baja los datos con progreso, carga combos offline (~150 MB de RAM en CPython; los textos largos quedan en bytes hasta mostrarse) y expone `handle()` → `router.route()`. Después de cada POST sincroniza IDBFS.
- **Lectura de links** (`carddb._web_get`): XHR sincrónico desde el worker a través de un *relay*. Orden: el puente que configure el usuario (`/api/proxy` → env `UNDERDECK_PROXY`), el puente de Underdeck (`DEFAULT_BRIDGE`, el Worker de Lucas: `underdeck-puente.lucassantiagodominguez.workers.dev`), después los relays públicos `PUBLIC_RELAYS` (allorigins, codetabs; solo GET). Recuerda el último que funcionó. Sin probar contra los relays reales desde el entorno de desarrollo (la red de ahí los bloquea): probado con un relay simulado en Playwright.
- **Puente propio** (`web_src/cloudflare-worker.js`): proxy `?url=` solo hacia deckbox.org, archidekt.com, backend.commanderspellbook.com y edhtop16.com, y solo para el origen de la web.
- **CORS** (por qué hace falta el puente): Scryfall permite cualquier origen; Archidekt solo localhost:3000; Spellbook solo su sitio; Deckbox y EDHTop16 no mandan cabeceras.

### Publicación
- `.github/workflows/pages.yml`: en cada push a `main`, cada lunes 09:17 UTC (datos frescos) y a mano (*workflow_dispatch*). Python 3.12 + Node 20 → `build_web.py _site` → GitHub Pages.
- A veces un push no dispara el workflow: en ese caso, Actions → «Publicar web» → *Run workflow*.
- La dirección lleva **U mayúscula**: `/Underdeck/`.

### Escritorio y combos
Al cargar la base, la app de escritorio baja en segundo plano `data/combos.json.gz` del sitio (renovado cada semana) y lo usa como índice offline. Mientras tanto, o si no hay internet, usa la API de Spellbook (600 cartas).

---

## Desarrollo

- Correr local: `python -m commander_builder` (agregá `--celu` para servir en la Wi‑Fi; o usá los `iniciar_*`). Variables útiles: `COMMANDER_BUILDER_CACHE` (carpeta de caché), `UNDERDECK_CARDS` (archivo de cartas a usar).
- **Batería de pruebas** (`python -m pytest -q`, ~2,5 min). Corre sola en cada publicación: **si falla, la web no se publica**.
  - `tests/test_collection.py`, `tests/test_decklists.py`: CSV, BOM, exportaciones de Archidekt/Moxfield/MTGA, detección del comandante.
  - `tests/test_understanding.py`: qué entiende de cartas y comandantes (ramp vs. filtros, tutores, haymakers, Atla, Brass, tribal, Selvala, Judith) y que el comandante cambie el valor de una carta.
  - `tests/test_builds.py`: mazos armados con una colección que tiene **todas** las cartas, para 7 comandantes de referencia (incluye Winota) × B3/B4/B5: 100 cartas, singleton, identidad, reglas del bracket, tierras, roles mínimos, sin costos de nieve, combo que gana en B4/B5, curva jugable, y lo propio de cada uno (Atla: bombas; Brass: piratas; Selvala: criaturas grandes y baratas; Judith: aristócratas; Kiki-Jiki: combo con él mismo), máximo 2 destrucciones masivas de tierras, y que **todo cambio sugerido** al analizar cada mazo cumpla los frenos de arriba.
  - Necesitan la base de Scryfall (`~/.commander-builder/oracle-cards.jsonl.gz` o `UNDERDECK_CARDS`) y los combos (`UNDERDECK_COMBOS`); sin eso se saltean.
  - `tests/test_analisis_real.py`: el modo análisis medido con los mazos reales de Lucas (ver «Frenos de los cambios»).
  - `tests/test_referencias.py` (B4) y `tests/test_referencias_b3_b5.py` (B3, cEDH y los mazos Casual de Lucas): el armado medido contra listas hechas a mano.
  - **Cada bug nuevo que aparezca se agrega primero como prueba** y después se arregla.
- Probar la web local: `python tools/build_web.py /tmp/web --cards … --combos … --edhtop16 … --pyodide …` y servir esa carpeta con `python -m http.server`.
- Agregar entendimiento de cartas: casi todo está en regex de `roles.py` (roles, temas, tribal, cheat, haymakers). Preferir reglas generales a casos por nombre.
- Paquete de escritorio: `git archive --format=zip --prefix=underdeck/ -o underdeck.zip HEAD`.

### Cortes elegidos por el jugador (`Engine.replacements`, ruta `POST /api/replace`)
Lucas (8/12): en Analizar, la lista completa con Dejar / Sacar / Reemplazar. `replacements(deck, carta, …, exclude)` puntúa la colección con el perfil del mazo (como `analyze`) y ordena por niveles: 0 = mismo rol y misma parte del plan (o el corte no tenía plan), 1 = mismo rol o, si no tenía rol, misma parte del plan, 2 = solo plan, 3 = nada en común, 4 = cambio peor por los frenos del análisis (`answers_less`, `gifts`, `one_shot_for_engine`, barrida de un lado por una total, `keeps_count`). Dentro del nivel: puntaje + parecido (mismo tipo +1, costo ±1 +0.5, fuente de maná que tapea por otra +1.5 en ramp, instantánea por instantánea +0.5, −0.6 por cada maná de más pasado 1). Respeta Game Changers, cEDH ≤ 4, `self_conflict`, `unmet_need` y `DUD_REASONS`. «Dejar» usa `/api/keep` con un motivo fijo. La UI guarda marcas y cambios en `localStorage` (`ud_edit:<comandantes>`), arma la lista editada (`editedList`) y la puede volver a analizar. `analyze` devuelve `deck_list` y `commander_names` para eso.

### Bracket (`bracket.py`)
Reglas según la actualización oficial del 21/10/2025: sin tope de tutores en ningún bracket (los tutores eficientes son Game Changers). B3 mantiene máx. 3 Game Changers, sin destrucción masiva de tierras, máx. 1 turno extra y sin infinitos de 2 cartas (más estricto que la guía oficial, que habla de combos tempranos). `estimate_reasons` explica el bracket estimado con las cartas que lo definen y lo que falta para cEDH.

### Proxies (`proxies.py`)
`POLICIES`: `owned` (por defecto desde el 9/12/2026, regla de la mesa de Lucas: las 10 duals originales, `ORIGINAL_DUALS`, y cualquier carta con al menos una copia propia), `duals` (la regla anterior) o `all`. `proxy_ok(nombre, política, copias_propias)`. Lo que falta y no se puede proxear va a `buy_list` con precio. `by_deck` = por mazo, las cartas de `print_list` que juega (la UI filtra y copia por mazo). La política se guarda en `extra.proxy_policy`; un `duals` guardado antes del cambio (sin `extra.proxy_policy_v2`) se lee como `owned` (`AppState.proxy_policy`).

### Fecha de los datos
`build_web.py` escribe `data/version.json` (`{"date": ...}`) y la UI lo muestra al pie del panel; en escritorio sale de la fecha del archivo de Scryfall en caché (`/api/state` → `data_date`). Si un lunes fallan las pruebas, la web queda con la fecha vieja y se nota.

## Limitaciones conocidas
- La lectura de cartas es por regex: puede equivocarse con textos raros; los motivos del jugador sirven para corregirla.
- `mana_value_needed` y las zonas vienen de Spellbook; el costo de armar un combo es una aproximación.
- La web necesita ~400 MB de RAM libres (celulares muy viejos pueden fallar).
- Los links de colección en la web dependen del puente de Cloudflare (Worker `underdeck-puente` en la cuenta de Lucas; si se cambia, actualizar `carddb.DEFAULT_BRIDGE`). Para editarlo: dash.cloudflare.com → Workers & Pages → underdeck-puente → Edit code (el código está en `web_src/cloudflare-worker.js`).

## River Song y Tawnos (8/12/2026)

Lucas: «no entiende a River Song, me arma cualquier cosa»; «a Tawnos tampoco». Reglas generales (`tests/test_plan_online.py`):
- `enabler_text`: los verbos de un disparo de los rivales («whenever an opponent scries, surveils, or searches») y las keywords propias del comandante (haste) no son su plan (River dejaba de ser mazo de cementerio; Tawnos de ataque).
- Temas nuevos `opp_search` (lo que hace que los rivales busquen/scryeen/surveileen: Field of Ruin, Path, Eager Construct; es plan central como goad, `OPPONENT_ACTION_THEMES`) y `bottom` (comandantes que roban desde abajo: scry, cementerio → fondo, Spell Crumple; no «the rest on the bottom» de los dig spells).
- Daño igual al poder **propio** del comandante no es tema `big_power`.
- Comandante que copia o usa habilidades de artefactos → `artifacts` con `abilities`: un artefacto con disparo o activada que no sea de maná vale como pieza (k = 1.0), una roca simple como antes.
- Temas elegibles nuevos: storm, mill a rivales, infect, superfriends (por tipo), group slug, vehículos.
- Capa online: `edhrec_meta.py` (ver tabla de módulos).

## Time Pirates: Malcolm + Tana en cEDH (9/12/2026)

Lucas armó a mano la lista de torneo «Time Pirates» con su colección (reportes/time_pirates en el proyecto). La app encontraba las dos líneas principales, pero metía relleno genérico y no usaba repuestos. Reglas generales (`tests/test_time_pirates.py`, datos de EDHTop16 fijos en `tests/real/edhtop16_malcolm_tana.json`):
- **Repuestos de combo** (`combo_spares`, `COMBO_SPARES = {5: (2, 4)}`): para cada combo elegido, otros combos de `ok` con la misma cantidad de cartas y **una** pieza no-comandante cambiada. La pieza nueva entra con `forced_by = "repuesto de combo"` (hasta 2 por línea y 4 en total, solo B5). Se guardan en `DeckResult.spares` y `why_in` los explica. No se muestran como «otras líneas».
- **Líneas con mesa** (B5): en la elección de la 2.ª y 3.ª línea, la clave es `(necesita mesa, comparte piezas) + combo_order`. «Necesita mesa» = `hard_prereqs > 0` y no usa al comandante.
- **Claves y ausentes de torneo** (B5, `Engine.score`): con `playRate ≥ TOURNEY_KEY (0.6)` suma `TOURNEY_KEY_BONUS (1.5)` (razón `tourney_key`). Con `playRate < 0.1`, confianza ≥ 0.8 (`tourney_confidence`), sinergia < 1 y que no sea tierra, resta `TOURNEY_ABSENT_PENALTY (1.0)` (razón `tourney_absent`). Sin datos de torneo no cambia nada, así que las varas B3/B4/B5 de las pruebas no se mueven.
- **Reemplazos para lo que no tenés** (`Engine.stand_ins`, `DeckResult.stand_ins`, API `stand_ins`, pestaña Mejoras, informe): fuente = `tourney_rates` en B5 y, si no hay, `edhrec_rates` de las cartas con sinergia propia. Recorre las cartas que no tenés con ≥ 50% (torneo) o ≥ 40% (EDHREC), sin tierras y hasta 15. Para cada una busca: (1) un combo «casi» (`find_combos(...)["almost"]`) con esa carta y un combo tuyo igual con una sola pieza distinta, que pasa a ser el reemplazo; (2) si no, la carta tuya con mejor puntaje (primero las del mazo) que comparta trabajo (`stand_in_job`: roles + counter/removal), sea del mismo tipo (`same_kind`; flash cuenta como instantáneo) y cueste a lo sumo 1 más. Cada carta tuya cubre a una sola, y si no hay nada lo dice.

## «Sin rol» que sí tenían rol (9/12/2026)

En el Thrasios de Lucas el plan de juego marcaba como «sin rol» a Bloom Tender, Faeburrow Elder y Malcolm, y en Malcolm/Tana a Wall of Roots, Arbor Elf, Carpet of Flowers, Preordain y Final Fortune. Lo prueba `tests/test_sin_rol.py`, y se arregló con reglas generales:
- Ramp (`ROLE_PATTERNS["ramp"]`): «{T}: For each …, add» (con palabra de habilidad, como «Vivid —»); un contador sobre sí misma como costo («Put a -0/-1 counter on this creature: Add»); «{T}: Untap target land/Forest»; «add X mana».
- `narrow_parts`: el texto tribal que cuenta o dispara sobre la propia carta («whenever one or more Pirates you control», «for each Elf on the battlefield») no es estrecho si la carta es de ese tipo. Malcolm hace Treasures solo y Priest of Titania da al menos {G}.
- Análisis: un permanente que da maná todos los turnos (un Signet, Malcolm) no se cambia por un ritual de una vez (Dark Ritual), igual que un planeswalker no se cambia por un hechizo que hace lo mismo una vez (`one_shot_for_engine`).
- `gameplan`: los hechizos de turno extra (`bracket.is_extra_turn`) y los cantrips de 1 maná con scry o «look at the top» y «draw a card» (`gameplan.cantrip`) no cuentan como «sin rol». Esto no les da el rol de robo, así que no cambia los cupos al armar.

## Batería ciega y datos primero (15/12/2026)

Lucas: «estamos trabajando mazo por mazo, carta por carta». Diagnóstico: casi no hay cartas con nombre en el código, pero
cada caso nuevo se arreglaba con otra regla de texto o perilla de peso, medida solo contra comandantes ya conocidos.

- **Batería ciega** (`tests/blind/`, `tests/test_bateria_ciega.py`, `tools/bateria_ciega.py`): 62 comandantes que las
  reglas nunca vieron, armados en B4 con la colección de Lucas y medidos contra una copia congelada de su página de
  EDHREC (`tools/blind_snapshot.py fetch` la renueva). Dos grupos: *ajuste* (los que se miran al arreglar) y *control*
  (elegidos al azar, no se miran uno por uno). Un cambio vale si mejora en los dos. Métricas: cartas clave del comandante
  que Lucas tiene y entran; cartas oscuras fuera de la página; porcentaje fuera de la página; líneas de combo propias
  del comandante ofrecidas y armadas. Se mide con datos (como online) y solo con reglas (offline).
- **Carta fuera de la página** (`score`, solo al armar): si el comandante tiene página en EDHREC y la carta no está, la
  sinergia que leen las reglas queda en la mitad (un cuarto si además casi nadie la juega). Al analizar tus mazos no se
  aplica: ahí es tu elección.
- **Temas de EDHREC** (`apply_edhrec_tags`): los temas que usan los mazos del comandante (mill, clones, Myr…) entran al
  plan como un tema aprendido; un tribal que leyeron las reglas y nadie arma se descarta (Volo).
- **Combos**: con igual cantidad de piezas, primero la línea del propio comandante.

Medido (clave / oscuras / fuera): ajuste 0.795/95/0.36 → 0.835/28/0.28; control 0.736/103/0.36 → 0.786/22/0.28.

Segunda tanda (15/12): se apagó uno por uno cada empujón general del puntaje y se midió en la batería. El castigo por
curva en B4, el bono a piezas de stax y el bono a haymakers tapaban cartas clave del comandante: ahora la curva no
castiga cartas que están en la página del comandante con sinergia, y stax/haymaker pesan como el resto de la sinergia
fuera de la página (`keep`). Medido: ajuste 0.835/28 → 0.873/17, control 0.786/22 → 0.838/12 (clave/oscuras), curva
media igual (2.55). Los demás (Talismanes, ramp verde de tierras, Pyroblast, hechizos en Muldrotha) no cambian nada en
la batería y se dejaron. Scryfall Tagger (`tools/tagger_audit.py`) es demasiado amplio para dar roles; sirve de auditoría.

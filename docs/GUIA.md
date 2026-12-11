# Underdeck: guía de uso

Underdeck arma y analiza mazos de Commander usando **tu colección**. Elige las cartas por lo que hacen (texto Oracle, rol en el mazo, sinergia con el comandante y eficiencia). La popularidad general solo pesa un poco, para no dejar afuera staples que las reglas no entienden bien (Lightning Greaves, Chaos Warp); nunca baja a una carta poco jugada. Por eso aparecen *underdogs* (⭐): cartas poco populares que en ese mazo rinden.

No usa IA paga ni servicios con costo. Todo el "razonamiento" son reglas escritas en el código.

---

## 1. Dónde se usa

| Versión | Cómo se abre | Lee links de Deckbox/Archidekt |
|---|---|---|
| **Web** (celu o PC) | https://lucassantiagodominguez.github.io/Underdeck/ | Sí, a través del puente de Underdeck (ver 7) |
| **Escritorio** (Windows/Mac) | `iniciar_windows.bat` / `iniciar_mac.command` (necesita Python 3.10+) | Sí, directo |
| **PC sirviendo al celu** | `iniciar_para_celu_windows.bat` / `iniciar_para_celu_mac.command`, abrir en el celu la dirección que muestra | Sí |
| **Todo en Android** | Termux + `bash iniciar_android.sh` | Sí |

La web corre el mismo motor que la app de escritorio, dentro del navegador. La primera vez baja unos 30 MB (motor, cartas, combos); después queda guardada. La lectura de las cartas viene hecha, así que el primer mazo sale en un par de segundos. Tu colección queda guardada **solo en ese navegador**: no se sube a ningún servidor.

Para tenerla como app en el celu: Chrome → ⋮ → «Agregar a la pantalla principal».

---

## 2. Cargar tu colección (☰ Colección)

Podés combinar varias fuentes. Si una carta aparece en dos fuentes, se cuenta una sola vez (se toma la cantidad mayor).

- **Link** de Deckbox (`deckbox.org/sets/…`) o de tu colección de Archidekt. Lee todas las páginas: tarda un par de minutos (una colección de 8.000 cartas en Deckbox, unos 3 minutos en la web). ⟳ la vuelve a leer.
- **Subir archivo**: CSV de Deckbox, Archidekt o Moxfield, o un TXT tipo `1 Sol Ring`. Acepta archivos sin extensión y con BOM (los que genera Excel).
- **Pegar**: «…o pegá la lista / el contenido del CSV». Útil en el celu cuando el selector de archivos no deja elegir el CSV (por ejemplo, si Google Drive lo convirtió en Hoja de cálculo).

---

## 3. Elegir comandante y bracket

- Buscá el comandante por nombre (por defecto muestra solo los que tenés). **Partner** es opcional.
- **Plan del mazo**: debajo del comandante aparecen los temas que Underdeck detectó (marcados). Al analizar un mazo, también detecta el plan de la lista misma (por ejemplo goad o clues aunque el comandante no lo diga) y las sugerencias lo respetan, en el bracket que elijas. Tocá un tema para sumarlo o sacarlo (por ejemplo *treasures* en Mr. House): el armado y el análisis van a buscar cartas de esos temas. «volver a lo detectado» deshace tus cambios.
- **Bracket**:
  - **3**: máx. 3 Game Changers, sin destrucción masiva de tierras, máx. 1 carta de turno extra, sin combos infinitos de 2 cartas (el comandante cuenta como carta), sin combos de turnos infinitos. Tutores sin límite: Wizards sacó esa restricción el 21/10/2025 (los tutores más fuertes ya son Game Changers).
  - **4**: solo la banlist.
  - **5 (cEDH con tu colección)**: mismas reglas que 4, pero premia maná rápido, tutores, interacción barata, combos compactos; 27–30 tierras.

---

## 4. Armar un mazo

Tocá **Armar mazo**. Tarda unos segundos (en la web, ~10 s).

Pestañas del resultado:

- **Mazo**: arriba, los roles (cuántas cartas de cada uno contra el objetivo del bracket) y la curva de maná. Abajo, las 100 cartas con imagen, agrupadas por tipo. **Pasá el mouse por una carta** (o tocala en el celu) para ver **por qué está**: si entró a cubrir un rol, por sinergia, por calidad o por un combo; qué hace; cómo encaja con el plan del comandante; y de dónde sale su puntaje (calidad propia + sinergia + ajustes). En las tierras explica qué colores da gratis, si entra tapeada y si hace algo más.
- **¿Por qué no está…?** (en la pestaña Mazo): escribí cualquier carta y te dice por qué quedó afuera: no la tenés, no es de tus colores, la prohíbe el bracket, no tiene un rol claro, no encaja con el plan, o su puntaje no alcanza contra la más floja de su rol que sí entró (y por qué esa suma más). Filtros por rol, ⭐ underdogs y Game Changers. *Copiar lista* (para Archidekt/Moxfield) y *Descargar reporte*.
- **Combos**: los combos que metió, con la imagen de cada pieza, en qué zona tiene que estar, qué logra, qué necesitás antes, maná necesario y el paso a paso. Abajo, **«Otras líneas que podés armar con tu colección»**, agrupadas en *Comandante + 1 carta*, *2 cartas*, *3 cartas*, cada una diciendo qué tendrías que sumar al mazo.
- **Cartas «sin rol»** (en el plan de juego, desde el 9/12/2026): ya no aparecen como «sin rol» los dorks que dan maná según tus colores (Bloom Tender, Faeburrow Elder), Wall of Roots, Arbor Elf, Carpet of Flowers, las criaturas cuyo texto tribal se cuenta a sí mismas (Malcolm es Pirata y hace Treasures solo; Priest of Titania es Elfa), los cantrips de 1 maná (Preordain, Opt, Ponder) ni los turnos extra.
- **Mejoras**: arriba, **«Cartas clave que no tenés, y con qué las cubrís»**: lo que más juegan las listas de tu comandante (EDHTop16 en cEDH, sus cartas propias de EDHREC en el resto) y no está en tu colección, con la carta tuya que hace ese trabajo. Si es pieza de un combo, la que cumple el mismo papel en la misma línea (Leyline of Transformation → Arcane Adaptation); si no, la mejor carta tuya con el mismo trabajo, del mismo tipo (un instantáneo por un instantáneo, un dork por un dork) y que cueste a lo sumo 1 más. Si no tenés nada parecido, lo dice. Debajo, cartas que **no** tenés y que más subirían el mazo, con su precio (Scryfall, en dólares) y un filtro «Precio por carta» (hasta US$ 1, 5, 20 o 50) que muestra lo que mejor sube el mazo en ese presupuesto y cuánto suma en total.

### Fijar, excluir y cartas de tus otros mazos

- **📌 Fijar o excluir cartas** (debajo del bracket): escribí una carta y tocá **Siempre** (entra sí o sí, aunque no la tengas o se pase del límite del bracket; en ese caso te avisa) o **Nunca** (no entra ni como pieza de combo). Se guardan por comandante. También podés tocar una carta del mazo armado y elegir **Sacar y rearmar** o **Fijar y rearmar**, o, en «¿Por qué no está…?», **Meter y rearmar**.
- **Cartas en otros mazos**: si cargaste tu carpeta de Archidekt (en Analizar, ¿Dónde va? o Proxies), al armar la app marca las cartas cuya única copia ya está en otro mazo tuyo («🖨 Thrasios») y arriba cuenta cuántas son. Como tenés una copia real, tu mesa acepta un proxy en uno de los dos mazos (regla del 9/12/2026), así que pueden entrar igual. El mazo del mismo comandante que estás rearmando no cuenta. Con **Solo cartas libres** arma usando solo las copias que no usa ningún otro mazo.
- **Duals originales como proxy**: al armar y al analizar, las 10 duals originales (Underground Sea, Volcanic Island…) cuentan como disponibles aunque no las tengas, porque tu mesa las acepta como proxy. Salen marcadas «🖨 proxy» y arriba aparece «🖨 N proxies».
- **Fuentes de color** (debajo de la curva): cuántas fuentes de cada color tiene el mazo (tierras, básicas, fetches que encuentran ese color y media por cada roca o dork barato) contra las que conviene tener para castear a tiempo lo que más pide (una de 2 manás con {B}{B} pide ~22 fuentes negras; el comandante siempre cuenta). Al armar, las básicas se reparten según eso y no solo por la cantidad de símbolos; si aun así falta, aparece un aviso. Los números son una guía adaptada de las tablas de Frank Karsten a mazos de 99.
- **Cómo arranca**: la app juega el mazo solo 1000 veces (mulligan con el primero gratis, una tierra por turno, ramp barato apenas puede) y dice cuántas manos van a mulligan, cuántas partidas se quedan cortas de tierras o se inundan, cuántas tienen 4 fuentes de maná en el turno 3, para qué turno baja el comandante (contando los colores) y en qué porcentaje viste todas las piezas de un combo para el turno 6 (solo y contando un tutor). Es una guía: no castea robo ni tutores.
- **🂠 Mano de prueba**: siete cartas al azar del mazo, con Robar una, Mulligan y Mano nueva.
- **📋 Para Archidekt**: copia la lista con categorías por rol (`1x Sol Ring [Ramp]`, el comandante como `[Commander]`); Archidekt las respeta al importar.

### Cómo elige los combos

**Plan de juego**: al armar y al analizar, un recuadro resume cómo gana el mazo (el combo o los finishers), más o menos desde qué turno puede armar su línea más rápida, con cuántos tutores y robos la encuentra, con qué la protege, y (en Bracket 4 y 5) qué cartas no le aportan al plan. En Bracket 4 las cartas de 4 o más manás tienen que valer el turno que cuestan. Si la curva queda alta para el bracket (más de 3.6 en B3, 3.1 en B4 o 2.4 en B5), la app lo marca y sugiere cambiar cartas caras por otras que hagan todo lo mismo por 2 manás menos. Si tu comandante cuesta 5 o más (Missy cuesta 6), el resto del mazo tiene que ser más barato: el límite baja hasta 0.4. Los finishers del plan (Reaper from the Abyss en Missy) se quedan en Bracket 3 y 4; en cEDH sí puede sugerir algo barato. Los cambios sugeridos son conservadores: mejor no sugerir nada que sugerir algo dudoso. Nunca saca una carta que hace funcionar un combo del mazo, cambia un counter solo por otro counter, un motor de robo (Dark Confidant) solo por otro motor, no mete algo mucho más caro, y no saca stax (o tutores, interacción…) cuando el mazo claramente eligió jugar varios. Con comandantes que gastan maná en su habilidad (Thrasios), las cartas que enderezan tierras o permanentes (Wilderness Reclamation, Seedborn Muse) suman. Los hechizos gratis con condición (raid: "si atacaste") ya no cuentan como gratis. La app también une combos que Commander Spellbook lista por separado. Un auto-molido infinito (Cephalid Illusionist + Nomads en-Kor) más Thassa's Oracle cuenta como combo ganador. Protean Hulk busca esa línea al morir (criaturas de hasta 6 de valor de maná en total), y si tenés Volrath's Shapeshifter la app la suma como forma de usarla. Las formas de hacer morir a Hulk que tenga tu mazo aparecen en los requisitos. Lo mismo vale para las cartas del mazo: un mana sink que roba o hace daño (Faerie Mastermind, Walking Ballista) convierte un combo de maná infinito en una victoria, y con comandantes que generan mucho maná (Selvala) suma puntos. Los outlets gratis (sacrificar, descartar o pagar vida sin maná: Viscera Seer, Wild Mongrel, Mischievous Poltergeist) valen más en los mazos cuyo comandante cobra eso (Judith, Anje, Rowan). Los pingers (Prodigal Sorcerer) valen más con comandantes que enderezan criaturas (Saryth, Ioreth). Si tu comandante tiene una habilidad que podés activar una y otra vez pagando maná (sin girarse ni sacrificar nada: Thrasios, Tasigur, Kenrith), un combo de maná infinito que pueda pagarla cuenta como combo ganador: «Ganás con la habilidad de Thrasios (maná infinito)». Los combos con condiciones de mesa ("cuatro Elfos en juego", "cuatro criaturas con defender") solo se eligen si el mazo tiene más o menos el doble de esas cartas; las condiciones raras (devoción, una criatura de poder 5) restan puntos. Con la misma cantidad de piezas gana la línea más limpia, aunque no use al comandante (Thoracle + Consultation antes que Tasigur + Mind Over Matter + cuatro encantamientos). Un combo ganador cuenta como wincon, así que no se rellena el cupo con wincons flojas. Una wincon tiene que ganar de verdad: una criatura grande cuenta solo si puede conectar (vuela, arrolla, prisa, imbloqueable…), no un 6/6 sin evasión como Uro; un drenaje de una sola vez (Gonti's Machinations) o un +1/+1 a todo el equipo (Stampede Driver) no cuentan. Mira los colores: maná incoloro infinito no paga {G/U}{G/U} de Tasigur. En Bracket 3 siguen sin entrar los infinitos de 2 cartas.

En Bracket 3 y 4 un combo entra solo si usa a tu comandante o si cada pieza sirve sola en tu mazo (si te toca sin la otra, igual hace algo con tu plan). Por eso Thassa's Oracle + Demonic Consultation no aparece en todos los mazos azules: los combos que no salen del plan se muestran aparte como «Otra línea posible en estos colores», para que decidas vos. En Bracket 5 (cEDH) entran como siempre.

Busca en **toda** tu colección todos los combos conocidos de Commander Spellbook (≈125.000), incluso los oscuros. Después los ordena así:

1. Los que **ganan la partida** (daño/pérdida de vida infinita, combate infinito, tokens con prisa infinitos, etc.) antes que los infinitos que no ganan solos.
2. **Comandante + 1 carta**.
3. **2 cartas** (y comandante + 2).
4. **3 cartas**.
5. Dentro de cada grupo: más barato de armar, sin requisitos raros, y que las piezas sean buenas por sí solas.

Si el combo pide algo genérico además de las cartas con nombre (por ejemplo "una criatura con persist"), eso cuenta como una pieza más.

Cantidad de combos que mete: 1 en Bracket 3, 2 en Bracket 4, 3 en Bracket 5. Si mete más de uno, prefiere líneas que **no compartan piezas**, para que un solo removal no corte todo: una línea que comparte una pieza con otra ya elegida va después de cualquier línea distinta.

**cEDH, desde el 9/12/2026 (Time Pirates, Malcolm + Tana):**

- **Piezas de repuesto**: las listas de torneo llevan varias cartas que cumplen el mismo papel en su línea principal (cuatro formas de hacer Pirata a Reckless Fireweaver). Underdeck hace lo mismo: si en tu colección hay otra versión de un combo del mazo con una sola pieza cambiada (Maskwood Nexus o Arcane Adaptation en lugar de Volatile Claws), mete hasta 2 repuestos por línea y 4 en total. En «Por qué está» dice «Es pieza de repuesto del combo…».
- **Líneas que necesitan mesa armada van después**: un segundo o tercer combo que pide algo en juego antes (cinco criaturas sin mareo para Aggravated Assault + Cryptolith Rite) va detrás de cualquier línea que funciona sola, salvo que use a tu comandante.
- **Cartas clave de torneo**: si tu comandante tiene muchas listas en EDHTop16, lo que juega el 60% o más de ellas suma +1.5 extra (Final Fortune, Simian Spirit Guide), y una carta genérica que casi ninguna juega (menos del 10%) y no tiene sinergia con tu comandante resta 1 (Propaganda, Meekstone, Suspend). Un underdog con sinergia de verdad nunca resta por esto.

---

### Bracket 4: optimizado

En B4 los staples probados ganan su lugar: además del texto de la carta, pesa más el ranking general de EDHREC (lo jugada que es en todo Commander, nunca la del comandante): sube a los staples y baja un poco el relleno casi no jugado, sobre todo si no tiene sinergia real con tu comandante. Encajar con un tema solo por tipo (cualquier artefacto en un mazo de artefactos) suma poco; los combos de B3/B4 tienen que estar hechos con cartas decentes. Tampoco llena el mazo con un solo tema: pasadas unas 20 cartas de un tema, sumar más vale menos que un staple (Swiftfoot Boots, un Talisman), y entre cartas del tema prefiere las que se juegan. La calidad se controla con 19 listas armadas a mano (13 de referencia y 6 de una prueba a ciegas): si un cambio hace que la app arme peor esos mazos, no se publica. Protección: equipos y hechizos que salvan una carta, todo el tablero, lo que vuelve al morir y lo que hace que tus hechizos resuelvan; también la que protege a un tipo de criatura si tu comandante es de ese tipo (General's Enforcer con Mr. House). Una carta floja no entra solo por encajar con un tema genérico; sí entran las piezas chicas que son el plan (los atacantes de Winota, los Piratas de Brass, lo que el comandante pone gratis). En B3 los underdogs siguen mandando. Underdeck tampoco mete cartas que rompen tu propio mazo: Back to Basics o Blood Moon con una base de tres colores, Grafdigger's Cage junto a tu propio Reanimate, destrucción masiva de tierras si tu mazo no gana desde la mesa, o cartas cuyo texto acá no hace nada. Los rituales (Dark Ritual, Lotus Petal) no cuentan como ramp fuera de cEDH. La sinergia de EDHREC del comandante empuja sus cartas clave y enseña su plan (ver más abajo).

### Bracket 3 y cEDH: medidos con listas a mano

Como con B4, se armaron a mano listas con tu colección y la app se compara contra ellas: en B3 Krenko (goblins), Teysa Karlov (aristócratas), Tatyova (landfall), Sai (artefactos) y Syr Konrad; en cEDH Kess, Tivit, Godo, K'rrik y tu Thrasios/Tymna. Tus cuatro mazos Casual sirven de segunda vara para B3. Si un cambio hace que la app arme peor esas listas, la web no se publica. Lo que cambió (diciembre 2026):

- **El relleno casi no jugado también baja en B3 y cEDH**: una carta genérica (sin sinergia con tu comandante) que casi nadie juega no es un underdog, es relleno. Entre las piezas del plan (los Goblins de Krenko, los Piratas de Brass) primero van las que se juegan: un Goblin que solo es Goblin vale menos que Lightning Greaves. En B3 no se suben los staples: los underdogs con sinergia de verdad siguen entrando. En cEDH los staples sí suben, como en B4.
- **Temas que se pisan cuentan una vez**: un generador de Treasures es "artefactos", "tokens de artefacto" y "treasures" a la vez; un auto-molido es "cementerio" y "reanimar". Ahora suma el tema más fuerte completo y el resto un poco.
- **Comandantes que se entendían mal**: Teysa Karlov (duplica los disparos de muerte) ahora es aristócratas; Sai (cuando lanzás un hechizo de artefacto) solo cuenta artefactos que se lanzan, no generadores de Treasures, y los artefactos baratos valen más; un comandante que hace tokens de criatura una y otra vez (Krenko) quiere outlets de sacrificio gratis (Goblin Bombardment, Ashnod's Altar).
- **cEDH**: maná rápido es maná ya, por menos de lo que cuesta (Sol Ring, dorks, Talismans, Lotus Petal, Dark Ritual). Wayfarer's Bauble, Goldhound, Strike It Rich o Prying Blade ya no cuentan como un Mox. La interacción barata que suma es la que frena cualquier combo: Shock, Disfigure o Fungal Infection (solo matan criaturas chicas) ya no reciben ese plus. Lo barato que no hace nada (Ornithopter, Spellbook) tampoco. Las piezas de stax que no son el plan valen menos pasadas 4, igual que en B4.
- **Líneas distintas de verdad**: si mete más de un combo, una línea que comparte una pieza con otra va después de cualquier línea distinta. Consultation + Oracle, Consultation + Laboratory Maniac y Consultation + Jace son una sola línea con tres finales.

Resultado con tu colección (cartas de la lista a mano que la app también elige / relleno casi no jugado que agrega): B3 de 99 / 57 a 131 / 17, cEDH de 138 / 54 a 165 / 18, tus mazos Casual de 46 / 70 a 51 / 26. B4 no cambió.

### Mazos de torneo del comandante

Al armar o analizar, Underdeck mira en EDHTop16 qué cartas juegan los mazos de torneo de tu comandante (y en qué porcentaje). Esas cartas suman puntos con peso moderado: hasta +2 en Bracket 5 y +1.5 en 3/4, la mitad si es un staple genérico, y menos si el comandante tiene pocas listas. La sinergia propia sigue mandando, así que los underdogs siguen entrando. En «Por qué está» aparece «La juega el 98% de los mazos de torneo de…». No usa Moxfield (no deja leer sus mazos desde programas).

**EDHREC del comandante** (desde el 8/12/2026, pedido de Lucas: «primero buscar online y después completar con las reglas»): Underdeck mira la página de EDHREC de tu comandante (la de tu bracket: upgraded en B3, optimized en B4, cedh en B5; si tiene pocas listas, la general) y toma solo la **sinergia** de cada carta, es decir cuánto más la juegan los mazos de ese comandante que otros mazos de sus colores. Sol Ring no cuenta: está en todos lados. Sirve para dos cosas: las cartas clave del comandante suman puntos (hasta +3, menos si hay pocas listas; en cEDH mandan los torneos) y, si muchas de esas cartas comparten un tema que el texto del comandante no dice, ese tema pasa a ser parte del plan (por lo que hacen las cartas, nunca por su tipo). Las reglas eligen el resto y siguen trayendo underdogs. En «Por qué está» aparece «Es de las cartas propias de… en EDHREC». Sin conexión arma solo con las reglas.

## 5. Analizar un mazo

Pestaña **Analizar un mazo**: pegá el **link de un mazo de Archidekt** (`archidekt.com/decks/…`), elegí un mazo de tu carpeta de Archidekt («Ver mazos»), o pegá la lista.

El comandante se reconoce así, en este orden: la etiqueta `[Commander]` que pone Archidekt al exportar, una sección «Commander» (Moxfield, MTGA), el comandante elegido a la izquierda si está en la lista, y si no, el comandante legal cuya identidad cubre todo el mazo (prefiriendo el que está primero o último en la lista). Se ignoran sideboard, maybeboard y líneas `SB:`; se limpian los códigos de edición, foil (`*F*`) y etiquetas (`[Ramp]`).

Te muestra:

- **Bracket estimado**, con **«¿Por qué Bracket N?»**: qué cartas lo definen (Game Changers, destrucción de tierras, turnos extra, combos de 2 cartas) y cuánto le falta para cEDH. Sirve para la charla con la mesa. Y qué habría que sacar para cumplir 3 o 4.
- **Fuentes de color** y **Cómo arranca**, igual que al armar.
- **Fortalezas y debilidades**: roles por encima/debajo del objetivo, tierras, curva, cuántas cartas trabajan con el plan del comandante, y mensajes especiales para comandantes que ponen criaturas en juego gratis (Atla Palani) o que reviven un tipo (Admiral Brass).
- **Combos en el mazo**, **combos a una carta que ya tenés**, y **«Los mejores combos de tu colección para este comandante»** (los que no están en el mazo, con qué sumar).
- **¿A qué bracket lo querés llevar?**: tres propuestas, **Bracket 3, 4 o 5 (cEDH)**. Cada una tiene sus propios cambios sugeridos desde tu colección y sus cartas más flojas, porque cada bracket valora distinto (en cEDH pesan la velocidad, el maná rápido y los tutores; en 3 y 4, la sinergia con el plan). La de Bracket 3 además dice **qué hay que sacar para cumplir las reglas** (Game Changers de más, destrucción de tierras, turnos extra, combos infinitos de 2 cartas) y con qué reemplazarlo. Arranca mostrando el bracket elegido a la izquierda.
- **Cartas protegidas**: nunca sugiere sacarlas, y dice por qué (comandante, pieza de combo, tutor que busca una pieza de combo, o tu motivo).

### Tu lista completa: dejar, sacar o reemplazar

Debajo de las sugerencias aparece **todo el mazo**, agrupado por tipo. En cada carta:

- **✓ Dejar**: la marcás como elegida a propósito. No te la vuelvo a sugerir sacar (queda guardada para ese comandante, igual que un motivo).
- **✕ Sacar**: la saco y pongo lo mejor de tu colección para ese lugar: primero algo que haga el mismo trabajo (una roca por una roca, un removal de criaturas por otro, una pieza del plan por otra), parecido en costo y tipo, y respetando los mismos frenos de las sugerencias (no cambia un Snuff Out por un Counterspell ni por algo que les regala cartas a los rivales). Si no hay nada, pone una básica.
- **⇄ Reemplazar**: te muestro hasta 5 opciones de tu colección, con por qué cada una, y elegís.

Tus elecciones van a **«Tus cambios»**, donde podés elegir otra opción o deshacer. Las sugerencias de la app también tienen **«Aplicar este cambio»**. Al final: **📋 Copiar lista con mis cambios** (para pegar en Archidekt o Moxfield) o **Analizar de nuevo con mis cambios**. Los reemplazos usan el bracket que elegiste en «¿A qué bracket lo querés llevar?» y no repiten una carta que ya pusiste en otro cambio.

### Subir de bracket

**Lo que ya hace el comandante cuenta.** Si el comandante ya da ramp, robo, interacción o tutor (aunque sea con un costo o una condición, como el robo de Xyris o el maná de Selvala), el objetivo de ese rol baja (2 menos; 1 en protección y wipes). Al armar y al analizar aparece un aviso, por ejemplo «Xyris ya da robo: el mazo necesita 2 menos».

Cada propuesta (B3, B4, B5) empieza con un **veredicto** y las **categorías** del mazo (robo, ramp, interacción, tutores, protección, wipes, wincons) contra lo que ese bracket y el plan piden: ✓ bien, ≈ justo, ⚠ flojo.

- **Si el mazo está bien**, lo dice («Tu mazo está bien para Bracket 4… No hace falta cambiar nada») y no propone cambios. Las mejoras de eficiencia (lo mismo, pero mejor o más barato) quedan aparte, plegadas, como **opcionales**.
- **Si una categoría está floja**, la muestra con las mejores cartas de tu colección para ese trabajo, empezando por la más vacía (0 de 4 tutores antes que 8 de 10 de robo). Solo propone cambios **en el lugar de cartas flojas**: bajo el promedio del mazo, que no son del plan y que hacen un trabajo que te sobra. Nunca corta piezas del plan, finishers, staples, ni cartas que la app no entiende (esas se preguntan). Uno por categoría, dos si falta mucho (2 de 10 de robo), cuatro como mucho en total. En cada cambio podés elegir entre hasta 3 opciones.
- **Solo cartas buenas para el trabajo**: al menos del nivel promedio de tu mazo, eficientes, y probadas o con sinergia real con tu comandante. En robo, solo **ventaja de cartas de verdad** (motores como Rhystic Study o Skullclamp, o robar 2 o más): nada de cantrips (Mind Stone, Opt), loots (Faithless Looting) ni filtrado (Sensei's Top). Las wincons que ofrece salen del plan del comandante.
- Si falta algo pero no hay ninguna carta floja para sacar, te muestra igual las mejores opciones y te dice que para sumarlas tendrías que sacar algo que sí cumple un rol. Si no hay nada de calidad en tu colección, también lo dice.

### Cómo decide qué sugerir sacar

Sugerir sacar una carta exige pruebas, no solo un puntaje un poco más alto:

- El reemplazo tiene que hacer **el mismo trabajo** (ramp por ramp, stax por stax). Si Underdeck no entiende para qué está una carta, no te dice que la saques: la lista en «cartas flojas» para que le expliques.
- Nunca te ofrece una carta cuyo texto **no hace nada en ese mazo** (por ejemplo, una que abarata Dinosaurios en un mazo de Humanos).
- Una carta muy jugada necesita un reemplazo **claramente** mejor, y los staples (Sol Ring, Swords to Plowshares, Sensei's Top…) solo se cambian por otro staple (Mana Vault por un Signet en cEDH).
- Los **finishers del plan** (Armageddon en Winota) no se sugieren sacar.
- Una **pieza del plan** solo se cambia por otra que haga la misma parte del plan (un wheel por otro wheel).
- Cuando al mazo le falta algo (tutores, interacción…), Underdeck no saca para eso un finisher, un haymaker, una carta que juegan las listas de torneo de tu comandante, ni una que no entiende: solo cartas flojas (bajo el promedio del mazo) de un trabajo que te sobra.
- Un finisher (Craterhoof) solo se cambia por otro finisher. Las piezas de combo nunca se sugieren sacar, salvo en Bracket 3 cuando el combo no está permitido; ahí el plan de juego ya no cuenta ese combo.
- En cEDH no te sugiere nada que cueste 5 o más, salvo que tu comandante lo ponga en juego.
- Lo mismo con una carta que hace un rol **y** además el plan: Ixidron es board wipe y deja criaturas boca abajo para Missy, así que solo sale por otro wipe que haga eso, no por Cyclonic Rift. Reaper from the Abyss (morbid) es removal y además cobra las muertes en un mazo de aristócratas.

- **Medido con tus mazos** (diciembre 2026): se analizaron tus 14 mazos de Archidekt en Bracket 3, 4 y 5, y cada cambio sugerido se revisó a mano como bueno, dudoso o malo. Antes, en el bracket de cada mazo, salían 82 cambios: 28 buenos, 26 dudosos y 28 malos. Ahora salen 51: 29 buenos, 22 dudosos y ningún malo. Si una regla nueva vuelve a sugerir un cambio malo, la web no se publica.
- Como mucho **6 cambios** por análisis (y como mucho 2 para llenar un rol que falta): la idea es traerte cosas que no habías considerado, no rehacer tu mazo.
- Nunca sugiere sacar una carta **claramente más fuerte** que la que entra, ni cambiar un removal de criaturas por uno que no mata criaturas, ni una respuesta real por un rebote.
- No cambia una carta por otra que **les regala recursos a los rivales** (Howling Mine, Selvala), salvo que tu mazo juegue a eso.
- Un **planeswalker** que hace el trabajo en cada turno no sale por una carta que lo hace una sola vez, y un cupo que falta (ramp, tutores) nunca se llena sacando un planeswalker.
- Si tu comandante **cuenta criaturas** (Arabella con las de poder 2 o menos), el cambio mantiene la cuenta. Una barrida que respeta tus criaturas no sale por una que las mata.
- En Bracket 3, la carta que se ofrece en lugar de un corte obligatorio tiene que hacer lo mismo, costar a lo sumo 1 más y ser del mismo tipo de carta. Si no hay ninguna así en tu colección, te dice solo qué sacar.

### Tus motivos

En las cartas que sugiere sacar (cambios sugeridos y cartas flojas) podés tocar **«Explicar por qué la juego»** y escribir tu razón. Underdeck:

- La guarda (por comandante) y no vuelve a sugerir sacarla.
- Si nombrás otra carta del mazo («combo con Protean Hulk»), protege las dos.
- Si nombrás un rol («stax», «protege al comandante», «ramp»), la cuenta en ese rol.
- Si por el texto la ve distinto, te lo dice («Ojo: por el texto yo la veo como X»).
- Si en tu colección hay algo claramente mejor para ese mismo trabajo, te lo sugiere.
- Si el motivo es tu mesa o gusto personal, manda tu criterio.

Podés editar o deshacer el motivo cuando quieras.

---

## 6. Recomendar comandantes

Pestaña **Comandantes**: rankea los comandantes que tenés (y parejas de partners) según lo bien que quedaría el mazo **con tu colección**, en el bracket elegido. Dos listas:

- **Probados**: en Bracket 4/5 suma resultados reales de torneos cEDH (EDHTop16).
- **⭐ Underdogs**: comandantes poco jugados que con tus cartas quedan fuertes.

Cada uno muestra cartas clave, temas detectados, roles flojos y sus mejores combos. Tarda unos 30 segundos en la web (más en el celu); abajo de las pestañas va mostrando por qué comandante va.

### ¿Dónde va esta carta?

Pestaña **¿Dónde va?**: escribís una carta (cualquiera, la tengas o no) y la app la prueba en cada mazo de tu carpeta de Archidekt con las mismas reglas que «Analizar un mazo». Usa el bracket que tenga cada mazo en Archidekt (o el que elijas). Para cada mazo dice:
- **Entra**: mejora el mazo, y te dice qué carta sacarías y por qué.
- **Encaja, pero no mejora**: le sirve al plan, pero no le gana con claridad a nada (te muestra con cuál competiría).
- **No le sirve**, **Ya la tiene** o **Fuera de colores**.

Arriba va el veredicto: «Vale la pena en…» solo si entra en algún mazo; si no, te dice que no la recomienda. También dice qué tan buena es la carta sola (mejor que el X% de las cartas de Commander). Los mazos de Archidekt se leen una vez y se recuerdan 30 minutos, así que preguntar por varias cartas seguidas es rápido.

La app ahora también lee las acciones nuevas que se explican entre paréntesis en las habilidades que se disparan o se activan (recruit, connive, explore, investigate, Food…). El paréntesis de las palabras clave fijas (vuela, ward, kicker) se sigue ignorando. Las cartas que cobran con lo que hacen los rivales (Rhystic Study, Esper Sentinel, The Queen of Dale) valen más, porque las alimentan tres jugadores; en cEDH, todavía más si son baratas. También valen más en cEDH las criaturas baratas que roban todos los turnos (Dark Confidant) y los clones baratos (Phantasmal Image); robarle una criatura a un rival para siempre (Volatile Stormdrake, Control Magic) cuenta como interacción.

### Proxies

**Proxies en tu mesa** (regla de tu grupo desde el 9/12/2026): por defecto, **las duals originales** (Underground Sea, Volcanic Island, Tropical Island, Scrubland, Badlands, Bayou, Plateau, Savannah, Taiga, Tundra) **y cualquier carta de la que tengas al menos una copia real**, para compartirla entre mazos. Esas van a la lista para imprimir; las que no tenés en ninguna copia van a **«Copiar lista para comprar»**, con el precio de cada una y el total aproximado. También podés elegir «solo duals originales» (la regla anterior) o «cualquier carta».

**Por mazo**: con el selector «Todos los mazos» elegís uno y ves solo sus cartas, y arriba cuántas hay que proxiar para ese mazo (las duals que no tenés y las cartas cuya copia real comparte con otros mazos), con **Copiar las de este mazo**. Ejemplo: en Time Pirates (Malcolm + Tana) salen Volcanic Island, Tropical Island y Taiga, y Force of Will, Kiki-Jiki y las demás que ya están en tus otros mazos.

Pestaña **Proxies**: cruza tu colección con todos los mazos de tu carpeta de Archidekt (y listas pegadas, separadas por `---`). Para cada staple (Game Changer o top 1000 de EDHREC), cada carta que usan 2 o más mazos tuyos y cada carta de un mazo que no tenés muestra cuántas copias **tenés**, cuántas usan tus mazos **sumados** y cuántas **faltan** para tenerlos todos armados a la vez. Con «Copias mínimas de cada staple» podés pedir, por ejemplo, 2 copias de cada staple aunque hoy no estén en tus mazos. Las básicas no se cuentan. **Copiar lista para imprimir** / **Descargar .txt** dan la lista `N Carta` de lo que falta, lista para pegar en tu sitio de proxies.

---

## 7. Leer links en la web: el puente de Underdeck

Las páginas web no pueden leer Deckbox ni Archidekt directamente (esos sitios no lo permiten). Por eso la web los lee a través del **puente de Underdeck** (un Worker gratuito de Cloudflare en la cuenta de Lucas, que solo acepta pedidos de la web de Underdeck y solo hacia esos sitios), sin que nadie tenga que configurar nada. Está activo desde el 3/12/2026 en `https://underdeck-puente.lucassantiagodominguez.workers.dev`. El plan gratis de Cloudflare permite 100.000 pedidos por día (leer una colección de 8.000 cartas de Deckbox usa unos 200). Si el puente no responde, la web prueba con servicios públicos gratuitos (allorigins y codetabs). Solo se leen páginas públicas.

Un amigo también puede armar su propio puente (por ejemplo, si algún día se llega al límite diario). Si lo configura, se usa primero. Instrucciones paso a paso en [`web_src/PUENTE.md`](../web_src/PUENTE.md). Una vez creado, en la web: ☰ Colección → «Puente para leer links» → pegar la dirección → Guardar.

---

## 8. Qué entiende de cada comandante

- **Temas**: tokens, treasures, dados, wheels (que los rivales roben: Xyris, Nekusar; un wheel completo vale más), boca abajo, villainous choice (y maná restringido: Soldevi Machinist o Mishra's Workshop solo cuentan como ramp en mazos de artefactos), goad (que los rivales se ataquen entre ellos: Disrupt Decorum, Kardur, pillowfort como Propaganda y el monarca; si tu comandante cobra cuando se pegan entre ellos, como The Rani o Kardur, también valen los pumps y auras para criaturas rivales y los robos de criaturas por un turno, y las barridas cuentan en contra), clues y tokens de artefacto (investigate, y lo que los aprovecha: Mirkwood Bats, Marionette Apprentice, Sage of Lat-Nam), untapear al comandante (Rowan, Selvala: threatens, Thousand-Year Elixir, Illusionist's Bracers repiten su {T}), perder vida (Rowan cobra la vida perdida),  sacrificio, contadores +1/+1, instants/sorceries, castear criaturas, legendarias, cementerio, reanimación, artefactos, encantamientos, ganar vida, landfall, ETB/blink, voltron, ataque, robar, descarte, maná grande, stax, política (monarca, votos). Distingue si el comandante **habilita** el tema o lo **cobra**, y suma sinergia a las cartas que le encajan.
- **Lo que no es plan**: no lee como plan lo que el comandante tiene de casualidad. "Protection from Humans" no hace un mazo de humanos, el ultimate de un planeswalker no define el mazo, pagar vida o descartar como costo no pide payoffs de descarte, y el "ganás 10 de vida" de un drenaje no es un mazo de ganar vida. Sí entiende "whenever a player casts" (Niv-Mizzet), devolver tierras del cementerio (Windgrace) y recastear permanentes (Muldrotha, que entonces prefiere permanentes a instants).
- **Coherencia del mazo**: no mete pagos que necesitan algo que el mazo no tiene (equipos sin portadores, "por cada criatura" con pocas criaturas, "Swamps you control" con pocos Swamps). Tampoco mete fetches que no encuentran tus colores, ni Aether Hub sin energía. La cantidad de tierras baja con dorks y rocas baratas y sube 4 en mazos de tierras. Las Boots no van con un comandante planeswalker. Un mazo que gana con su propio tablero lleva 1 barrida y prefiere las de un solo lado. Necropotence no va con Muldrotha. Una criatura de 9 manás sin trampa para ponerla no cuenta como "rompe la partida" en B3/B4. Si elegís un tema a mano, sus cartas cuentan completas, como el tribal.
- **Más planes** (tanda 2): un mazo de encantamientos o artefactos cuenta todas las cartas de ese tipo (no solo las que lo dicen en el texto). Un comandante stax (Lavinia) pide más stax, pero no mete candados que te frenen más a vos que a la mesa (Stony Silence en un mazo lleno de rocas). Group hug (Kynaios): reparte robo y tierras, valora wheels, Howling Mine y los que cobran el robo ajeno, y no mete Narset. Los tutores con filtro (Mystical, Enlightened) y los pagos de aventuras solo entran si el mazo tiene qué buscar. Las cartas con flash o habilidades activadas ya no se marcan "a velocidad de conjuro". Un combo de disparos infinitos más Blood Artist o Marionette Apprentice cuenta como forma de ganar, y si el loop es del comandante (Sharuum + Phyrexian Metamorph), el armado lo mete solo con su payoff, con prioridad justo después de los combos de comandante + 1 carta. Los cupos siguen al plan: poca rampa con curva baja y comandante barato, y la protección cuenta las contramagias y Ghostly Prison.
- **Tribal**: detecta los tipos que le importan (los suyos, "Pirates you control", "other Dogs", listas de tipos, "sacrifice a Goblin"…) y suma a esas criaturas, a changelings y a cartas de apoyo tribal ("choose a creature type").
- **Comandantes que ponen criaturas en juego sin pagarlas** (Atla Palani, etc.): no castiga el costo de esas criaturas, premia las bombas y los haymakers, y castiga las criaturas chicas que son un mal golpe.
- **Comandantes que reviven un tipo con P/T fijo** (Admiral Brass): valora las criaturas de ese tipo por sus efectos, no por su tamaño.
- **Haymakers**: cartas que ganan o rompen la partida al resolverse (Craterhoof, Expropriate…). Valen su costo incluso en cEDH, hasta un punto.
- **Comandantes que usan el poder de las criaturas** (Selvala, Heart of the Wilds; también "greatest power", ferocious, "equal to its power"…): premia a las criaturas con mucho poder para lo que cuestan (por ejemplo, un 8/8 de 3 manás vale mucho más que un 5/5 de 5), aunque solas sean malas cartas. Si además el comandante genera mucho maná, valora los hechizos caros que ganan partidas y deja entrar más cartas de 6+ manás. Si el comandante usa el poder de un tipo de criatura nomás (Minn, Wily Illusionist: "cuando muere una Ilusión… su poder"), solo cuentan las criaturas de ese tipo: un 8/8 cualquiera no suma.
- **Tierras que solo filtran** (Henge of Ramos: "{2}, {T}: maná de cualquier color"): no cuentan como que arreglan colores, porque gratis solo dan incoloro.
- **Calidad de ramp e interacción**: las rocas que dan 2 manás por 1 (Sol Ring) y las respuestas baratas sin condiciones (Counterspell, Swords) valen más. Everflowing Chalice cuenta como de 2 manás, no de 0.
- **Reductores de costo** (convoke, delve, affinity, "cuesta {1} menos por cada…"): los cuenta como más baratos.
- **Texto para otro tipo o mecánica** ("los hechizos de Dinosaurio cuestan {1} menos", "cada vez que ganás un lanzamiento de moneda"): solo vale si tu comandante cuida ese tipo o esa mecánica.
- **Destrucción masiva de tierras** (Armageddon, Ravages of War): stax y haymaker en comandantes que ganan con lo que ya tienen en mesa (Winota, voltron, tokens). Prohibida en Bracket 3; como mucho 2 por mazo.
- **Comandantes como Winota** ("cada vez que una criatura no Humana ataca"): las criaturas baratas que no son Humanas son las que disparan al comandante, y los Humanos son lo que encuentra.

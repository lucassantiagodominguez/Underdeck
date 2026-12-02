# Puente de Cloudflare para Underdeck web

Las páginas web no pueden leer Deckbox ni Archidekt directamente (esos sitios no lo permiten). Este "puente" es un
Worker gratuito de Cloudflare que hace la consulta por vos. Solo acepta pedidos desde la web de Underdeck y solo hacia
Deckbox, Archidekt, Commander Spellbook y EDHTop16.

1. Creá una cuenta gratis en https://dash.cloudflare.com/sign-up (alcanza con mail y contraseña).
2. En el panel: **Workers & Pages** → **Create** → **Create Worker**. Ponele de nombre `underdeck-puente` y tocá **Deploy**.
3. Tocá **Edit code**, borrá todo lo que hay y pegá el contenido de [`cloudflare-worker.js`](cloudflare-worker.js). Tocá **Deploy**.
4. Copiá la dirección del Worker (algo como `https://underdeck-puente.TU-USUARIO.workers.dev`).
5. En Underdeck web: **☰ Colección** → «Puente para leer links» → pegá esa dirección → **Guardar**.

El plan gratis de Cloudflare permite 100.000 consultas por día; leer toda tu colección usa unas 300.

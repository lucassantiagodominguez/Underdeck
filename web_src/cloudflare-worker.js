// Underdeck: puente para que la web pueda leer Deckbox, Archidekt, Commander Spellbook y EDHTop16.
// Pegalo en un Worker de Cloudflare (Workers & Pages → Create → Worker → Edit code) y tocá Deploy.
const ALLOWED_HOSTS = ["deckbox.org", "archidekt.com", "backend.commanderspellbook.com", "edhtop16.com"];
const ALLOWED_ORIGINS = ["https://lucassantiagodominguez.github.io", "http://127.0.0.1:8811"];

export default {
  async fetch(req) {
    const origin = req.headers.get("Origin") || "";
    const cors = {
      "Access-Control-Allow-Origin": ALLOWED_ORIGINS.includes(origin) ? origin : ALLOWED_ORIGINS[0],
      "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type, Accept",
      "Vary": "Origin",
    };
    if (req.method === "OPTIONS") return new Response(null, { headers: cors });
    if (!ALLOWED_ORIGINS.includes(origin)) return new Response("origen no permitido", { status: 403, headers: cors });
    const target = new URL(req.url).searchParams.get("url") || "";
    let url;
    try { url = new URL(target); } catch { return new Response("falta ?url=", { status: 400, headers: cors }); }
    if (url.protocol !== "https:" || !ALLOWED_HOSTS.some((h) => url.hostname === h || url.hostname.endsWith("." + h)))
      return new Response("sitio no permitido", { status: 403, headers: cors });
    const upstream = await fetch(url, {
      method: req.method,
      headers: { "User-Agent": "underdeck/0.1", "Accept": req.headers.get("Accept") || "*/*",
                 ...(req.method === "POST" ? { "Content-Type": "application/json" } : {}) },
      body: req.method === "POST" ? await req.text() : undefined,
    });
    const h = new Headers(cors);
    h.set("Content-Type", upstream.headers.get("Content-Type") || "text/plain");
    return new Response(upstream.body, { status: upstream.status, headers: h });
  },
};

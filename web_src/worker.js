/* Underdeck web: runs the Python engine in the browser (Pyodide), in a worker so the page stays responsive. */
const PYODIDE = new URL("pyodide/", self.location.href).href;  // served with the site (Pyodide 0.26.4)
importScripts(PYODIDE + "pyodide.js");

let py = null, handle = null;
const say = (msg, pct) => postMessage({ type: "progress", msg, pct });

async function download(name, label) {
  const r = await fetch(name, { cache: "no-cache" });
  if (!r.ok) throw new Error(`No pude bajar ${name} (${r.status})`);
  const total = +r.headers.get("Content-Length") || 0;
  const reader = r.body.getReader(); const parts = []; let got = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    parts.push(value); got += value.length;
    say(`${label}: ${(got / 1e6).toFixed(1)} MB${total ? ` de ${(total / 1e6).toFixed(1)} MB` : ""}`);
  }
  const out = new Uint8Array(got); let o = 0;
  for (const p of parts) { out.set(p, o); o += p.length; }
  return out;
}
const syncfs = (populate) => new Promise((res) => py.FS.syncfs(populate, () => res()));

async function init() {
  say("Cargando el motor (la primera vez tarda un poco)…");
  py = await loadPyodide({ indexURL: PYODIDE });
  py.FS.mkdirTree("/data");
  py.FS.mount(py.FS.filesystems.IDBFS, {}, "/data");  // your collection files and settings stay in this browser
  await syncfs(true);
  py.FS.mkdirTree("/app");
  const code = await download("py.zip", "Código");
  py.unpackArchive(code.buffer, "zip", { extractDir: "/app" });
  py.FS.writeFile("/app/cards.jsonl.gz", await download("data/cards.jsonl.gz", "Base de cartas de Scryfall"));
  py.FS.writeFile("/app/combos.json.gz", await download("data/combos.json.gz", "Combos de Commander Spellbook"));
  py.FS.writeFile("/data/edhtop16.json", await download("data/edhtop16.json", "Torneos cEDH"));
  try { py.FS.writeFile("/app/tags.json.gz", await download("data/tags.json.gz", "Lectura de las cartas")); } catch (e) { /* optional: read on the fly */ }
  say("Preparando la base de cartas…");
  py.runPython(`
import os, sys, json
sys.path.insert(0, "/app")
os.environ["COMMANDER_BUILDER_CACHE"] = "/data"
os.environ["UNDERDECK_CARDS"] = "/app/cards.jsonl.gz"
os.environ["UNDERDECK_TAGS"] = "/app/tags.json.gz"
from commander_builder import combos
combos.load_offline("/app/combos.json.gz")
from commander_builder.api import AppState
from commander_builder.router import route
STATE = AppState()
STATE.load_db()

def handle(method, path, body):
    code, res = route(STATE, method, path, json.loads(body) if body else None)
    return json.dumps({"code": code, "res": res}, ensure_ascii=False)
`);
  handle = py.globals.get("handle");
  postMessage({ type: "ready" });
}

const booting = init().catch((e) => postMessage({ type: "fatal", error: String(e && e.message || e) }));

onmessage = async (ev) => {
  const { id, method, path, body } = ev.data;
  await booting;
  try {
    const out = JSON.parse(handle(method, path, body ? JSON.stringify(body) : ""));
    if (method === "POST") await syncfs(false);
    postMessage({ type: "reply", id, ...out });
  } catch (e) {
    postMessage({ type: "reply", id, code: 500, res: { error: String(e && e.message || e) } });
  }
};

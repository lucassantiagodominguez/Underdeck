/* Underdeck web: the page talks to the Python engine in worker.js instead of a local server. */
"use strict";
window.UNDERDECK_WEB = true;
(() => {
  const worker = new Worker("worker.js");
  const waiting = new Map();
  let next = 1;
  const boot = document.getElementById("bootScreen");
  const bootMsg = document.getElementById("bootMsg");
  worker.onmessage = (ev) => {
    const m = ev.data;
    if (m.type === "progress") {
      if (bootMsg && !(boot && boot.hidden)) bootMsg.textContent = m.msg;
      else document.dispatchEvent(new CustomEvent("underdeck-progress", { detail: m.msg }));
      return;
    }
    if (m.type === "ready") { if (boot) boot.hidden = true; document.dispatchEvent(new Event("underdeck-ready")); return; }
    if (m.type === "fatal") { if (bootMsg) bootMsg.textContent = "No pude iniciar Underdeck: " + m.error; return; }
    const w = waiting.get(m.id);
    if (!w) return;
    waiting.delete(m.id);
    (m.code >= 400 || (m.res && m.res.error)) ? w.reject(new Error((m.res && m.res.error) || "Error")) : w.resolve(m.res);
  };
  window.underdeckCall = (path, body) => new Promise((resolve, reject) => {
    const id = next++;
    waiting.set(id, { resolve, reject });
    worker.postMessage({ id, method: body ? "POST" : "GET", path, body: body || null });
  });
})();

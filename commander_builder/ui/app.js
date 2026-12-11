"use strict";
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const SYM = (s) => `https://svgs.scryfall.io/card-symbols/${s.replace("/", "")}.svg`;

const S = { bracket: 3, commander: null, partner: null, deck: null, analysis: null, filter: "all" };
const BRACKET_HELP = {
  3: "Hasta 3 Game Changers, sin destrucción masiva de tierras, sin combos infinitos de 2 cartas, máx. 1 turno extra. Tutores sin límite (regla oficial desde octubre 2025; los más fuertes ya son Game Changers).",
  4: "Sin restricciones más allá de la banlist: todo lo más fuerte que tengas.",
  5: "cEDH con tu colección: prioriza maná rápido, tutores, interacción barata y combos compactos. Menos tierras (27–30).",
};

async function api(path, body) {
  if (window.underdeckCall) return window.underdeckCall(path, body);  // web version: the engine runs in the browser
  const r = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
  const j = await r.json();
  if (!r.ok || j.error) throw new Error(j.error || r.statusText);
  return j;
}
function toast(msg, err = false) {
  const t = $("#toast"); t.textContent = msg; t.className = "toast" + (err ? " err" : "");
  clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.add("hidden"), 3500);
}
function status(msg) {
  const s = $("#status");
  if (!msg) return s.classList.add("hidden");
  s.classList.remove("hidden"); $("span", s).textContent = msg;
}
async function waitJob(id, onProgress) {
  for (;;) {
    const j = await api(`/api/job/${id}`);
    if (j.progress && onProgress) onProgress(j.progress);
    if (j.status === "done") return j.result;
    if (j.status === "error") throw new Error(j.error);
    await new Promise((r) => setTimeout(r, 600));
  }
}
function pips(identity) {
  const cs = identity ? identity.split("") : ["C"];
  return `<span class="pips">${cs.map((c) => `<img src="${SYM(c)}" alt="${c}">`).join("")}</span>`;
}
function manaCost(cost) {
  return (cost.match(/\{[^}]+\}/g) || []).map((s) => `<img src="${SYM(s.slice(1, -1))}" style="width:15px;vertical-align:middle">`).join("");
}

/* ===================== collection ===================== */
async function refreshState() {
  const st = await api("/api/state");
  $("#colSummary").textContent = st.loading ? st.loading : `Colección: ${st.total.toLocaleString("es")} cartas · ${st.distinct.toLocaleString("es")} distintas`;
  applyWebLinks(st);
  $("#lanUrl").textContent = st.lan_url && location.hostname === "127.0.0.1" ? `En el celu: ${st.lan_url}` : "";
  $("#sources").innerHTML = st.sources.map((s, i) => `
    <li><span>${s.type === "deckbox" ? "📦" : s.type === "archidekt" ? "🗂" : "📄"}</span><span class="name" title="${esc(s.url || s.path)}">${esc(s.name)}</span>
      <span class="n">${(s.cards || 0).toLocaleString("es")}</span>
      ${s.type !== "file" ? `<button class="icon-btn" title="Volver a leer" data-refresh="${i}">⟳</button>` : ""}
      <button class="icon-btn" title="Quitar" data-remove="${i}">✕</button></li>`).join("")
    || `<li class="muted small">Todavía no cargaste nada.</li>`;
  const ub = $("#unknownBox");
  if (st.unknown.length) {
    ub.classList.remove("hidden");
    $("summary", ub).textContent = `${st.unknown.length} cartas sin reconocer`;
    $("p", ub).textContent = st.unknown.join(" · ");
  } else ub.classList.add("hidden");
  $("#buildBtn").disabled = !!st.loading;
  return st;
}
async function colJob(promise) {
  const box = $("#colProgress"); box.classList.remove("hidden");
  $("span", box).textContent = "Conectando…";
  try {
    const { job } = await promise;
    await waitJob(job, (p) => {
      $("span", box).textContent = p;
      const m = p.match(/(\d+) de (\d+)/); if (m) $(".bar", box).style.width = `${(100 * m[1]) / m[2]}%`;
    });
    toast("Colección actualizada");
  } catch (e) { toast(e.message, true); }
  box.classList.add("hidden"); $(".bar", box).style.width = 0;
  refreshState();
}
// web version: the engine pushes its progress while it works (it can't be asked while busy)
document.addEventListener("underdeck-progress", (e) => {
  const p = e.detail, box = $("#colProgress");
  if (!box.classList.contains("hidden")) {
    $("span", box).textContent = p;
    const m = p.match(/(\d+) de (\d+)/); if (m) $(".bar", box).style.width = `${(100 * m[1]) / m[2]}%`;
  } else if (!$("#status").classList.contains("hidden")) status(p);
});
$("#deckboxBtn").onclick = () => {
  const url = $("#deckboxUrl").value.trim();
  if (!url) return toast("Pegá el link de tu colección de Deckbox o Archidekt", true);
  colJob(api("/api/link", { url })); $("#deckboxUrl").value = "";
};
$("#sources").onclick = async (e) => {
  const r = e.target.dataset.refresh, d = e.target.dataset.remove;
  if (r !== undefined) colJob(api("/api/link/refresh", { index: +r }));
  if (d !== undefined) { await api("/api/source/remove", { index: +d }); refreshState(); }
};
$("#pasteBtn").onclick = async () => {
  const text = $("#pasteCol").value.trim();
  if (!text) return toast("Pegá primero la lista o el CSV", true);
  try { await api("/api/file", { name: "lista pegada.txt", content: text }); toast("Colección cargada"); $("#pasteCol").value = ""; }
  catch (err) { toast(err.message, true); }
  refreshState();
};
$("#fileInput").onchange = async (e) => {
  for (const f of e.target.files) {
    try { await api("/api/file", { name: f.name, content: await f.text() }); toast(`${f.name} cargado`); }
    catch (err) { toast(err.message, true); }
  }
  e.target.value = ""; refreshState();
};

/* ===================== commander search ===================== */
function setupSearch(input, list, onPick, endpoint) {
  let items = [], sel = -1, t;
  const render = () => {
    list.innerHTML = items.map((c, i) => `<div class="opt ${i === sel ? "sel" : ""}" data-i="${i}">
      <img src="${c.image}" loading="lazy"><span class="nm">${esc(c.name)}</span>${pips(c.identity)}${c.owned ? '<span class="badge">la tenés</span>' : ""}</div>`).join("")
      || `<div class="opt muted">Sin resultados${$("#ownedOnly").checked ? " (probá destildar «solo los que tengo»)" : ""}</div>`;
    list.classList.remove("hidden");
  };
  const search = async () => {
    items = await api(endpoint ? endpoint(input.value) : `/api/commanders?q=${encodeURIComponent(input.value)}&owned=${$("#ownedOnly").checked ? 1 : 0}`);
    sel = -1; render();
  };
  input.oninput = () => { clearTimeout(t); t = setTimeout(search, 150); };
  input.onfocus = search;
  input.onkeydown = (e) => {
    if (e.key === "ArrowDown") { sel = Math.min(items.length - 1, sel + 1); render(); e.preventDefault(); }
    if (e.key === "ArrowUp") { sel = Math.max(0, sel - 1); render(); e.preventDefault(); }
    if (e.key === "Enter" && items[Math.max(0, sel)]) { pick(items[Math.max(0, sel)]); }
    if (e.key === "Escape") list.classList.add("hidden");
  };
  const pick = (c) => { input.value = c.name; list.classList.add("hidden"); onPick(c); };
  list.onmousedown = (e) => { const o = e.target.closest(".opt"); if (o && o.dataset.i) pick(items[+o.dataset.i]); };
  input.onblur = () => setTimeout(() => list.classList.add("hidden"), 150);
}
setupSearch($("#cmdInput"), $("#cmdList"), (c) => {
  S.commander = c.name;
  $("#cmdPreview").innerHTML = `<img src="${c.image}" alt="${esc(c.name)}">`;
  loadThemes();
});
setupSearch($("#partnerInput"), $("#partnerList"), (c) => { S.partner = c.name; loadThemes(); });

/* plan del mazo: the player can pick the themes (Mr. House -> treasures) */
async function loadThemes() {
  S.themes = null; S.themeInfo = null;
  if (!S.commander) return $("#themeBox").classList.add("hidden");
  try {
    S.themeInfo = await api(`/api/themes?commander=${encodeURIComponent(S.commander)}&partner=${encodeURIComponent(S.partner || "")}`);
  } catch { return; }
  renderThemes();
}
function renderThemes() {
  const info = S.themeInfo; if (!info) return;
  const on = new Set(S.themes || info.detected);
  $("#themeChips").innerHTML = info.options.map((o) => `<span class="chip btnlike ${on.has(o.key) ? "on" : ""}" data-theme="${esc(o.key)}">${esc(o.label)}</span>`).join("");
  $("#themeBox").classList.remove("hidden");
  $("#themeReset").classList.toggle("hidden", !S.themes);
  $$("[data-theme]", $("#themeChips")).forEach((ch) => ch.onclick = () => {
    const cur = S.themes || info.detected;
    const k = ch.dataset.theme;
    S.themes = cur.includes(k) ? cur.filter((x) => x !== k) : [...cur, k];
    renderThemes();
  });
}
$("#themeReset").onclick = () => { S.themes = null; renderThemes(); };
$("#partnerToggle").onclick = () => $("#partnerBox").classList.toggle("hidden");
$("#ownedOnly").onchange = () => $("#cmdInput").focus();

$$(".segmented button").forEach((b) => b.onclick = () => {
  $$(".segmented button").forEach((x) => x.classList.toggle("active", x === b));
  S.bracket = +b.dataset.b; $("#bracketHelp").textContent = BRACKET_HELP[S.bracket];
});
$("#bracketHelp").textContent = BRACKET_HELP[3];

/* ===================== tabs ===================== */
function showTab(name) {
  $$(".tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  $$(".tab").forEach((t) => t.classList.toggle("active", t.id === "tab-" + name));
}
$$(".tabs button").forEach((b) => b.onclick = () => showTab(b.dataset.tab));

/* ===================== card helpers ===================== */
const CARDS = new Map();
function tile(c, extra = "") {
  CARDS.set(c.name, c);
  return `<div class="tile" data-card="${esc(c.name)}">
    <img src="${c.image}" loading="lazy" alt="${esc(c.name)}">
    ${c.underdog ? '<span class="star" title="Underdog">⭐</span>' : ""}
    ${c.gc ? '<span class="gc" title="Game Changer">GC</span>' : ""}
    ${c.score != null && c.group !== "Tierras" ? `<span class="score" title="Puntaje">${c.score.toFixed(1)}</span>` : ""}
    <div class="cap">${esc((c.reasons || []).join(" · ") || c.name)}</div>${extra}</div>`;
}
const TOUCH = matchMedia("(hover: none)").matches;
$("#menuBtn").onclick = () => document.body.classList.toggle("sidebar-open");
document.addEventListener("click", (e) => {  // on phones, close the drawer after picking something in it
  if (!document.body.classList.contains("sidebar-open")) return;
  if (e.target.closest("#menuBtn")) return;
  if (!e.target.closest(".sidebar") || e.target.closest("#buildBtn, .cmd-result, [data-cmd]")) document.body.classList.remove("sidebar-open");
});
document.addEventListener("mouseover", (e) => {
  if (TOUCH) return;
  const t = e.target.closest("[data-card]"); const pv = $("#preview");
  if (!t) return pv.classList.add("hidden");
  const c = CARDS.get(t.dataset.card); if (!c || !c.image) return;
  $("img", pv).src = c.image;
  $(".why", pv).innerHTML = c.explain ? `<b>Por qué está</b><ul>${c.explain.map((l) => `<li>${esc(l)}</li>`).join("")}</ul>` : "";
  $(".why", pv).classList.toggle("hidden", !c.explain);
  pv.classList.remove("hidden");
});
document.addEventListener("mousemove", (e) => {
  const pv = $("#preview"); if (pv.classList.contains("hidden")) return;
  const w = pv.offsetWidth || 310, h = pv.offsetHeight || 430;
  let x = e.clientX + 24, y = e.clientY - h / 2;
  if (x + w > innerWidth) x = e.clientX - w - 24;
  y = Math.max(8, Math.min(innerHeight - h - 8, y));
  pv.style.left = x + "px"; pv.style.top = y + "px";
});
document.addEventListener("click", (e) => {
  const t = e.target.closest("[data-card]");
  if (t && !e.target.closest(".modal")) openCard(CARDS.get(t.dataset.card));
});
function pinBtns(c) {
  if (!S.deck || !S.commander || S.deck.commanders.some((x) => x.name === c.name)) return "";
  const inDeck = S.deck.cards.some((x) => x.name === c.name);
  const p = getPins(); const pinned = p.must.includes(c.name) || p.never.includes(c.name);
  return (inDeck ? `<button class="btn sm" data-pin="never">🚫 Sacar y rearmar</button><button class="btn sm" data-pin="must">📌 Fijar y rearmar</button>`
    : `<button class="btn sm" data-pin="must">📌 Meter y rearmar</button>`) + (pinned ? `<button class="btn sm" data-pin="">Quitar fijado</button>` : "");
}
function openCard(c) {
  if (!c) return;
  $("#preview").classList.add("hidden");
  const m = $("#modal"); let back = false;
  $(".modal-card", m).innerHTML = `
    <div><img id="mImg" src="${c.image}">${c.image_back ? '<button class="btn sm full" id="flip" style="margin-top:8px">↻ Dar vuelta</button>' : ""}</div>
    <div><h2>${esc(c.name)}</h2><div>${manaCost(c.mana_cost || "")} <span class="muted">${esc(c.type || "")}</span></div>
      <div class="chips">${c.underdog ? '<span class="chip accent">⭐ Underdog</span>' : ""}${c.gc ? '<span class="chip">Game Changer</span>' : ""}
        ${(c.reasons || []).map((r) => `<span class="chip">${esc(r)}</span>`).join("")}</div>
      ${c.score != null ? `<p class="muted small">Puntaje ${c.score.toFixed(1)} · sinergia con el comandante ${c.synergy?.toFixed(1) ?? 0}${c.why ? ` · entró por: <b>${esc(c.why)}</b>` : ""}</p>` : ""}
      ${c.explain ? `<h4>Por qué está en el mazo</h4><ul class="why">${c.explain.map((l) => `<li>${esc(l)}</li>`).join("")}</ul>` : ""}
      <div class="oracle">${esc(c.text || "")}</div>
      ${c.proxy === "dual" ? `<p class="small">🖨 No la tenés, pero tu mesa acepta proxy de las duals originales.</p>` : ""}
      ${c.in_decks ? `<p class="small">${c.proxy ? "🖨" : "🔁"} Tu única copia ya está en: <b>${esc(c.in_decks.join(", "))}</b>.${c.proxy ? " Como tenés una real, podés usar un proxy en uno de los dos mazos." : ""}</p>` : ""}
      <p><a href="${c.url}" target="_blank" style="color:var(--accent2)">Ver en Scryfall ↗</a></p>
      <div class="row">${pinBtns(c)}<button class="btn" id="mClose">Cerrar</button></div></div>`;
  m.classList.remove("hidden");
  $("#mClose").onclick = () => m.classList.add("hidden");
  $$("[data-pin]", m).forEach((b) => b.onclick = () => { pinCard(c.name, b.dataset.pin || null); m.classList.add("hidden"); $("#buildBtn").click(); });
  const f = $("#flip"); if (f) f.onclick = () => { back = !back; $("#mImg").src = back ? c.image_back : c.image; };
}
$("#modal").onclick = (e) => { if (e.target.id === "modal") e.target.classList.add("hidden"); };
document.addEventListener("keydown", (e) => { if (e.key === "Escape") $("#modal").classList.add("hidden"); });

function roleBars(roles) {
  return roles.map((r) => {
    const pct = Math.min(100, (100 * r.n) / Math.max(1, r.target));
    return `<div class="rolebar"><span>${r.label}</span><div class="track"><div class="fill ${r.n < r.target ? "low" : ""}" style="width:${pct}%"></div></div><span class="num">${r.n}/${r.target}</span></div>`;
  }).join("");
}
const MANA_SYM = { W: "W", U: "U", B: "B", R: "R", G: "G" };
function manaBox(rows) {
  if (!rows || !rows.length) return "";
  return `<div class="mana-src" title="Fuentes de cada color (tierras, básicas, fetches que lo encuentran y la mitad por rocas/dorks baratos) contra lo que piden tus hechizos">
    <h4 style="margin:10px 0 4px">Fuentes de color</h4>${rows.map((r) => `<div class="msrc ${r.short ? "short" : ""}">
      <img src="${SYM(MANA_SYM[r.color])}" style="width:15px;vertical-align:middle"> ${r.have} <span class="muted">/ ~${r.need}</span>
      ${r.short ? `<span class="small" title="La carta que más pide este color">· falta para ${esc(r.card)}</span>` : ""}</div>`).join("")}</div>`;
}
function curveChart(curve) {
  const max = Math.max(1, ...curve);
  return `<div class="curve">${curve.map((v, i) => `<div class="col"><span class="v">${v}</span><div class="bar" style="height:${(80 * v) / max}%"></div><span class="k">${i === 7 ? "7+" : i}</span></div>`).join("")}</div>`;
}
const GROUP_ORDER = ["Criaturas", "Planeswalkers", "Instantáneos", "Conjuros", "Artefactos", "Encantamientos", "Batallas", "Otros", "Tierras"];

/* ===================== pins: cards you always / never want (per commander) ===================== */
const pinKey = () => "ud_pins:" + [S.commander, S.partner].filter(Boolean).join("+");
function getPins() { try { return JSON.parse(localStorage.getItem(pinKey())) || { must: [], never: [] }; } catch { return { must: [], never: [] }; } }
function setPins(p) { localStorage.setItem(pinKey(), JSON.stringify(p)); renderPins(); }
function pinCard(name, kind) {
  if (!S.commander || !name) return;
  const p = getPins(); p.must = p.must.filter((n) => n !== name); p.never = p.never.filter((n) => n !== name);
  if (kind) p[kind].push(name);
  setPins(p);
}
function renderPins() {
  const p = S.commander ? getPins() : { must: [], never: [] };
  const n = p.must.length + p.never.length;
  $("#pinCount").textContent = n ? `(${n})` : "";
  $("#pinList").innerHTML = [...p.must.map((x) => ["must", x]), ...p.never.map((x) => ["never", x])].map(([k, x]) =>
    `<span class="chip">${k === "must" ? "📌" : "🚫"} ${esc(x)} <button class="link" data-unpin="${esc(x)}" title="Quitar">✕</button></span>`).join("");
  $$("[data-unpin]").forEach((b) => b.onclick = () => pinCard(b.dataset.unpin, null));
}
$("#pinMust").onclick = () => { if (!S.commander) return toast("Elegí un comandante primero", true); pinCard($("#pinInput").value.trim(), "must"); $("#pinInput").value = ""; };
$("#pinNever").onclick = () => { if (!S.commander) return toast("Elegí un comandante primero", true); pinCard($("#pinInput").value.trim(), "never"); $("#pinInput").value = ""; };
(async () => {  // how fresh the card data is (web: written by the weekly build; desktop: the Scryfall cache)
  let date = "";
  if (window.UNDERDECK_WEB) { try { const r = await fetch("data/version.json", { cache: "no-cache" }); if (r.ok) date = (await r.json()).date || ""; } catch { /* older build */ } }
  if (!date) { try { date = (await api("/api/state")).data_date || ""; } catch { /* later */ } }
  if (date) $("#dataDate").textContent = `Cartas, combos y torneos al ${date.split("-").reverse().join("/")}`;
})();
$("#freeOnly").checked = localStorage.getItem("ud_free_only") === "1";
$("#freeOnly").onchange = () => localStorage.setItem("ud_free_only", $("#freeOnly").checked ? "1" : "0");

/* ===================== build ===================== */
$("#buildBtn").onclick = async () => {
  if (!S.commander) return toast("Elegí un comandante primero", true);
  const btn = $("#buildBtn"); btn.disabled = true; showTab("deck");
  try {
    status("Armando el mazo…");  // before the call: on the web the engine is busy until the job ends
    const pins = getPins();
    const { job } = await api("/api/build", { commander: S.commander, partner: S.partner, bracket: S.bracket, themes: S.themes || null,
      must: pins.must, never: pins.never, free_only: $("#freeOnly").checked });
    S.deck = await waitJob(job, status);
    S.filter = "all"; renderDeck(); renderCombos(S.deck.combos, [], "combos", S.deck.combo_alts || [], "Otras líneas que podés armar con tu colección"); renderUpgrades();
  } catch (e) { toast(e.message, true); }
  status(); btn.disabled = false;
};

function renderDeck() {
  const d = S.deck; $("#deckEmpty").classList.add("hidden");
  const v = $("#deckView"); v.classList.remove("hidden");
  const under = d.cards.filter((c) => c.underdog).length;
  const filters = [["all", "Todas"], ["underdog", `⭐ Underdogs (${under})`], ["ramp", "Ramp"], ["draw", "Robo"], ["interaction", "Interacción"], ["wipe", "Wipes"], ["wincon", "Wincons"], ["gc", "Game Changers"]];
  const match = (c) => S.filter === "all" || (S.filter === "underdog" ? c.underdog : S.filter === "gc" ? c.gc : (c.roles || []).includes(S.filter));
  const groups = {};
  d.cards.filter(match).forEach((c) => (groups[c.group] ||= []).push(c));
  d.commanders.forEach((c) => CARDS.set(c.name, c));
  v.innerHTML = `
    <div class="deck-head">
      <div class="cmd">${d.commanders.map((c) => `<img src="${c.image}" data-card="${esc(c.name)}">`).join("")}</div>
      <div>
        <h1>${esc(d.commanders.map((c) => c.name).join(" + "))}</h1>
        <div class="chips"><span class="chip accent">Bracket ${d.bracket}</span><span class="chip">${d.size} cartas</span><span class="chip">${d.lands} tierras</span>
          <span class="chip">${d.combos.length} combo(s)</span><span class="chip">⭐ ${under} underdogs</span>
          ${d.usage && d.usage.read ? `<span class="chip ${d.usage.busy > (d.usage.proxies || 0) ? "warn" : ""}" title="Cartas cuya única copia ya está en otro mazo de tu carpeta de Archidekt (como tenés una real, se pueden proxiar)">${d.usage.free_only ? "solo cartas libres" : `🔁 ${d.usage.busy} en otros mazos`}</span>` : ""}
          ${d.usage && d.usage.proxies ? `<span class="chip" title="Duals originales que no tenés y cartas cuya copia real está en otro mazo: tu mesa las acepta como proxy">🖨 ${d.usage.proxies} proxies</span>` : ""}</div>
        <div class="chips">${d.themes.map((t) => `<span class="chip">${esc(t)}</span>`).join("") || '<span class="muted small">Sin tema claro detectado</span>'}</div>
        ${d.violations.length ? `<div class="alert bad"><b>No cumple el bracket:</b><ul>${d.violations.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>` : ""}
        ${planBox(d.plan)}
        ${d.notes.length ? `<div class="alert warn"><ul>${d.notes.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>` : ""}
        <div class="stats"><div class="box"><h4>Roles</h4>${roleBars(d.roles)}</div><div class="box"><h4>Curva de maná</h4>${curveChart(d.curve)}${manaBox(d.mana)}</div></div>
      </div>
    </div>
    <div class="toolbar">${filters.map(([k, l]) => `<span class="chip btnlike ${S.filter === k ? "on" : ""}" data-filter="${k}">${l}</span>`).join("")}
      <span class="spacer"></span>
      <button class="btn sm" id="handBtn">🂠 Mano de prueba</button><button class="btn sm" id="copyList">📋 Copiar lista</button><button class="btn sm" id="copyArchi" title="Con categorías por rol: Archidekt las respeta al importar">📋 Para Archidekt</button><button class="btn sm" id="dlReport">⬇ Descargar reporte</button></div>
    ${goldfishBox(d.goldfish)}
    <div class="whynot box"><label for="whyNotName"><b>¿Por qué no está…?</b> <span class="muted small">Escribí una carta y te digo por qué quedó afuera.</span></label>
      <div class="row"><input id="whyNotName" placeholder="Ej.: Fact or Fiction" autocomplete="off"><button class="btn sm" id="whyNotBtn">Explicar</button></div>
      <div id="whyNotOut"></div></div>
    <p class="muted small">${TOUCH ? "Tocá" : "Pasá el mouse por"} una carta para ver por qué la puso.</p>
    ${GROUP_ORDER.filter((g) => groups[g]).map((g) => `<div class="group"><h3><b>${g}</b> · ${groups[g].length}</h3>
      <div class="grid">${groups[g].sort((a, b) => a.cmc - b.cmc || a.name.localeCompare(b.name)).map((c) => tile(c, c.in_decks ? `<div class="in-decks" title="Tu única copia está en: ${esc(c.in_decks.join(", "))}${c.proxy ? " (podés proxiarla)" : ""}">${c.proxy ? "🖨" : "🔁"} ${esc(c.in_decks[0])}${c.in_decks.length > 1 ? ` +${c.in_decks.length - 1}` : ""}</div>` : c.proxy === "dual" ? '<div class="in-decks" title="No la tenés: dual original, tu mesa acepta proxy">🖨 proxy</div>' : "")).join("")}</div></div>`).join("")}
    ${S.filter === "all" && d.basics.length ? `<div class="group"><h3><b>Básicas</b></h3><div class="basics">${d.basics.map((b) => `<span class="chip">${b.n} × ${esc(b.name)}</span>`).join("")}</div></div>` : ""}`;
  $$("[data-filter]", v).forEach((c) => c.onclick = () => { S.filter = c.dataset.filter; renderDeck(); });
  $("#copyList").onclick = () => copy(d.decklist);
  $("#copyArchi").onclick = () => copy(archidektList(d), "Lista con categorías copiada: en Archidekt, Import → pegar");
  $("#handBtn").onclick = () => sampleHand(deckCopies(d));
  const whyNot = async () => {
    const name = $("#whyNotName").value.trim(); if (!name) return;
    const out = $("#whyNotOut"); out.innerHTML = '<p class="muted small">Pensando…</p>';
    try {
      const r = await api("/api/why_not", { name });
      out.innerHTML = `<div class="whynot-res"><b>${esc(r.name)}</b>${r.in_deck ? ' <span class="chip accent">está en el mazo</span>' : ""}<ul class="why">${r.lines.map((l) => `<li>${esc(l)}</li>`).join("")}</ul>
        ${r.in_deck ? "" : '<button class="btn sm" id="whyNotPin">📌 Meter y rearmar</button>'}</div>`;
      const wp = $("#whyNotPin"); if (wp) wp.onclick = () => { pinCard(r.name, "must"); $("#buildBtn").click(); };
    } catch (e) { out.innerHTML = `<p class="small">${esc(e.message)}</p>`; }
  };
  $("#whyNotBtn").onclick = whyNot;
  $("#whyNotName").onkeydown = (e) => { if (e.key === "Enter") whyNot(); };
  $("#dlReport").onclick = () => download(`${d.commanders[0].name.split(",")[0]} - B${d.bracket}.md`, d.report + "\n\n```\n" + d.decklist + "\n```\n");
}
async function copy(text, msg = "Lista copiada: pegala en Archidekt o Moxfield") {
  try { await navigator.clipboard.writeText(text); }
  catch { const ta = document.createElement("textarea"); ta.value = text; document.body.append(ta); ta.select(); document.execCommand("copy"); ta.remove(); }
  toast(msg);
}
function download(name, text) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type: "text/markdown" })); a.download = name; a.click();
}

/* ===================== combos ===================== */
function comboCard(k, i) {
  return `<div class="combo">
    <div class="combo-cards">${k.cards.map((c) => {
      if (!CARDS.has(c.name)) CARDS.set(c.name, { name: c.name, image: c.image, url: "" });
      return `<div class="tile ${c.missing ? "missing" : ""}" data-card="${esc(c.name)}"><img src="${c.image}" loading="lazy">
        <div class="zone">${c.missing ? "⚠ te falta en el mazo" : (c.zones.length ? "en " + c.zones.join(" / ") : "")}</div></div>`;
    }).join("")}</div>
    <p>${esc(k.summary)}</p>
    <h4>Qué logra</h4><div class="chips produces">${k.produces.map((p) => `<span class="chip">${esc(p)}</span>`).join("")}</div>
    ${(k.requires || []).length ? `<h4>Además necesitás</h4><p>${k.requires.map(esc).join("; ")}</p>` : ""}
    ${k.prerequisites ? `<h4>Qué necesitás antes</h4><p>${esc(k.prerequisites)}</p>` : ""}
    ${k.mana ? `<h4>Maná necesario</h4><p>${manaCost(k.mana)}</p>` : ""}
    <h4>Paso a paso <span class="muted" style="text-transform:none">(en inglés, de Commander Spellbook)</span></h4><ol>${k.steps.map((s) => `<li>${esc(s)}</li>`).join("")}</ol>
    ${k.url ? `<p class="small"><a href="${k.url}" target="_blank" style="color:var(--accent2)">Ver en Commander Spellbook ↗</a></p>` : '<p class="small muted">Línea armada por Underdeck con combos de tu mazo.</p>'}</div>`;
}
function comboFold(k) {
  return `<details class="combo-fold"><summary>${k.wins ? "🏆 " : "♾ "}${esc(k.cards.map((c) => c.name).join(" + "))}${k.missing.length ? ` <span class="muted small">(sumar: ${esc(k.missing.join(", "))})</span>` : ""}${k.offplan ? ` <span class="muted small">· fuera del plan, otra línea posible</span>` : ""}</summary>${comboCard(k)}</details>`;
}
function comboGroups(list) {
  let out = "", last = null;
  for (const k of list) {
    if (k.group && k.group !== last) { out += `<h4 class="combo-group">${esc(k.group)}</h4>`; last = k.group; }
    out += comboFold(k);
  }
  return out;
}
function renderCombos(included, almost, target, extra = [], extraTitle = "") {
  const el = target === "combos" ? $("#combosView") : target;
  const cc = $("#comboCount");
  if (target === "combos") { cc.textContent = included.length; cc.classList.toggle("hidden", !included.length); }
  el.innerHTML = (included.length ? included.map(comboCard).join("")
    : `<div class="empty"><div class="empty-icon">♾</div><p>${target === "combos" ? "Este mazo no incluye combos. En Bracket 3 no se permiten combos infinitos de 2 cartas; en Bracket 4 la app mete hasta 2 si los tenés." : "Sin combos."}</p></div>`)
    + (extra.length ? `<h3>${esc(extraTitle)}</h3><p class="muted small">Primero las que ganan; dentro de eso, comandante + 1 carta, después 2 cartas y después 3. Dentro de cada grupo, las más baratas de armar y sin requisitos raros.</p>` + comboGroups(extra) : "")
    + (almost.length ? `<h3>Combos a una carta, y esa carta la tenés</h3>` + almost.map(comboFold).join("") : "");
}

/* ===================== upgrades ===================== */
const BUDGETS = [[0, "sin límite"], [1, "hasta US$ 1"], [5, "hasta US$ 5"], [20, "hasta US$ 20"], [50, "hasta US$ 50"]];
let BUDGET = +(localStorage.getItem("ud_budget") || 0);
const priceTxt = (p) => p == null ? "sin precio" : `US$ ${p < 10 ? p.toFixed(2) : p.toFixed(0)}`;
function standInsHtml() {  // key cards of the commander's lists you don't own, and what of yours covers them (Lucas 9/12)
  const si = S.deck.stand_ins || [];
  if (!si.length) return "";
  const row = (d) => {
    const pct = `${Math.round(100 * d.rate)}% de las listas de ${esc(d.source)}`;
    const sub = d.stand_in ? `<b>${esc(d.stand_in.name)}</b> <span class="muted small">(${d.in_deck ? "ya está en el mazo" : "la tenés, no entró"}) · ${esc(d.why)}</span>`
      : `<span class="muted">no tenés nada que haga lo mismo</span>`;
    return `<li><a href="${esc(d.missing.url)}" target="_blank" rel="noopener">${esc(d.missing.name)}</a> <span class="muted small">${pct}</span> → ${sub}</li>`;
  };
  return `<h3>Cartas clave que no tenés, y con qué las cubrís</h3>
    <p class="muted small">Lo que más juegan las listas de tu comandante y no está en tu colección. Al lado, la carta tuya que hace ese trabajo (en un combo, la que cumple el mismo papel en la misma línea).</p>
    <ul class="standins">${si.map(row).join("")}</ul><h3>Mejoras para comprar</h3>`;
}
function renderUpgrades() {
  const all = S.deck.upgrades;
  const u = all.filter((c) => !BUDGET || (c.price != null && c.price <= BUDGET)).slice(0, 18);
  const total = u.reduce((s, c) => s + (c.price || 0), 0);
  $("#upgradesView").innerHTML = standInsHtml() + (all.length ? `<p class="muted">Cartas que <b>no tenés</b> y que, según el mismo puntaje (función + sinergia, no popularidad), mejorarían más este mazo. Precios de Scryfall (TCGplayer, la versión más barata no siempre).</p>
    <div class="toolbar"><label class="small muted" for="budgetSel">Precio por carta:</label>
      <select id="budgetSel">${BUDGETS.map(([v, l]) => `<option value="${v}" ${v === BUDGET ? "selected" : ""}>${l}</option>`).join("")}</select>
      <span class="muted small">${u.length} cartas · ≈ ${priceTxt(total)} en total</span></div>
    ${u.length ? `<div class="grid">${u.map((c) => tile(c, `<div class="price">${priceTxt(c.price)}</div>`)).join("")}</div>` : `<div class="empty">Nada que mejore el mazo en ese precio.</div>`}`
    : `<div class="empty">Nada para sugerir.</div>`);
  const sel = $("#budgetSel");
  if (sel) sel.onchange = () => { BUDGET = +sel.value; localStorage.setItem("ud_budget", BUDGET); renderUpgrades(); };
}

/* ===================== analyze ===================== */
$("#analyzeBtn").onclick = async () => {
  const deck = $("#deckText").value.trim();
  if (!deck) return toast("Pegá la lista del mazo", true);
  const btn = $("#analyzeBtn"); btn.disabled = true;
  try {
    status("Analizando…");
    const { job } = await api("/api/analyze", { deck, commander: S.commander, partner: S.partner, bracket: S.bracket, themes: S.themes || null });
    S.analysis = await waitJob(job, status); renderAnalysis();
  } catch (e) { toast(e.message, true); }
  status(); btn.disabled = false;
};
/* ===================== your own cuts on the full list: dejar / sacar / reemplazar ===================== */
const editKey = (a) => "ud_edit:" + a.commander_names.join("+");
function getEdit(a) {
  try { const e = JSON.parse(localStorage.getItem(editKey(a))); if (e && e.marks) return e; } catch { /* new */ }
  return { marks: {}, changes: [] };
}
function setEdit(a, e) { localStorage.setItem(editKey(a), JSON.stringify(e)); }
function editedList(a, e) {  // the deck text with your changes applied (commander tagged for Archidekt/Moxfield)
  const outs = new Set(e.changes.map((c) => c.out));
  const lines = a.deck_list.filter((c) => !outs.has(c.name)).map((c) => `${c.n} ${c.name}${c.commander ? " [Commander]" : ""}`);
  e.changes.forEach((c) => { if (c.in) lines.push(`1 ${c.in.name}`); });
  const basics = e.changes.filter((c) => !c.in).length;
  if (!basics) return lines.join("\n");
  // a cut with nothing better in the collection becomes the deck's most common basic
  const main = a.deck_list.filter((c) => /^(Plains|Island|Swamp|Mountain|Forest)$/.test(c.name)).sort((x, y) => y.n - x.n)[0];
  return lines.join("\n") + `\n${basics} ${main ? main.name : "Wastes"}`;
}
async function askReplacements(a, name, e) {
  const taken = e.changes.filter((c) => c.in && c.out !== name).map((c) => c.in.name);
  const deck = a.deck_list.map((c) => `${c.n} ${c.name}${c.commander ? " [Commander]" : ""}`).join("\n");
  status(`Buscando reemplazos para ${name}…`);
  try {
    return await api("/api/replace", { deck, card: name, commander: a.commander_names[0], partner: a.commander_names[1] || null,
      bracket: +S.plan, themes: S.themes || null, exclude: taken });
  } finally { status(); }
}
function chooseReplacement(a, r, onPick) {
  const m = $("#modal");
  r.options.forEach((o) => CARDS.set(o.name, o)); CARDS.set(r.out.name, r.out);
  $(".modal-card", m).innerHTML = `<div style="grid-column:1/-1"><h2>Reemplazar ${esc(r.out.name)}</h2>
    <p class="muted small">${r.options.length ? (r.same_job ? "De tu colección, primero las que hacen el mismo trabajo." : "En tu colección no hay nada que haga exactamente lo mismo: estas son las mejores para ese lugar.") : "No encontré nada en tu colección para ese lugar."}</p>
    <div class="repl-list">${r.options.map((o, i) => `<div class="repl"><div data-card="${esc(o.name)}"><img src="${o.image}" loading="lazy"></div>
      <div><b>${esc(o.name)}</b> ${o.underdog ? "⭐" : ""}<ul class="why ${o.same ? "good" : ""}">${o.why_in.map((w) => `<li>${esc(w)}</li>`).join("")}</ul>
      <button class="btn sm primary" data-opt="${i}">Poner esta</button></div></div>`).join("")}</div>
    <div class="row" style="margin-top:10px"><button class="btn sm" data-opt="-1">Sacarla sin reemplazo (una básica)</button><button class="btn" id="mClose">Cancelar</button></div></div>`;
  m.classList.remove("hidden");
  $("#mClose").onclick = () => m.classList.add("hidden");
  $$("[data-opt]", m).forEach((b) => b.onclick = () => { m.classList.add("hidden"); onPick(+b.dataset.opt >= 0 ? r.options[+b.dataset.opt] : null); });
}
function fullListBox(a, e) {
  if (!a.deck_list) return "";
  const byName = Object.fromEntries(a.cards.map((c) => [c.name, c]));
  const outs = Object.fromEntries(e.changes.map((c) => [c.out, c]));
  const groups = {};
  a.deck_list.filter((c) => !c.commander).forEach((d) => { const c = byName[d.name] || { name: d.name, group: "Otros" }; (groups[c.group || "Otros"] ||= []).push([c, d.n]); });
  const row = ([c, n]) => {
    const mk = e.marks[c.name]; const ch = outs[c.name];
    return `<div class="fl-row ${mk === "keep" ? "kept" : ""} ${ch ? "cut" : ""}"><span class="fl-name" data-card="${esc(c.name)}">${n > 1 ? n + " " : ""}${esc(c.name)}</span>
      <span class="muted small fl-roles">${esc((c.reasons || []).slice(0, 2).join(" · "))}</span>
      ${ch ? `<span class="small fl-to">→ ${ch.in ? esc(ch.in.name) : "básica"}</span>` : ""}
      <span class="fl-btns">${c.group === "Tierras" && /^(Plains|Island|Swamp|Mountain|Forest|Wastes)$/.test(c.name) ? "" : `
        <button class="chip btnlike ${mk === "keep" ? "on" : ""}" data-fl="keep" data-name="${esc(c.name)}" title="No me la sugieras sacar">✓ Dejar</button>
        <button class="chip btnlike ${ch && ch.auto ? "on" : ""}" data-fl="out" data-name="${esc(c.name)}" title="Sacala; poné lo mejor de mi colección para ese lugar">✕ Sacar</button>
        <button class="chip btnlike ${ch && !ch.auto ? "on" : ""}" data-fl="swap" data-name="${esc(c.name)}" title="Mostrame opciones para elegir">⇄ Reemplazar</button>`}</span></div>`;
  };
  const changes = e.changes.length ? `<div class="box fl-changes"><h4>Tus cambios (${e.changes.length})</h4>${e.changes.map((c) => `<div class="swap mini">
      <div class="out" data-card="${esc(c.out)}">${CARDS.get(c.out) && CARDS.get(c.out).image ? `<img src="${CARDS.get(c.out).image}" loading="lazy">` : esc(c.out)}</div><div class="arrow">→</div>
      <div ${c.in ? `data-card="${esc(c.in.name)}"` : ""}>${c.in ? `<img src="${c.in.image}" loading="lazy">` : '<span class="muted small">básica</span>'}</div>
      <div><b>${esc(c.out)}</b> → <b>${c.in ? esc(c.in.name) : "una básica"}</b>${c.in && c.in.why_in ? `<ul class="why good">${c.in.why_in.map((w) => `<li>${esc(w)}</li>`).join("")}</ul>` : ""}
        <button class="btn sm" data-fl="swap" data-name="${esc(c.out)}">Elegir otra</button> <button class="btn sm ghost" data-undo="${esc(c.out)}">Deshacer</button></div></div>`).join("")}
    <div class="row"><button class="btn sm" id="flCopy">📋 Copiar lista con mis cambios</button><button class="btn sm primary" id="flReanalyze">Analizar de nuevo con mis cambios</button></div></div>` : "";
  const nKeep = Object.values(e.marks).filter((x) => x === "keep").length;
  return `<h3 id="fullList">Tu lista completa</h3>
    <p class="muted small">Marcá cada carta: <b>Dejar</b> (no te la vuelvo a sugerir sacar), <b>Sacar</b> (pongo lo mejor de tu colección para ese lugar, primero algo que haga lo mismo) o <b>Reemplazar</b> (te muestro opciones para elegir). Las sugerencias de arriba ya respetan lo que dejaste.${nKeep ? ` Dejaste ${nKeep}.` : ""}</p>
    ${changes}
    <div class="full-list">${GROUP_ORDER.filter((g) => groups[g]).map((g) => `<div class="fl-group"><h4>${g} · ${groups[g].reduce((s, x) => s + x[1], 0)}</h4>${groups[g].sort((x, y) => (x[0].cmc || 0) - (y[0].cmc || 0) || x[0].name.localeCompare(y[0].name)).map(row).join("")}</div>`).join("")}</div>`;
}
function bindFullList(a) {
  const v = $("#analysisView"); const e = getEdit(a);
  const rerender = () => { const y = window.scrollY; renderAnalysis(); window.scrollTo(0, y); };
  const cmdNames = a.commander_names;
  $$("[data-fl]", v).forEach((b) => b.onclick = async (ev) => {
    ev.stopPropagation();
    const name = b.dataset.name; const kind = b.dataset.fl;
    if (kind === "keep") {
      const on = e.marks[name] === "keep";
      if (on) delete e.marks[name]; else { e.marks[name] = "keep"; e.changes = e.changes.filter((c) => c.out !== name); }
      setEdit(a, e); rerender();
      try { await api("/api/keep", on ? { commanders: cmdNames, card: name, remove: true } : { commanders: cmdNames, card: name, reason: "la dejo (marcada en la lista)" }); } catch { /* local mark still works */ }
      return toast(on ? `«${name}» vuelve a las sugerencias` : `«${name}» queda: no te la sugiero sacar`);
    }
    try {
      const r = await askReplacements(a, name, e);
      const put = (opt, auto) => {
        delete e.marks[name];
        e.changes = e.changes.filter((c) => c.out !== name).concat([{ out: name, in: opt, auto }]);
        setEdit(a, e); rerender();
      };
      if (kind === "out") {
        if (!r.options.length) { toast("No encontré nada en tu colección para ese lugar: va una básica"); put(null, true); }
        else { put(r.options[0], true); toast(`Saqué ${name}: entra ${r.options[0].name}. Tocá «Elegir otra» para ver opciones.`); }
      } else chooseReplacement(a, r, (opt) => put(opt, false));
    } catch (err) { toast(err.message, true); }
  });
  $$("[data-undo]", v).forEach((b) => b.onclick = () => { e.changes = e.changes.filter((c) => c.out !== b.dataset.undo); setEdit(a, e); rerender(); });
  $$("[data-apply]", v).forEach((b) => b.onclick = () => {
    const P = (a.plans || {})[S.plan] || a; const s = P.swaps[+b.dataset.apply];
    e.changes = e.changes.filter((c) => c.out !== s.out.name).concat([{ out: s.out.name, in: Object.assign({}, s.in, { why_in: s.better }), auto: false }]);
    setEdit(a, e); rerender(); toast(`Anotado en «Tus cambios»: ${s.out.name} → ${s.in.name}`);
  });
  $$("[data-cat-opt]", v).forEach((b) => b.onclick = () => {
    const [ci, ri, oi] = b.dataset.catOpt.split(":").map(Number);
    S.catPick = Object.assign({}, S.catPick, { [`${S.plan}:${ci}:${ri}`]: oi }); rerender();
  });
  $$("[data-cat-apply]", v).forEach((b) => b.onclick = () => {
    const P = (a.plans || {})[S.plan] || a; const [ci, ri] = b.dataset.catApply.split(":").map(Number);
    const row = P.categories[ci].rows[ri]; const opt = row.options[(S.catPick || {})[`${S.plan}:${ci}:${ri}`] || 0];
    e.changes = e.changes.filter((c) => c.out !== row.out.name).concat([{ out: row.out.name, in: Object.assign({}, opt, { why_in: [`Aporta ${P.categories[ci].label.toLowerCase()}, que es lo que le falta al mazo.`] }), auto: false }]);
    setEdit(a, e); rerender(); toast(`Anotado en «Tus cambios»: ${row.out.name} → ${opt.name}`);
  });
  const cp = $("#flCopy"); if (cp) cp.onclick = () => copy(editedList(a, e), "Lista con tus cambios copiada: pegala en Archidekt o Moxfield");
  const re = $("#flReanalyze"); if (re) re.onclick = () => {
    $("#deckText").value = editedList(a, e);
    setEdit(a, { marks: e.marks, changes: [] });
    $("#analyzeBtn").click();
  };
}
/* weak categories (Lucas 11/12): what the deck lacks for the bracket, and good cards for it, only for weak cards */
function categoriesBox(P, E) {
  const cats = (P.categories || []);
  const short = cats.filter((c) => c.status === "floja");
  if (!cats.length) return "";
  const pill = (c) => `<span class="chip ${c.status === "floja" ? "bad" : c.status === "justa" ? "" : "good"}" title="${c.status === "floja" ? "Le falta" : c.status === "justa" ? "Justo" : "Bien"}">${c.status === "floja" ? "⚠" : c.status === "justa" ? "≈" : "✓"} ${esc(c.label)} ${c.have}/${c.target}</span>`;
  const card = (x, extra) => { CARDS.set(x.name, x); return `<div data-card="${esc(x.name)}" ${extra || ""}><img src="${x.image}" loading="lazy"></div>`; };
  return `<h3>Categorías</h3><div class="chips cat-pills">${cats.map(pill).join("")}</div>
    ${short.map((c) => {
      const ci = cats.indexOf(c);
      const rows = c.rows.filter((r) => E.marks[r.out.name] !== "keep");
      return `<div class="box cat"><h4>${esc(c.label)}: tenés ${c.have}, para este bracket conviene ${c.target}</h4>
        ${c.note ? `<p class="muted small">${esc(c.note)}</p>` : ""}
        ${rows.map((r) => {
          const ri = c.rows.indexOf(r); const pick = (S.catPick || {})[`${S.plan}:${ci}:${ri}`] || 0; const o = r.options[pick] || r.options[0];
          return `<div class="swap">${card(r.out, 'class="out"')}<div class="arrow">→</div>${card(o)}
            <div><b>Sacá ${esc(r.out.name)}</b><ul class="why"><li>Es de las más flojas del mazo y no hace nada que le falte.</li></ul>
            <b>Poné ${esc(o.name)}</b> ${o.underdog ? "⭐" : ""}${o.proxy === "dual" ? ' <span class="chip">🖨 proxy</span>' : ""}
            ${r.options.length > 1 ? `<div class="chips">${r.options.map((x, oi) => `<span class="chip btnlike ${oi === pick ? "on" : ""}" data-cat-opt="${ci}:${ri}:${oi}">${esc(x.name)}</span>`).join("")}</div>` : ""}
            <button class="btn sm primary" data-cat-apply="${ci}:${ri}">Aplicar este cambio</button> <button class="btn sm" data-keep="${esc(r.out.name)}">Explicar por qué la juego</button><div class="keep-form" hidden></div></div></div>`;
        }).join("")}
        ${!c.rows.length && c.options.length ? `<div class="cat-opts">${c.options.map((x) => card(x)).join("")}</div>` : ""}
      </div>`;
    }).join("")}`;
}
function renderAnalysis() {
  const a = S.analysis; const v = $("#analysisView");
  const E = a.deck_list ? getEdit(a) : { marks: {}, changes: [] };
  a.cards.forEach((c) => { if (!CARDS.has(c.name)) CARDS.set(c.name, c); });
  a.commanders.forEach((c) => CARDS.set(c.name, c));
  const viol = Object.entries(a.violations).filter(([, l]) => l.length);
  if (!S.plan || !(a.plans || {})[S.plan]) S.plan = String(a.target || S.bracket);
  const P0 = (a.plans || {})[S.plan] || a;  // the proposal for the bracket you want to take the deck to
  const P = Object.assign({}, P0, { swaps: P0.swaps.map((s, i) => Object.assign({ i }, s)).filter((s) => E.marks[s.out.name] !== "keep") });
  const optSwaps = P.swaps.filter((s) => !s.gap);
  const planHelp = { 3: "Casual potenciado: hasta 3 Game Changers, sin infinitos de 2 cartas ni destrucción de tierras.",
    4: "Optimizado: cualquier carta legal, mejores cartas para tu plan.", 5: "cEDH: velocidad, maná rápido, tutores, interacción barata y combos compactos." };
  v.innerHTML = `
    <div class="deck-head" style="margin-top:20px">
      <div class="cmd">${a.commanders.map((c) => `<img src="${c.image}" data-card="${esc(c.name)}">`).join("")}</div>
      <div>
        <h1>${esc(a.commanders.map((c) => c.name).join(" + "))}</h1>
        <div style="display:flex;gap:24px;align-items:center;margin:8px 0">
          <div><div class="muted small">Bracket estimado</div><div class="big-num">${a.bracket_estimate}</div></div>
          <div class="chips"><span class="chip">${a.size} cartas</span><span class="chip">${a.lands} tierras</span><span class="chip">CMC prom. ${a.avg_cmc}</span>
            ${a.themes.map((t) => `<span class="chip accent">${esc(t)}</span>`).join("")}</div>
        </div>
        ${a.bracket_reasons && a.bracket_reasons.length ? `<details class="box small"><summary>¿Por qué Bracket ${a.bracket_estimate}?</summary><ul>${a.bracket_reasons.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></details>` : ""}
        ${a.unknown.length ? `<div class="alert warn">No reconocí: ${esc(a.unknown.join(", "))}</div>` : ""}
        ${a.illegal.length ? `<div class="alert bad">Fuera de identidad o ilegales: ${esc(a.illegal.join(", "))}</div>` : ""}
        ${viol.map(([b, l]) => `<div class="alert ${b === "3" ? "warn" : "bad"}"><b>Para Bracket ${b} habría que sacar:</b><ul>${l.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>`).join("")}
        <div class="stats"><div class="box"><h4>Roles</h4>${roleBars(a.roles)}</div><div class="box"><h4>Curva de maná</h4>${curveChart(a.curve)}${manaBox(a.mana)}</div></div>
      </div>
    </div>
    <div class="two">
      ${planBox(a.plan)}
      <div class="box"><h4>Fortalezas</h4><ul class="list-good">${a.strengths.map((s) => `<li>${esc(s)}</li>`).join("") || "<li>Nada destacado</li>"}</ul></div>
      <div class="box"><h4>Debilidades</h4><ul class="list-bad">${a.weaknesses.map((s) => `<li>${esc(s)}</li>`).join("") || "<li>Nada grave</li>"}</ul></div>
    </div>
    ${goldfishBox(a.goldfish)}
    <h3>¿A qué bracket lo querés llevar?</h3>
    <div class="segmented plan-seg" id="planSeg">${["3", "4", "5"].map((b) => `<button data-plan="${b}" class="${b === S.plan ? "active" : ""}">Bracket ${b}${b === "5" ? " (cEDH)" : ""}</button>`).join("")}</div>
    <p class="muted small">${planHelp[S.plan]}</p>
    ${(P.cuts || []).length ? `<h3>Para que entre en Bracket 3 hay que sacar</h3>${P.cuts.map((c) => {
      CARDS.set(c.out.name, c.out); if (c.in) CARDS.set(c.in.name, c.in);
      return `<div class="swap"><div class="out" data-card="${esc(c.out.name)}"><img src="${c.out.image}" loading="lazy"></div><div class="arrow">→</div>
        ${c.in ? `<div data-card="${esc(c.in.name)}"><img src="${c.in.image}" loading="lazy"></div>` : "<div></div>"}
        <div><b>Sacá ${esc(c.out.name)}</b><ul class="why"><li>${esc(c.why)}</li></ul>
        ${c.in ? `<b>Poné ${esc(c.in.name)}</b> ${c.in.underdog ? "⭐" : ""}<ul class="why good"><li>De tu colección, hace un trabajo parecido y entra en Bracket 3.</li></ul>` : `<ul class="why good"><li>Reemplazala por una tierra básica.</li></ul>`}</div></div>`;
    }).join("")}` : ""}
    ${P.verdict && P.verdict.text ? `<div class="alert ${P.verdict.ok ? "good" : "warn"} verdict">${P.verdict.ok ? "✅ " : ""}${esc(P.verdict.text)}</div>` : ""}
    ${categoriesBox(P, E)}
    ${optSwaps.length ? `<details class="box optional" style="margin:14px 0" ${P.verdict && P.verdict.ok ? "" : "open"}><summary style="color:var(--text)">Mejoras opcionales de eficiencia (${optSwaps.length}): no hacen falta, son por si querés</summary><p class="muted small">Si alguna está ahí por algo, tocá «Explicar por qué la juego», escribí tu motivo y no la vuelvo a sugerir para este comandante. Tu explicación queda guardada.</p>${optSwaps.map((s) => {
      CARDS.set(s.out.name, s.out); CARDS.set(s.in.name, s.in);
      return `<div class="swap"><div class="out" data-card="${esc(s.out.name)}"><img src="${s.out.image}" loading="lazy"></div><div class="arrow">→</div>
        <div data-card="${esc(s.in.name)}"><img src="${s.in.image}" loading="lazy"></div>
        <div><b>Sacá ${esc(s.out.name)}</b><ul class="why">${s.why.map((w) => `<li>${esc(w)}</li>`).join("")}</ul>
        <b>Poné ${esc(s.in.name)}</b> ${s.in.underdog ? "⭐" : ""}${s.in.proxy === "dual" ? ' <span class="chip" title="No la tenés: dual original, tu mesa acepta proxy">🖨 proxy</span>' : ""}<ul class="why good">${(s.better.length ? s.better : ["Puntaje más alto en general."]).map((w) => `<li>${esc(w)}</li>`).join("")}</ul>
        <button class="btn sm primary" data-apply="${s.i}">Aplicar este cambio</button> <button class="btn sm" data-keep="${esc(s.out.name)}">Explicar por qué la juego</button><div class="keep-form" hidden></div></div></div>`;
    }).join("")}</details>` : ""}
    ${P.weakest.length ? `<h3>Las cartas más flojas, según la app</h3><div class="weak-list">${P.weakest.map((c) => {
      CARDS.set(c.name, c);
      return `<div class="weak"><div data-card="${esc(c.name)}"><img src="${c.image}" loading="lazy"></div><div><b>${esc(c.name)}</b>
        <ul class="why">${c.why_weak.map((w) => `<li>${esc(w)}</li>`).join("")}</ul><button class="btn sm" data-keep="${esc(c.name)}">Explicar por qué la juego</button><div class="keep-form" hidden></div></div></div>`;
    }).join("")}</div>` : ""}
    ${a.protected.length ? `<details class="box" style="margin:14px 0" ${a.protected.some((p) => p.mine) ? "open" : ""}><summary style="color:var(--text)">Cartas que no toco (${a.protected.length})</summary>
      <ul class="why">${a.protected.map((p) => `<li><b>${esc(p.name)}</b>: ${esc(p.why)} ${p.mine ? `<button class="link" data-keep="${esc(p.name)}" data-reason="${esc(p.reason)}">editar</button> <button class="link" data-unkeep="${esc(p.name)}">deshacer</button><div class="keep-form" hidden></div>` : ""}${p.reply && p.reply.length ? `<div class="reply ${p.kind === "discusión" ? "push" : ""}"><b>Underdeck:</b> ${p.reply.map(esc).join(" ")}</div>` : ""}</li>`).join("")}</ul></details>` : ""}
    ${fullListBox(a, E)}
    <h3>Combos</h3><div id="anCombos"></div>
    <div class="toolbar"><span class="spacer"></span><button class="btn sm" id="dlAnalysis">⬇ Descargar reporte</button></div>`;
  renderCombos(a.combos, a.almost, $("#anCombos"), a.collection_combos || [], "Los mejores combos de tu colección para este comandante");
  $$("#planSeg button", v).forEach((b) => b.onclick = () => { S.plan = b.dataset.plan; renderAnalysis(); $("#planSeg").scrollIntoView({ block: "start" }); });
  const cmdNames = a.commanders.map((c) => c.name);
  const saveKeep = async (card, body, msg) => {
    await api("/api/keep", { commanders: cmdNames, card, ...body });
    toast(msg);
    $("#analyzeBtn").click();
  };
  $$("[data-keep]", v).forEach((b) => b.onclick = (e) => {
    e.stopPropagation();
    const form = b.parentElement.querySelector(".keep-form");
    if (!form.hidden) { form.hidden = true; return; }
    form.hidden = false;
    form.innerHTML = `<textarea rows="2" placeholder="Ej: pieza de stax que frena combos rivales; la uso con Protean Hulk…">${esc(b.dataset.reason || "")}</textarea>
      <div><button class="btn sm primary">Guardar</button> <button class="btn sm ghost">Cancelar</button></div>`;
    const [ok, cancel] = form.querySelectorAll("button");
    form.querySelector("textarea").focus();
    cancel.onclick = (ev) => { ev.stopPropagation(); form.hidden = true; };
    ok.onclick = (ev) => {
      ev.stopPropagation();
      const reason = form.querySelector("textarea").value.trim();
      saveKeep(b.dataset.keep, { reason }, `Guardado: «${b.dataset.keep}» ${reason ? "con tu motivo" : "queda marcada"}. Vuelvo a analizar…`);
    };
  });
  $$("[data-unkeep]", v).forEach((b) => b.onclick = (e) => {
    e.stopPropagation();
    saveKeep(b.dataset.unkeep, { remove: true }, `«${b.dataset.unkeep}» vuelve a entrar en las sugerencias. Vuelvo a analizar…`);
  });
  $("#dlAnalysis").onclick = () => download(`Análisis ${a.commanders[0].name.split(",")[0]}.md`, a.report);
  if (a.deck_list) bindFullList(a);
}

/* ===================== commander recommendations ===================== */
function setCommander(names) {
  S.commander = names[0]; S.partner = names[1] || null;
  $("#cmdInput").value = names[0];
  $("#partnerInput").value = names[1] || "";
  if (names[1]) $("#partnerBox").classList.remove("hidden");
  const c = CARDS.get(names[0]);
  $("#cmdPreview").innerHTML = c && c.image ? `<img src="${c.image}">` : "";
  loadThemes(); renderPins();
}
function recCard(r) {
  r.commanders.forEach((c) => { if (!CARDS.has(c.name)) CARDS.set(c.name, { name: c.name, image: c.image }); });
  r.key_cards.forEach((c) => { if (!CARDS.has(c.name)) CARDS.set(c.name, { name: c.name, image: c.image, underdog: c.underdog }); });
  const m = r.meta;
  const ROLE = { ramp: "ramp", interaction: "interacción", draw: "robo", wipe: "wipes", wincon: "wincons", protection: "protección", tutor: "tutores" };
  return `<div class="rec">
    <div class="imgs">${r.commanders.map((c) => `<img src="${c.image}" data-card="${esc(c.name)}">`).join("")}</div>
    <div>
      <h4><span class="tier ${r.tier}">${r.tier}</span>${esc(r.name)} ${pips(r.identity)}</h4>
      <div class="meta">Puntaje ${r.score.toFixed(0)} · calidad media ${r.quality} · ${r.on_plan} cartas en el plan · ${r.fast_mana} de maná rápido · ${r.tutors} tutores</div>
      ${m ? `<div class="meta">🏆 Torneos (6 meses): ${m.entries} mazos, ${m.top_cuts} top cuts (${(100 * m.top_cuts / Math.max(1, m.entries)).toFixed(0)}%)</div>` : ""}
      <div class="chips">${r.themes.slice(0, 4).map((t) => `<span class="chip">${esc(t)}</span>`).join("")}</div>
      ${r.combos.length ? `<div class="meta">♾ ${esc(r.combos[0].cards.join(" + "))}</div>` : ""}
      ${r.weak_roles.length ? `<div class="meta" style="color:var(--warn)">Te falta: ${r.weak_roles.map((x) => ROLE[x] || x).join(", ")}</div>` : ""}
      <div class="keys">${r.key_cards.map((c) => `<img src="${c.image}" data-card="${esc(c.name)}" title="${esc(c.name)}">`).join("")}</div>
      <div class="actions"><button class="btn sm" data-build='${esc(JSON.stringify(r.commanders.map((c) => c.name)))}'>Armar este mazo</button></div>
    </div></div>`;
}
$("#recBtn").onclick = async () => {
  const btn = $("#recBtn"); btn.disabled = true;
  try {
    status("Evaluando comandantes… (tarda un minuto)");
    const { job } = await api("/api/recommend", { bracket: S.bracket, owned: true });
    const r = await waitJob(job, status);
    const provenTitle = r.bracket >= 5 ? "🏆 Probados en torneos" : "👑 Los más jugados";
    const provenHelp = r.bracket >= 5 ? (r.meta_available ? "Comandantes con resultados reales en torneos cEDH (EDHTop16), ponderados por lo que podés armar con tu colección." : "No pude bajar datos de torneos; se ordenan solo por tu colección.")
      : "Comandantes conocidos, ordenados por lo fuerte que te queda el mazo con tu colección.";
    $("#recsView").innerHTML = `<div class="rec-cols">
      <div><h3>${provenTitle}</h3><p class="muted small">${provenHelp}</p>${r.proven.map(recCard).join("") || '<p class="muted">Nada para mostrar.</p>'}</div>
      <div><h3>⭐ Underdogs</h3><p class="muted small">${r.bracket >= 5 ? "Casi sin presencia en torneos, pero tu colección los hace fuertes." : "Comandantes poco jugados que con tus cartas quedan fuertes."}</p>${r.underdogs.map(recCard).join("") || '<p class="muted">Nada para mostrar.</p>'}</div>
    </div>`;
    $$("[data-build]").forEach((b) => b.onclick = (e) => { e.stopPropagation(); setCommander(JSON.parse(b.dataset.build)); $("#buildBtn").click(); });
  } catch (e) { toast(e.message, true); }
  status(); btn.disabled = false;
};

function goldfishBox(g) {
  if (!g || !g.summary || !g.summary.length) return "";
  const c = g.commander;
  const bar = (v) => `<div class="gf-bar"><div style="width:${v}%"></div></div>`;
  return `<div class="box goldfish"><h4>Cómo arranca (${g.games} partidas solo, sin rivales)</h4>
    <ul>${g.summary.map((l) => `<li>${esc(l)}</li>`).join("")}</ul>
    ${c ? `<div class="gf-row small muted">${c.name.split(",")[0]} en juego para el turno:</div>
      <div class="gf-turns">${Object.entries(c.by_turn).filter(([t]) => +t >= 2 && +t <= 7).map(([t, v]) => `<div><span class="small">T${t}</span>${bar(v)}<span class="small">${v}%</span></div>`).join("")}</div>` : ""}
    <p class="muted small">Es una guía: juega tierras y ramp barato, pero no castea robo ni tutores, así que en una partida real ves un poco más de cartas.</p></div>`;
}
/* sample hand: shuffle the 99 in the browser */
function sampleHand(cards) {
  const lib = cards.slice();
  for (let i = lib.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [lib[i], lib[j]] = [lib[j], lib[i]]; }
  let hand = lib.splice(0, 7); let mulls = 0;
  const m = $("#modal");
  const draw = () => {
    const lands = hand.filter((c) => c.group === "Tierras").length;
    $(".modal-card", m).innerHTML = `<div style="grid-column:1/-1"><h2>Mano de prueba</h2>
      <p class="muted small">${hand.length} cartas · ${lands} tierra${lands === 1 ? "" : "s"}${mulls ? ` · mulligan ${mulls} (el primero es gratis en multijugador)` : ""}</p>
      <div class="grid hand">${hand.map((c) => `<div class="tile" data-card="${esc(c.name)}"><img src="${c.image}" alt="${esc(c.name)}"></div>`).join("")}</div>
      <div class="row" style="margin-top:10px"><button class="btn sm" id="hDraw">Robar una</button><button class="btn sm" id="hMull">Mulligan</button><button class="btn sm" id="hNew">Mano nueva</button><button class="btn" id="mClose">Cerrar</button></div></div>`;
    $("#hDraw").onclick = () => { if (lib.length) { hand.push(lib.shift()); draw(); } };
    $("#hMull").onclick = () => { lib.push(...hand); for (let i = lib.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [lib[i], lib[j]] = [lib[j], lib[i]]; } mulls++; hand = lib.splice(0, 7); draw(); };
    $("#hNew").onclick = () => { sampleHand(cards); };
    $("#mClose").onclick = () => m.classList.add("hidden");
  };
  draw(); m.classList.remove("hidden");
}
function deckCopies(d) {  // the 99, one entry per copy, with images (basics included)
  const out = d.cards.slice();
  (d.basics || []).forEach((b) => { const img = `https://api.scryfall.com/cards/named?exact=${encodeURIComponent(b.name)}&format=image&version=normal`;
    for (let i = 0; i < b.n; i++) out.push({ name: b.name, image: img, group: "Tierras" }); });
  return out;
}
const ROLE_CAT = { ramp: "Ramp", draw: "Robo", interaction: "Interacción", wipe: "Board wipes", tutor: "Tutores", protection: "Protección", wincon: "Wincons" };
function archidektList(d) {  // "1x Card [Category]": Archidekt keeps the categories when importing
  const cat = (c) => c.group === "Tierras" ? "Land" : (ROLE_CAT[(c.roles || []).find((r) => ROLE_CAT[r])] || c.group);
  return [...d.commanders.map((c) => `1x ${c.name} [Commander]`),
    ...d.cards.map((c) => `1x ${c.name} [${cat(c)}]`),
    ...(d.basics || []).map((b) => `${b.n}x ${b.name} [Land]`)].join("\n");
}
function planBox(p) {
  if (!p || !p.lines || !p.lines.length) return "";
  return `<div class="box plan-box"><h4>Plan de juego</h4><ul>${p.lines.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>`;
}

/* ===================== ¿dónde va esta carta? ===================== */
const FIT = { card: "", data: null };
setupSearch($("#fitCard"), $("#fitList"), (c) => { FIT.card = c.name; CARDS.set(c.name, c); }, (q) => `/api/cards?q=${encodeURIComponent(q)}`);
$("#fitBtn").onclick = async () => {
  const btn = $("#fitBtn"); btn.disabled = true;
  try {
    const card = FIT.card && FIT.card === $("#fitCard").value ? FIT.card : $("#fitCard").value.trim();
    if (!card) throw new Error("Escribí el nombre de una carta.");
    const url = $("#fitFolder").value.trim();
    status("Probando la carta en tus mazos…");
    const { job } = await api("/api/card_fit", { card, url, bracket: +$("#fitBracket").value });
    FIT.data = await waitJob(job, status);
    renderFit();
  } catch (e) { toast(e.message, true); }
  status(); btn.disabled = false;
};
function renderFit() {
  const d = FIT.data; if (!d) return;
  CARDS.set(d.card, { name: d.card, image: d.image });
  const q = d.quality;
  const head = { entra: "Entra", encaja: "Encaja, pero no mejora", no: "No le sirve", ya: "Ya la tiene", colores: "Fuera de colores", error: "No pude analizarlo" };
  const groups = {};
  d.rows.forEach((r) => (groups[r.status] = groups[r.status] || []).push(r));
  const row = (r) => {
    if (r.out) CARDS.set(r.out, { name: r.out, image: r.out_image });
    if (r.rival) CARDS.set(r.rival, { name: r.rival, image: r.rival_image });
    const deck = r.url ? `<a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.deck)}</a>` : esc(r.deck);
    let body = "";
    if (r.status === "entra") {
      body = `Sacaría <b class="px-name" data-card="${esc(r.out)}">${esc(r.out)}</b> (${r.out_score} → ${r.score}).`
        + (r.plan && r.plan.length ? ` Le suma: ${r.plan.map(esc).join(", ")}.` : "")
        + (r.why && r.why.length ? `<div class="muted small">${r.why.map(esc).join(" ")}</div>` : "")
        + (r.why_out && r.why_out.length ? `<div class="muted small">${esc(r.out)}: ${r.why_out.map(esc).join(" ")}</div>` : "");
    } else {
      const rv = r.rival ? `<b class="px-name" data-card="${esc(r.rival)}">${esc(r.rival)}</b>` : "";
      body = esc(r.text || "") + (!r.rival ? "" : r.rival_score >= r.score
        ? ` <span class="muted small">La más floja que hace lo mismo es ${rv} y puntúa más (${r.rival_score} contra ${r.score}).</span>`
        : r.score - r.rival_score < 1.5
          ? ` <span class="muted small">Le gana por poco a ${rv} (${r.score} contra ${r.rival_score}): no alcanza para cambiarla.</span>`
          : ` <span class="muted small">Puntúa más que ${rv} (${r.score} contra ${r.rival_score}), pero esa carta cumple un rol que el mazo necesita o es mucho más jugada: no la cambiaría.</span>`);
    }
    return `<div class="fit-row fit-${r.status}"><div class="fit-deck">${deck} <span class="muted small">B${r.bracket}</span></div><div>${body}</div></div>`;
  };
  $("#fitView").innerHTML = `
    <div class="fit-head">
      <img src="${esc(d.image)}" data-card="${esc(d.card)}" alt="${esc(d.card)}">
      <div>
        <h3 style="margin:0 0 6px">${esc(d.card)}</h3>
        <div class="fit-verdict ${d.worth ? "yes" : "no"}">${esc(d.verdict)}</div>
        <div class="muted small" style="margin-top:6px">Sola, es una carta <b>${esc(q.label)}</b>: mejor que el ${q.percentile}% de las cartas de Commander.</div>
      </div>
    </div>
    ${["entra", "encaja", "no", "ya", "colores", "error"].filter((k) => groups[k]).map((k) => `
      <h4 class="fit-group">${head[k]} (${groups[k].length})</h4>
      ${k === "colores" ? `<p class="muted small">${groups[k].map((r) => esc(r.deck)).join(" · ")}</p>` : groups[k].map(row).join("")}`).join("")}`;
}

/* ===================== proxies ===================== */
const PX = { data: null, filter: "missing", q: "", deck: "" };
$("#pxMore").onclick = () => { $("#pxDecks").classList.toggle("hidden"); };
$("#pxBtn").onclick = async () => {
  const btn = $("#pxBtn"); btn.disabled = true;
  try {
    const url = $("#pxFolder").value.trim();
    const decks = $("#pxDecks").value.split(/^\s*---\s*$/m).map((t) => t.trim()).filter(Boolean);
    if (!url && !decks.length) throw new Error("Pegá el link de tu carpeta de Archidekt (o alguna lista).");
    status("Leyendo tus mazos…");
    const { job } = await api("/api/proxies", { url, decks, min_staple: +$("#pxMin").value, policy: $("#pxPolicy").value });
    PX.data = await waitJob(job, status);
    renderProxies();
  } catch (e) { toast(e.message, true); }
  status(); btn.disabled = false;
};
function renderProxies() {
  const d = PX.data; if (!d) return;
  d.rows.forEach((r) => { if (!CARDS.has(r.name)) CARDS.set(r.name, { name: r.name, image: r.image }); });
  const q = PX.q.toLowerCase();
  if (PX.deck && !d.decks.includes(PX.deck)) PX.deck = "";
  const rows = d.rows.filter((r) => (PX.filter === "all" || r.missing > 0) && (!q || r.name.toLowerCase().includes(q)) && (!PX.deck || r.decks.includes(PX.deck)));
  const deckPx = PX.deck ? (d.by_deck[PX.deck] || []) : [];
  const nMissing = d.rows.filter((r) => r.missing > 0).length;
  const buyCost = d.rows.filter((r) => r.missing && !r.proxy_ok).reduce((s, r) => s + (r.price || 0) * r.missing, 0);
  $("#proxiesView").innerHTML = `
    <div class="px-summary">
      <div><b>${d.total_missing}</b> proxies para imprimir y <b>${d.total_buy}</b> copias reales para conseguir (${nMissing} cartas distintas), mirando ${d.decks.length} mazos.
        <div class="muted small">Proxies en tu mesa: ${esc(d.policy_label.toLowerCase())}. Lo demás tiene que ser real${d.total_buy ? ` (≈ US$ ${buyCost.toFixed(0)} según Scryfall)` : ""}.</div>
        ${PX.deck ? `<div class="small" style="margin-top:6px"><b>${esc(PX.deck)}</b>: ${deckPx.length ? `${deckPx.length} cartas para proxiar (duals que no tenés y cartas cuya copia real comparte con otros mazos). <button class="btn sm" id="pxDeckCopy">Copiar las de este mazo</button>` : "no necesita proxies."}</div>` : ""}</div>
      <div class="actions">
        <button class="btn sm" id="pxCopy" ${d.total_missing ? "" : "disabled"}>Copiar lista para imprimir</button>
        <button class="btn sm" id="pxDl" ${d.total_missing ? "" : "disabled"}>Descargar .txt</button>
        <button class="btn sm" id="pxBuy" ${d.total_buy ? "" : "disabled"}>Copiar lista para comprar</button>
      </div>
    </div>
    <div class="toolbar">
      <span class="chip btnlike ${PX.filter === "missing" ? "on" : ""}" data-pxf="missing">Me faltan</span>
      <span class="chip btnlike ${PX.filter === "all" ? "on" : ""}" data-pxf="all">Todas (${d.rows.length})</span>
      <select id="pxDeck" title="Ver solo las cartas de un mazo"><option value="">Todos los mazos</option>${d.decks.map((n) => `<option ${n === PX.deck ? "selected" : ""}>${esc(n)}</option>`).join("")}</select>
      <input id="pxSearch" placeholder="Buscar carta" value="${esc(PX.q)}" style="max-width:220px">
    </div>
    <div class="px-table-wrap"><table class="px-table">
      <thead><tr><th>Carta</th><th title="Copias en tu colección">Tenés</th><th title="Copias que usan tus mazos sumados">En mazos</th><th>Faltan</th></tr></thead>
      <tbody>${rows.map((r) => `<tr>
        <td><span class="px-name" data-card="${esc(r.name)}">${esc(r.name)}</span>
          ${r.game_changer ? '<span class="px-tag gc" title="Game Changer">GC</span>' : r.staple ? '<span class="px-tag" title="Staple: muy jugada en Commander">staple</span>' : ""}
          ${r.decks.length ? `<div class="px-decks">${r.decks.map(esc).join(" · ")}</div>` : ""}</td>
        <td>${r.owned}</td><td>${r.in_decks}</td>
        <td class="${r.missing ? "px-miss" : "px-ok"}">${r.missing ? `${r.missing} ${r.proxy_ok ? "🖨" : '<span class="muted small" title="No tenés ninguna copia real y no es una dual original: tu mesa no acepta proxy">comprar' + (r.price ? ` · US$ ${r.price.toFixed(2)}` : "") + "</span>"}` : "✓"}</td></tr>`).join("") || '<tr><td colspan="4" class="muted">Nada para mostrar.</td></tr>'}</tbody>
    </table></div>`;
  $$("[data-pxf]").forEach((c) => c.onclick = () => { PX.filter = c.dataset.pxf; renderProxies(); });
  const s = $("#pxSearch");
  s.oninput = () => { PX.q = s.value; renderProxies(); const n = $("#pxSearch"); n.focus(); n.setSelectionRange(n.value.length, n.value.length); };
  $("#pxCopy").onclick = () => copy(d.print_list, "Lista copiada: pegala en tu sitio de proxies (MPCFill, etc.)");
  $("#pxDl").onclick = () => download("proxies.txt", d.print_list + "\n");
  $("#pxBuy").onclick = () => copy(d.buy_list, "Lista de cartas para conseguir copiada");
  $("#pxDeck").onchange = () => { PX.deck = $("#pxDeck").value; renderProxies(); };
  if ($("#pxDeckCopy")) $("#pxDeckCopy").onclick = () => copy(deckPx.map((n) => `1 ${n}`).join("\n"), `Proxies de ${PX.deck} copiados`);
}

/* ===================== Archidekt decks ===================== */
async function loadFolder(url) {
  const box = $("#deckPicker"); box.innerHTML = '<span class="muted small">Cargando mazos… (en la web puede tardar unos segundos)</span>';
  try {
    const decks = await api("/api/archidekt/decks", { url });
    box.innerHTML = decks.map((d) => `<div class="deck-pick" data-deck="${d.id}">${d.image ? `<img src="${d.image}" onerror="this.remove()">` : ""}
      <div><div class="t">${esc(d.name)}</div><div class="f">${esc(d.folder || "")}</div></div></div>`).join("") || '<span class="muted small">No hay mazos de Commander ahí.</span>';
  } catch (e) { box.innerHTML = ""; toast(e.message, true); }
}
$("#folderBtn").onclick = () => { const u = $("#folderUrl").value.trim(); if (u) loadFolder(u); };
$("#deckPicker").onclick = async (e) => {
  const d = e.target.closest("[data-deck]"); if (!d) return;
  status("Bajando el mazo de Archidekt…");
  try {
    const deck = await api("/api/archidekt/deck", { id: d.dataset.deck });
    $("#deckText").value = deck.text;
    if (deck.commanders.length) setCommander(deck.commanders);
    $("#analyzeBtn").click();
  } catch (err) { toast(err.message, true); status(); }
};

/* ===================== boot ===================== */
if (window.UNDERDECK_WEB) {  // links need the user's Cloudflare bridge; without it, exported files and pasted lists
  const hint = document.createElement("div");
  hint.className = "web-links";
  hint.innerHTML = `<p class="muted small" id="webHint"></p>
    <details id="proxyBox"><summary class="small">Puente para leer links (Cloudflare)</summary>
      <div class="row"><input id="proxyUrl" placeholder="https://underdeck-puente.TU-USUARIO.workers.dev"><button id="proxyBtn" class="btn sm">Guardar</button></div>
      <p class="muted small">Cómo armarlo: <a href="https://github.com/lucassantiagodominguez/Underdeck/blob/main/web_src/PUENTE.md" target="_blank" rel="noopener">instrucciones</a>.</p>
    </details>`;
  $("#fileInput").closest("label").after(hint);
  $("#proxyBtn").onclick = async () => {
    try { await api("/api/proxy", { url: $("#proxyUrl").value }); toast("Puente guardado"); refreshState(); }
    catch (err) { toast(err.message, true); }
  };
}
function applyWebLinks(st) {
  if (!window.UNDERDECK_WEB) return;
  const on = !!st.proxy;
  $("#deckboxUrl").closest(".row").hidden = false;
  $("#folderUrl").closest(".box").hidden = false;
  if (!$("#proxyUrl").value) $("#proxyUrl").value = st.proxy || "";
  $("#webHint").textContent = on
    ? "Puente propio activo: los links de Deckbox y Archidekt se leen por tu Worker de Cloudflare."
    : "Pegá el link de tu colección de Deckbox o Archidekt (se lee a través del puente de Underdeck). Si alguna vez falla, podés subir o pegar el CSV. Queda guardada en este navegador.";
}
(async function boot() {
  for (;;) {
    try {
      const st = await refreshState();
      if (st.archidekt_folder && !$("#folderUrl").value) { $("#folderUrl").value = st.archidekt_folder; }
      if (st.archidekt_folder && !$("#pxFolder").value) { $("#pxFolder").value = st.archidekt_folder; }
      if (st.proxy_policy) $("#pxPolicy").value = st.proxy_policy;
      if (st.archidekt_folder && !$("#fitFolder").value) { $("#fitFolder").value = st.archidekt_folder; }
      if (!st.loading) { if (st.archidekt_folder && (!window.UNDERDECK_WEB || st.proxy)) loadFolder(st.archidekt_folder); break; }
    } catch {}
    await new Promise((r) => setTimeout(r, 1000));
  }
})();

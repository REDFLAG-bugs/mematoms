// Runs the page's real <script> in node with a fake DOM for one scenario and prints what the user would see.
// Usage: node frontend_cases.js <html> <port> <mode>    mode = nod3 | graph500 | paging | race | redraws
const fs = require("fs");
const [html, port, mode] = process.argv.slice(2);
const src = fs.readFileSync(html, "utf8").match(/<script>\n([\s\S]*?)<\/script>/)[1];
const els = {}, errors = [], counts = {forceSimulation: 0, stop: 0};
let roCallback = null, intervalFn = null;
function fakeEl(id) {
  if (els[id]) return els[id];
  const e = {id, innerHTML: "", listeners: {}, children: [],
    addEventListener(t, f) { this.listeners[t] = f; }, appendChild(c) { this.children.push(c); },
    insertAdjacentHTML(_, h) { this.innerHTML += h; }, querySelector() { return fakeEl("_q" + Math.random()); },
    querySelectorAll() { return []; }, getBoundingClientRect() { return {width: 900, height: 600}; },
    remove() { els.side.innerHTML = els.side.innerHTML.replace(/<button id="more">[^<]*<\/button>/, ""); }};
  return els[id] = e;
}
const P = new Proxy(function () {}, {get: (t, k) => k === Symbol.toPrimitive ? () => 0 : (k === "stop" ? (counts.stop++, P) : P),
                                     apply: () => P});
if (mode !== "nod3") global.d3 = new Proxy({}, {get: (t, k) => k === "forceSimulation" ? (...a) => (counts.forceSimulation++, P) : P});
global.document = {getElementById: id => id === "more" ? (/id="more"/.test((els.side || {}).innerHTML || "") ? fakeEl("more") : null) : fakeEl(id),
                   createElement: () => fakeEl("_c" + Math.random())};
global.ResizeObserver = class { constructor(cb) { roCallback = cb; } observe() {} };
global.setInterval = f => { intervalFn = f; return 0; };
const base = `http://127.0.0.1:${port}`;
const fetch0 = globalThis.fetch;
const delays = {};
global.fetch = async u => {
  if (mode === "graph500" && u.startsWith("/api/graph")) return new Response("database is locked", {status: 500});
  for (const k in delays) if (u.includes(k)) await new Promise(r => setTimeout(r, delays[k]));
  return fetch0(base + u);
};
process.on("unhandledRejection", e => errors.push("unhandledRejection: " + String(e).slice(0, 120)));
const out = {};
let api;
try {
  api = new Function(src + "\nreturn {load, openSession, draw, get lastData() { return lastData; }};")();
} catch (e) {
  out.script_error = String(e);
}
const tick = ms => new Promise(r => setTimeout(r, ms));
(async () => {
  await tick(300);
  out.stats_text = els.stats && els.stats.innerHTML ? els.stats.innerHTML.replace(/<[^>]+>/g, "") : "(never set: still shows the HTML default 'loading…')";
  out.search_handler_attached = !!(els.q && els.q.listeners.input);
  out.graph_nodes_drawn = api && api.lastData ? api.lastData.nodes.length : 0;
  if (mode === "paging" || mode === "race") {
    const nodes = api.lastData.nodes;
    const d = nodes.find(n => n.msgs > 60) || nodes[0];
    if (mode === "paging") {
      await api.openSession(d, 50);          // what a search-hit click does for a hit at seq 52
      const s = els.side.innerHTML;
      out.after_hit_click = {first_msg_shown: (s.match(/#(\d+) ·/) || [])[1], controls: s.match(/<button[^>]*>[^<]*<\/button>/g)};
      await api.openSession(d, 0);
      out.first_open = {msgs: (els.side.innerHTML.match(/class="msg /g) || []).length, more: els.side.innerHTML.match(/<button[^>]*>[^<]*<\/button>/g)};
      await els.more.listeners.click();
      out.after_load_more = {msgs: (els.side.innerHTML.match(/class="msg /g) || []).length, more: els.side.innerHTML.match(/<button[^>]*>[^<]*<\/button>/g)};
    } else {
      // user clicks session A (slow response), then session B (fast). Which one ends up in the panel?
      const other = nodes.find(n => n.id !== d.id);
      delays[encodeURIComponent(d.id)] = 400;
      const pa = api.openSession(d), pb = api.openSession(other);
      await Promise.all([pa, pb]);
      out.clicked_last = other.id;
      out.panel_shows = (els.side.innerHTML.match(/<div>Session<\/div><div>([^<]*)</) || [])[1];
    }
  }
  if (mode === "redraws") {
    const before = counts.forceSimulation;
    for (let i = 0; i < 30; i++) roCallback();              // 30 resize callbacks (one window-drag)
    for (let i = 0; i < 4; i++) await intervalFn();         // one minute of the 15 s refresh
    out.simulations_created = counts.forceSimulation - before;
    out.simulations_stopped = counts.stop;
  }
  out.errors = errors;
  console.log(JSON.stringify(out, null, 1));
})();

// Runs the real <script> of umem_web.html in node with a fake DOM + fake d3, against a running sandbox server,
// and prints JSON {session_html, search_html, stats_html, errors}. Usage: node render_page.js <html> <port> <session_id> <query>
const fs = require("fs");
const [html, port, sid, query] = process.argv.slice(2);
const src = fs.readFileSync(html, "utf8").match(/<script>\n([\s\S]*?)<\/script>/)[1];
const els = {}, errors = [];
function fakeEl(id) {
  return els[id] = els[id] || {id, innerHTML: "", listeners: {}, children: [],
    addEventListener(t, f) { this.listeners[t] = f; }, appendChild(c) { this.children.push(c); },
    insertAdjacentHTML(_, h) { this.innerHTML += h; }, querySelector() { return fakeEl("_q" + Math.random()); },
    querySelectorAll() { return []; }, remove() {}, getBoundingClientRect() { return {width: 900, height: 600}; }};
}
const P = new Proxy(function () {}, {get: (t, k) => k === Symbol.toPrimitive ? () => 0 : P, apply: () => P});
global.d3 = P;
global.document = {getElementById: id => (id === "more" ? null : fakeEl(id)), createElement: () => fakeEl("_c" + Math.random())};
global.ResizeObserver = class { observe() {} };
global.setInterval = () => 0;
const base = `http://127.0.0.1:${port}`;
const realFetch = fetch;
global.fetch = u => realFetch(base + u);
process.on("unhandledRejection", e => errors.push(String(e)));
const api = new Function(src + "\nreturn {load, openSession, get lastData() { return lastData; }};")();
(async () => {
  await api.load(false);
  const node = api.lastData.nodes.find(n => n.id === sid);
  await api.openSession(node);
  const session_html = els.side.innerHTML;
  els.q.listeners.input({target: {value: query}});
  await new Promise(r => setTimeout(r, 600));
  console.log(JSON.stringify({session_html, search_html: els.side.innerHTML, stats_html: els.stats.innerHTML, errors}));
})().catch(e => { console.log(JSON.stringify({fatal: String(e.stack), errors})); });

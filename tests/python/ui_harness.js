// Runs the script of ui/index.html outside a browser, with stand-ins for the page elements,
// and prints what the page would say for a given plan.
//
//   node ui_harness.js <index.html>  < {"plan": {...}, "overview": {...}, "zones": {...},
//                                        "pipelines": {...}, "nextLot": {...}, "open": [0, 1]}
//
// Output: {"texts": {element id: text}, "details": [{element id: text} per opened row]}.
// Markup is reduced to its text and its title attributes: what a person can read.
const fs = require("fs"), vm = require("vm");

const page = fs.readFileSync(process.argv[2], "utf8");
const script = [...page.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]).sort((a, b) => b.length - a.length)[0];
const input = JSON.parse(fs.readFileSync(0, "utf8"));

const elements = {};
function element(id) {
  if (elements[id]) return elements[id];
  const own = {id, textContent: "", innerHTML: "", hidden: false, value: "", className: "", dataset: {}, style: {}, options: [], selectedOptions: [], children: []};
  const made = new Proxy(own, {
    get(target, key) {
      if (key in target) return target[key];
      if (key === "querySelectorAll") return () => [];
      if (key === "querySelector" || key === "closest") return selector => element(id + " " + selector);
      if (typeof key === "symbol") return undefined;
      return () => undefined;
    },
    set(target, key, value) { target[key] = value; return true; },
  });
  elements[id] = made;
  return made;
}

// The routes the page reads when it opens, answered from the input; anything else fails.
const routes = {"/overview": input.overview, "/humidity/zones": input.zones, "/pipelines": input.pipelines, "/assistant": input.assistant, "/items": input.items || {items: []}};
function fetchStub(url) {
  const path = String(url).split("?")[0];
  let body = routes[path];
  if (path === "/decisions") body = input.plan;
  if (/\/next-lot$/.test(path)) body = input.nextLot;
  if (body === undefined) return Promise.resolve({ok: false, status: 404, json: () => Promise.resolve({error: {message: "not in the test input: " + path}})});
  return Promise.resolve({ok: true, status: 200, json: () => Promise.resolve(body)});
}

const context = {
  document: {getElementById: element, querySelector: element, querySelectorAll: () => [], createElement: tag => element("new " + tag + " " + Math.random()), body: element("body"), activeElement: null},
  location: {pathname: "/ui", hash: "", search: ""}, history: {replaceState() {}}, navigator: {clipboard: {writeText: () => Promise.resolve()}},
  localStorage: {getItem: () => "1", setItem() {}}, fetch: fetchStub, scrollTo() {}, addEventListener() {}, innerHeight: 800, innerWidth: 1200,
  console, performance, setTimeout, setInterval, clearInterval, Promise, Intl, Date, Math, JSON, Object, Array, String, Number, RegExp, Error, encodeURIComponent,
};
vm.createContext(context);
vm.runInContext(script, context);

// What a person reads in a piece of markup: its text, and the titles shown on hover.
function readable(html) {
  const titles = [...String(html).matchAll(/title="([^"]*)"/g)].map(m => m[1]);
  const text = String(html).replace(/<option value="[^"]*"/g, "<option").replace(/<[^>]*>/g, " ");
  return (text + " " + titles.join(" ")).replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/\s+/g, " ").trim();
}
function texts() {
  const out = {};
  for (const [id, e] of Object.entries(elements)) {
    if (id.includes(" ") || e.hidden) continue;
    const said = readable(e.innerHTML || "") || String(e.textContent || "").trim();
    if (said) out[id] = said;
  }
  return out;
}

(async () => {
  // Let the page's own start-up (overview, zones, pipelines, the plan) finish.
  for (let i = 0; i < 20; i++) await new Promise(resolve => setTimeout(resolve, 0));
  const result = {texts: texts(), details: []};
  for (const pick of input.open || []) {
    vm.runInContext(`state.selected = ${typeof pick === "number" ? "state.plan.decisions[" + pick + "]" : "state.plan.inspections[" + pick.inspect + "]"}; renderDetail();`, context);
    result.details.push(texts());
  }
  if (input.nextLot) {
    element("f-item").value = "PART004"; element("f-date").value = "2026-12-11"; element("f-qty").value = "5";
    await element("f-form").onsubmit({preventDefault() {}});
    result.nextLot = texts();
  }
  if (input.news) {
    vm.runInContext("renderNewsResult(" + JSON.stringify(input.news) + ")", context);
    result.news = texts()["news-result"];
  }
  if (input.tour) result.tour = vm.runInContext('TOUR.map(s => s.title + ": " + (typeof s.text === "function" ? s.text() : s.text))', context);
  process.stdout.write(JSON.stringify(result));
})().catch(error => { console.error(error.stack || String(error)); process.exit(1); });

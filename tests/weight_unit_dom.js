// Runs app/static/js/script.js against a tiny DOM stub and prints the weight
// field state as JSON. Used by tests/test_weight_unit.py.
// argv: script path, localStorage JSON, JSON list of unit buttons to click,
// and an optional restored weight value (what the browser puts back on reload).
const fs = require("fs");
const vm = require("vm");

const [scriptPath, storageJson, clicksJson, restoredWeight] =
  process.argv.slice(2);
const store = JSON.parse(storageJson);

function makeElement(id) {
  const listeners = {};
  const attrs = {};
  return {
    id,
    value: "",
    textContent: "",
    hidden: false,
    style: {},
    dataset: {},
    classList: { toggle() {} },
    setAttribute(name, value) {
      attrs[name] = String(value);
    },
    getAttribute(name) {
      return name in attrs ? attrs[name] : null;
    },
    addEventListener(type, fn) {
      (listeners[type] = listeners[type] || []).push(fn);
    },
    fire(type) {
      (listeners[type] || []).forEach((fn) => fn({ preventDefault() {} }));
    },
    scrollIntoView() {},
  };
}

const elements = {};
function byId(id) {
  if (!elements[id]) elements[id] = makeElement(id);
  return elements[id];
}

function withDataset(key, values) {
  return values.map((v) => {
    const el = makeElement("");
    el.dataset[key] = v;
    return el;
  });
}

const themeButtons = withDataset("theme", ["blueprint", "high-contrast"]);
const unitButtons = withDataset("unit", ["lbs", "kg"]);

byId("weight").defaultValue = "185";
// The template ships these limits, in lbs.
byId("weight").setAttribute("min", "50");
byId("weight").setAttribute("max", "500");
byId("weight").value = restoredWeight === undefined ? "185" : restoredWeight;
byId("age").value = "30";
byId("current-drinks").value = "0";

globalThis.localStorage = {
  getItem: (k) => (k in store ? store[k] : null),
  setItem: (k, v) => {
    store[k] = String(v);
  },
};

globalThis.document = {
  documentElement: byId("html"),
  getElementById: byId,
  querySelectorAll(selector) {
    if (selector === ".theme-btn") return themeButtons;
    if (selector === ".unit-btn") return unitButtons;
    return [];
  },
  querySelector() {
    return { value: "male" };
  },
};

globalThis.fetch = () => new Promise(() => {});

vm.runInThisContext(fs.readFileSync(scriptPath, "utf8"));

for (const unit of JSON.parse(clicksJson)) {
  unitButtons.find((b) => b.dataset.unit === unit).fire("click");
}

process.stdout.write(
  JSON.stringify({
    value: String(byId("weight").value),
    display: byId("weight-unit-display").textContent,
    unit: store.unit || null,
    min: byId("weight").getAttribute("min"),
    max: byId("weight").getAttribute("max"),
  }),
);

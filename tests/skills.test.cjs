const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

// Small DOM fixture for exercising the actual event handlers without a browser.
function fixture() {
  class Element {
    constructor() {
      this.events = {};
      this.dataset = {};
      this.children = [];
      this.value = "";
      this.classes = new Set();
      this.classList = {
        add: (value) => this.classes.add(value),
        remove: (value) => this.classes.delete(value),
        contains: (value) => this.classes.has(value),
      };
    }
    set innerHTML(value) { this.children = []; }
    addEventListener(name, callback) { this.events[name] = callback; }
    appendChild(child) { this.children.push(child); }
    insertBefore(child) { this.children.push(child); }
    setAttribute() {}
    focus() {}
    querySelector(selector) {
      if (selector === "li") return this.children[0] || null;
      return null;
    }
  }
  const elements = Object.fromEntries([
    "skills-container", "add-skill-btn", "skill-input-wrapper", "skill-input",
    "skill-suggestions",
  ].map((id) => [id, new Element()]));
  elements["skills-container"].dataset.userId = "1";
  const timers = new Map();
  let timerId = 0;
  const requests = [];
  let fetchImpl = async () => ({ ok: true, json: async () => [] });
  const document = {
    getElementById: (id) => elements[id],
    addEventListener: (name, callback) => callback(),
    createElement: () => new Element(),
    createTextNode: (text) => ({ textContent: text }),
    cookie: "csrftoken=test-token",
  };
  vm.runInNewContext(
    readFileSync(join(__dirname, "../static/js/skills.js"), "utf8"),
    {
      document,
      setTimeout: (callback) => { timers.set(++timerId, callback); return timerId; },
      clearTimeout: (id) => timers.delete(id),
      fetch: (...args) => { requests.push(args); return fetchImpl(...args); },
    },
  );
  elements["add-skill-btn"].events.click();
  return {
    elements, requests, timers,
    fetchWith: (callback) => { fetchImpl = callback; },
    search: (value) => {
      elements["skill-input"].value = value;
      elements["skill-input"].events.input();
    },
    runSearch: () => {
      const [id, callback] = [...timers][0];
      timers.delete(id);
      return callback();
    },
    key: (key) => elements["skill-input"].events.keydown({ key, preventDefault() {} }),
  };
}

test("Enter adds the typed name instead of the first partial suggestion", async () => {
  const f = fixture();
  f.fetchWith(async (url, options) => options
    ? { ok: true, json: async () => ({ id: 2, name: "Py" }) }
    : { ok: true, json: async () => [{ id: 1, name: "Python" }] });
  f.search("Py");
  await f.runSearch();
  await f.key("Enter");
  assert.deepEqual(JSON.parse(f.requests[1][1].body), { name: "Py" });
  assert.equal(f.requests[1][1].headers["X-CSRFToken"], "test-token");
  const chip = f.elements["skills-container"].children[0];
  assert.equal(chip.children[0].textContent, "Py ");
});

test("an older search response cannot replace newer suggestions", async () => {
  const f = fixture();
  const pending = [];
  f.fetchWith(() => new Promise((resolve) => pending.push(resolve)));
  f.search("Py");
  const oldSearch = f.runSearch();
  f.search("Dja");
  const newSearch = f.runSearch();
  pending[1]({ ok: true, json: async () => [{ id: 2, name: "Django" }] });
  await newSearch;
  pending[0]({ ok: true, json: async () => [{ id: 1, name: "Python" }] });
  await oldSearch;
  assert.equal(f.elements["skill-suggestions"].children[0].textContent, "Django");
});

test("clearing input discards an outstanding search response", async () => {
  const f = fixture();
  let resolve;
  f.fetchWith(() => new Promise((callback) => { resolve = callback; }));
  f.search("Py");
  const search = f.runSearch();
  f.search("");
  resolve({ ok: true, json: async () => [{ id: 1, name: "Python" }] });
  await search;
  assert.equal(f.elements["skill-suggestions"].children.length, 0);
  assert.ok(f.elements["skill-suggestions"].classList.contains("hidden"));
});

test("Escape cancels the queued search", async () => {
  const f = fixture();
  f.search("Py");
  await f.key("Escape");
  assert.equal(f.timers.size, 0);
  assert.ok(f.elements["skill-input-wrapper"].classList.contains("hidden"));
});

test("suggestion names are inserted as text", async () => {
  const f = fixture();
  f.fetchWith(async () => ({ ok: true, json: async () => [{ id: 1, name: "<img onerror=alert(1)>" }] }));
  f.search("<");
  await f.runSearch();
  assert.equal(f.elements["skill-suggestions"].children[0].textContent, "<img onerror=alert(1)>");
});

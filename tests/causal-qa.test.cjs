// Run with node --test tests/causal-qa.test.cjs. No network or browser needed.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const test = require("node:test");
const vm = require("node:vm");
const source = fs.readFileSync("docs/javascripts/causal-qa.js", "utf8");
const catalog = JSON.parse(fs.readFileSync("docs/data/causal-library.json", "utf8"));
const site = "https://cxy0714.github.io/research-news/";
const gateway = "https://demo.trycloudflare.com";

class Element {
  dataset = {};
  children = [];
  listeners = {};
  inner = {};
  value = "";
  querySelector(id) { return (this.inner[id] ||= new Element()); }
  addEventListener(name, func) { this.listeners[name] = func; }
  append(...elements) { this.children.push(...elements); }
  replaceChildren(...elements) { this.children = elements; }
  focus() {}
  scrollIntoView() {}
}

async function visit(origin, hostname = "cxy0714.github.io", limited = true) {
  const root = new Element(), calls = [];
  const field = name => root.querySelector("#cq-" + name);
  const document = {
    currentScript: {src: site + "javascripts/causal-qa.js"},
    createElement: () => new Element(),
    getElementById: () => root
  };
  const fetch = async (input, options) => {
    const url = String(input);
    calls.push({url, options});
    let data, status = 200;
    if (url === site + "data/causal-library.json") data = catalog;
    else if (url === site + "data/causal-endpoint.json") data = {origin};
    else if (url.endsWith("/status")) data = {mode: "public", documents: 3, pages: 10, model: "test",
      quota: {daily_limit: 200, remaining: 123}};
    else if (url.endsWith("/ask")) {
      if (limited) {
        data = {detail: "请稍后再试"};
        status = 429;
      } else {
        data = {...catalog.examples[0].result, quota: {daily_limit: 200, remaining: 122}};
      }
    } else throw Error("Unexpected request");
    return {ok: status === 200, status, json: async () => data};
  };
  vm.runInNewContext(source, {window: {}, URL, AbortSignal, document, location: {hostname}, fetch});
  await new Promise(resolve => setImmediate(resolve));
  const submit = async value => {
    field("question").value = value;
    await field("form").listeners.submit({preventDefault() {}});
  };
  return {root, field, calls, submit};
}

test("anonymous visitors can search PDF page hits and view answers with no backend", async () => {
  const {root, field, calls, submit} = await visit("");
  assert.equal(root.dataset.ready, "catalog");
  assert.match(field("availability").textContent, /尚未开放/);
  assert.equal(field("remaining").textContent, "");
  const page = fs.readFileSync("docs/causal-qa.md", "utf8");
  assert.match(page, /校内部署的 <strong>DeepSeek V4 Flash/);
  assert.match(page, /id="cq-limit">200</);
  assert.equal(field("submit").disabled, false);
  assert.equal(field("examples").children.length, catalog.examples.length + 1);
  await submit("交叉拟合");
  assert.match(field("asked").textContent, /交叉拟合/);
  assert.ok(field("evidence").children.length > 1);
  assert.ok(field("hits").children.some(hit => hit.children[1]?.textContent.includes("页")));
  await submit("arXiv:2609.01467");
  assert.equal(field("hits").children.length, 1);
  assert.match(field("hits").children[0].children[0].href, /^https:\/\/arxiv\.org\/pdf\/2609\.01467(v\d+)?$/);
  for (const button of field("examples").children.slice(1)) {
    button.listeners.click();
    assert.equal(field("asked").textContent, button.title);
    assert.ok(field("claims").children.length >= 2);
    assert.match(field("evidence").children[1].children[0].href, /^https:\/\/(arxiv|doi)\.org\//);
  }
  assert.equal(calls.length, 2);
  assert.ok(calls.every(call => call.url.startsWith(site)));
});

test("public page never loads local services or arbitrary API origins", async () => {
  for (const url of ["http://127.0.0.1:8765", "https://demo.trycloudflare.com.attacker.example"]) {
    const {calls, submit} = await visit(url);
    await submit("weak instruments");
    assert.equal(calls.length, 2);
    assert.ok(calls.every(call => call.url.startsWith(site)));
  }
});

test("live service falls back to papers on rate limits", async () => {
  const {root, field, calls, submit} = await visit(gateway);
  assert.equal(root.dataset.ready, "yes");
  await submit("交叉拟合适用于哪些研究？");
  const posts = calls.filter(call => call.options?.method === "POST");
  assert.equal(posts.length, 1);
  assert.equal(posts[0].url, gateway + "/api/causal/ask");
  assert.equal(posts[0].options.credentials, "omit");
  assert.equal(calls.at(-1).url, gateway + "/api/causal/status");
  assert.equal(field("papers").hidden, false);
  assert.match(field("message").textContent, /稍后/);
  assert.ok(field("hits").children.length);
  assert.equal(field("submit").disabled, false);
});

test("online visitors see the shared remaining quota and examples are free", async () => {
  const {field, calls, submit} = await visit(gateway, "cxy0714.github.io", false);
  assert.equal(field("limit").textContent, "200");
  assert.equal(field("availability").textContent, "");
  assert.match(field("remaining").textContent, /123/);
  await submit(catalog.examples[0].question);
  assert.equal(calls.filter(call => call.url.endsWith("/ask")).length, 0);
  await submit("交叉拟合的评估集怎么选？");
  assert.match(field("remaining").textContent, /122/);
});

test("private site still uses the loopback service", async () => {
  const {calls} = await visit("", "127.0.0.1");
  assert.equal(calls.at(-1).url, "http://127.0.0.1:8765/api/causal/status");
});

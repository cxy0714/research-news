// The public page never connects to a visitor's computer. Local previews keep
// the private PDF viewer. The static bibliography works independently of both.
(function () {
  "use strict";
  const onDevice = ["localhost", "127.0.0.1"].includes(location.hostname);
  const options = { mode: "cors", credentials: "omit", referrerPolicy: "no-referrer" };
  const dataRoot = new URL("../data/", document.currentScript.src);
  const normalize = text => text.toLowerCase().replace(/[^a-z0-9一-鿿]+/g, " ").trim();
  const publicUrl = url => /^https:\/\/(arxiv\.org|doi\.org|www\.jmlr\.org)\//.test(url || "");

  function matches(library, question) {
    const query = " " + normalize(question) + " ";
    const words = query.split(" ").filter(w => w.length > 3 &&
      !["what", "which", "does", "when", "with", "that", "from", "have", "about"].includes(w));
    const direct = question.match(/\d{4}\.\d{4,5}(?:v\d+)?\b/i);
    const topics = [];
    library.topics.forEach(([zh, en], n) => {
      const aliases = (zh + "|" + en).split("|").map(normalize);
      if (aliases.some(t => query.includes(/[一-鿿]/.test(t) ? t : " " + t + " "))) {
        topics.push({ n, aliases });
      }
    });
    const hits = [];
    for (const paper of library.papers) {
      const title = " " + normalize(paper.title) + " ";
      if (direct && !paper.url.replace(/v\d+$/, "").endsWith("/" + direct[0].split(/v/i)[0])) continue;
      let score = direct ? 100 : 0;
      score += words.filter(w => title.includes(" " + w + " ")).length;
      const links = topics.filter(t => paper.topics[t.n]);
      score += links.length * 3;
      for (const t of topics) {
        if (t.aliases.some(a => title.includes(" " + a + " "))) score += 5;
      }
      if (!score || (!links.length && score < 2 && words.length > 1)) continue;
      const pages = [...new Set(links.map(t => paper.topics[t.n]))];
      hits.push({ paper, pages, score });
    }
    return { hits: hits.sort((a, b) => b.score - a.score).slice(0, 10),
      related: library.examples.filter(item => topics.some(t => t.n === item.topic)) };
  }

  function mount() {
    const root = document.getElementById("causal-qa");
    if (!root || root.dataset.mounted) return;
    root.dataset.mounted = "1";
    const $ = name => root.querySelector("#cq-" + name);
    const el = (tag, text) => {
      const node = document.createElement(tag);
      node.textContent = text;
      return node;
    };
    let previous = "", documentId = null, api = "", library = null, catalogOnly = false;
    const field = $("question");
    const connect = $("connect");
    function showQuota(quota) {
      const notice = $("quota");
      if (!notice || onDevice) return;
      notice.hidden = false;
      $("availability").textContent = catalogOnly ? "实时问答尚未开放。开放后，" : "";
      if (Number.isInteger(quota?.daily_limit)) $("limit").textContent = String(quota.daily_limit);
      $("remaining").textContent = api && Number.isInteger(quota?.remaining)
        ? "今日剩余 " + quota.remaining + " 次。" : "";
    }

    function actions() {
      $("submit").textContent = api ? "检索并回答" : "查找问答和文献";
      $("submit").disabled = !library && !api;
      $("search").hidden = !library || !api || !!documentId;
      field.maxLength = onDevice ? 1200 : 500;
    }

    async function loadLibrary() {
      const res = await fetch(new URL("causal-library.json", dataRoot), { signal: AbortSignal.timeout(10000) });
      if (!res.ok) throw new Error();
      library = await res.json();
      $("examples").replaceChildren(el("strong", "常见问答"));
      library.examples.forEach(item => {
        const button = el("button", library.topics[item.topic][0].split("|")[0]);
        button.type = "button";
        button.title = item.question;
        button.addEventListener("click", () => example(item));
        $("examples").append(button);
      });
      if (!api && !connect.disabled) offline();
      actions();
    }

    function offline() {
      api = "";
      documentId = null;
      previous = "";
      $("context").textContent = "";
      root.dataset.ready = catalogOnly ? "catalog" : "no";
      const count = library ? library.papers.length.toLocaleString() + " 份 PDF · " +
        library.examples.length + " 组常见问答。" : "";
      $("status").textContent = count + (catalogOnly ? "" : "实时问答暂时离线。") +
        "输入中英文术语或 arXiv 编号查找论文和页码，或选择主题阅读已有回答。";
      showQuota();
      field.placeholder = "例如，交叉拟合、weak instruments 或 2609.01467";
      connect.querySelector("b").textContent = catalogOnly ? "公开检索" : "重试实时连接";
      connect.title = catalogOnly ? "刷新服务状态" : "重试连接";
    }

    async function check() {
      connect.disabled = true;
      connect.querySelector("b").textContent = "连接中…";
      try {
        let origin = "http://127.0.0.1:8765";
        if (!onDevice) {
          const config = await fetch(new URL("causal-endpoint.json", dataRoot),
            { cache: "no-store", signal: AbortSignal.timeout(6000) });
          if (!config.ok) throw new Error();
          origin = (await config.json()).origin;
          catalogOnly = origin === "";
          if (catalogOnly) return offline();
          if (!/^https:\/\/[a-z0-9-]+\.trycloudflare\.com$/.test(origin)) throw new Error();
        }
        const base = origin + "/api/causal";
        const response = await fetch(base + "/status", { ...options, signal: AbortSignal.timeout(9000) });
        if (!response.ok) throw new Error();
        const info = await response.json();
        if (!onDevice && info.mode !== "public") throw new Error();
        api = base;
        root.dataset.ready = "yes";
        field.placeholder = "例如，工具变量识别的是谁的因果效应？需要哪些假设？";
        $("status").textContent = info.documents.toLocaleString() + " 份 PDF · " +
          info.pages.toLocaleString() + " 页。" +
          (onDevice ? "问题和命中的原文片段将发送到交大模型。" :
          "实时提问经 Cloudflare 转发，问题和命中的原文片段将发送到交大模型。请勿输入隐私信息。");
        showQuota(info.quota);
        connect.querySelector("b").textContent = onDevice ? "本机已连接" : "实时问答在线";
      } catch {
        offline();
      } finally {
        connect.disabled = false;
        actions();
      }
    }

    function reset() {
      previous = "";
      documentId = null;
      $("context").textContent = "";
      $("message").textContent = "";
      $("reset").hidden = true;
      $("result").hidden = true;
      $("papers").hidden = true;
      $("examples").hidden = false;
      field.value = "";
      actions();
      field.focus();
    }

    function sourceLink(url, label) {
      const link = el("a", label + " ↗");
      link.href = url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      return link;
    }

    function example(item) {
      reset();
      $("message").textContent = "常见问答 · 已按 PDF 原文核对";
      display(item.result, item.question, true);
    }

    function search(reason = "") {
      const question = field.value.trim();
      if (!library || !question) return;
      const { hits, related } = matches(library, question);
      const best = !api && related.length === 1 && !/\d{4}\.\d{4,5}/.test(question)
        ? related.shift() : null;
      const out = $("hits");
      out.replaceChildren();
      $("message").textContent = reason || (best ? "相关常见问答 · 已有回答，依据 PDF 原文整理" : "");
      $("result").hidden = true;
      if (best) {
        display(best.result, best.question, true);
        field.value = question;
      }
      $("papers").hidden = false;
      $("reset").hidden = false;
      for (const item of related) {
        const b = el("button", "阅读常见问答 · " + item.question);
        b.type = "button";
        b.addEventListener("click", () => example(item));
        out.append(b, el("br", ""));
      }
      for (const { paper, pages } of hits) {
        const row = document.createElement("article");
        const url = paper.url + (pages.length && paper.url.startsWith("https://arxiv.org/")
          ? "#page=" + pages[0] : "");
        row.append(publicUrl(url) ? sourceLink(url, paper.title) : el("strong", paper.title));
        row.append(el("div", (pages.length ? "相关内容见第 " + pages.join("、") + " 页 · " : "") +
          "共 " + paper.pages + " 页" + (!paper.url ? " · OCIS 讲座" : "")));
        out.append(row);
      }
      if (!hits.length) out.append(el("p", "未找到匹配的论文。请换用英文术语、方法名称或 arXiv 编号。"));
    }

    function display(data, question, cached = false) {
      const claims = $("claims");
      const evidence = $("evidence");
      claims.replaceChildren();
      evidence.replaceChildren();
      $("asked").textContent = question;
      if (data.sources.length) evidence.append(el("h3", "原文证据"));
      data.sources.forEach((source, index) => {
        const card = document.createElement("article");
        card.id = "cq-ref-" + (index + 1);
        card.tabIndex = -1;
        const label = "[" + (index + 1) + "]  PDF 第 " + source.page + " 页";
        if (onDevice && api) card.append(sourceLink(api + "/pdf/" + encodeURIComponent(source.id) +
          "#page=" + source.page, label));
        else if (publicUrl(source.url)) card.append(sourceLink(source.url, label));
        else card.append(el("strong", label + " · OCIS 讲座"));
        if (source.method === "ocr") card.append(el("small", "OCR 识别"));
        card.append(el("h4", source.title));
        if (source.quote) card.append(el("blockquote", source.quote));
        const pin = el("button", "只追问这篇");
        pin.type = "button";
        pin.addEventListener("click", () => {
          documentId = source.id;
          $("context").textContent = "仅检索 " + (source.file || source.title);
          $("search").hidden = true;
          field.focus();
          field.scrollIntoView({ block: "center" });
        });
        if (source.file) card.append(el("div", source.file));
        if (api) card.append(pin);
        evidence.append(card);
      });
      for (const item of data.claims) {
        const p = el("p", item.text + " ");
        const cite = el("button", "[" + item.citation + "]");
        cite.type = "button";
        cite.title = "定位对应原文";
        cite.addEventListener("click", () => {
          const target = $("ref-" + item.citation);
          target.focus({ preventScroll: true });
          target.scrollIntoView({ block: "center" });
        });
        p.append(cite);
        claims.append(p);
      }
      if (data.gap) claims.append(el("p", data.gap));
      $("examples").hidden = !cached;
      $("papers").hidden = true;
      $("result").hidden = false;
      $("reset").hidden = false;
      if (data.claims.length && api) {
        previous = question;
        if (!documentId) $("context").textContent = "可接着追问上一题";
      }
      field.value = "";
      $("asked").focus({ preventScroll: true });
      $("asked").scrollIntoView({ block: "nearest" });
    }

    connect.addEventListener("click", check);
    $("reset").addEventListener("click", reset);
    $("search").addEventListener("click", () => search());
    field.addEventListener("keydown", event => {
      if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) {
        event.preventDefault();
        $("form").requestSubmit();
      }
    });
    $("form").addEventListener("submit", async event => {
      event.preventDefault();
      const question = field.value.trim();
      if (!question || $("submit").disabled) return;
      const sample = library?.examples.find(item => item.question === question);
      if (!documentId && !previous && sample) return example(sample);
      if (!api) return search();
      const message = $("message");
      message.textContent = "";
      $("submit").disabled = field.disabled = $("reset").disabled = $("search").disabled = connect.disabled = true;
      $("examples").hidden = $("result").hidden = $("papers").hidden = true;
      try {
        message.textContent = "正在检索 PDF，调用交大模型并核对引文…";
        const response = await fetch(api + "/ask", {
          ...options,
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ question, previous, document: documentId }),
          signal: AbortSignal.timeout(210000)
        });
        const data = await response.json();
        if (!response.ok) {
          message.textContent = typeof data.detail === "string" ? data.detail : "请检查问题长度后重试。";
          if (library && !documentId && response.status >= 429) search(message.textContent);
          if (!onDevice && [429, 503].includes(response.status)) await check();
          return;
        }
        showQuota(data.quota);
        message.textContent = "";
        display(data, question);
      } catch {
        message.textContent = "实时问答暂时无法完成，请稍后重试。";
        if (library && !documentId) search(message.textContent);
        await check();
      } finally {
        field.disabled = $("reset").disabled = $("search").disabled = connect.disabled = false;
        actions();
        if ($("result").hidden) $("examples").hidden = false;
      }
    });
    loadLibrary().catch(() => {
      $("message").textContent = "文献目录暂时无法加载，请刷新页面。";
    });
    check();
  }

  if (window.document$) window.document$.subscribe(mount);
  else if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", mount);
  else mount();
})();

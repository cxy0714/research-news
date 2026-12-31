// The static site only talks to a loopback service. No keys or saved conversations.
(function () {
  "use strict";
  const local = "http://127.0.0.1:8765";
  const api = local + "/api/causal";
  const onDevice = ["localhost", "127.0.0.1"].includes(location.hostname);
  const options = { mode: "cors", credentials: "omit", referrerPolicy: "no-referrer" };
  // Some browsers implement targetAddressSpace but only support older enum values.
  try {
    const test = new Request(api + "/status", { targetAddressSpace: "loopback" });
    if (test.targetAddressSpace === "loopback") options.targetAddressSpace = "loopback";
  } catch { /* Ordinary CORS is still available on older browsers. */ }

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
    let previous = "", documentId = null;
    const field = $("question");
    const connect = $("connect");
    const initial = $("status").textContent;
    if (!onDevice) {
      const hint = el("p", "首次连接可能需要浏览器允许访问本机。也可以");
      const direct = el("a", "直接打开本机问答页 ↗");
      direct.href = local + "/causal-qa/";
      direct.target = "_blank";
      direct.rel = "noopener noreferrer";
      hint.append(direct);
      $("status").after(hint);
    }

    async function check() {
      connect.disabled = true;
      connect.querySelector("b").textContent = "连接中…";
      try {
        const response = await fetch(api + "/status", {
          ...options, signal: AbortSignal.timeout(onDevice ? 5000 : 30000)
        });
        if (!response.ok) throw new Error();
        const info = await response.json();
        root.dataset.ready = "yes";
        $("help").hidden = true;
        $("status").textContent = info.documents.toLocaleString() + " 份 PDF · " +
          info.pages.toLocaleString() + " 页 · 交大 " + info.model +
          (info.pending ? " · " + info.pending + " 页待检查" : "") +
          "。问题和命中片段将发送到交大模型。";
        connect.querySelector("b").textContent = "本机已连接";
        return true;
      } catch {
        root.dataset.ready = "no";
        $("status").textContent = initial;
        $("help").hidden = false;
        connect.querySelector("b").textContent = "重新连接";
        return false;
      } finally {
        connect.disabled = false;
      }
    }

    function reset() {
      previous = "";
      documentId = null;
      $("context").textContent = "";
      $("message").textContent = "";
      $("reset").hidden = true;
      $("result").hidden = true;
      $("examples").hidden = false;
      field.value = "";
      field.focus();
    }

    function display(data, question) {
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
        const link = el("a", "[" + (index + 1) + "]  PDF 第 " + source.page + " 页 ↗");
        link.href = api + "/pdf/" + encodeURIComponent(source.id) + "#page=" + source.page;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        card.append(link);
        if (source.method === "ocr") card.append(el("small", "OCR 识别"));
        card.append(el("h4", source.title), el("blockquote", source.quote));
        const pin = el("button", "只追问这篇");
        pin.type = "button";
        pin.addEventListener("click", () => {
          documentId = source.id;
          $("context").textContent = "仅检索 " + source.file;
          field.focus();
          field.scrollIntoView({ block: "center" });
        });
        card.append(el("div", source.file), pin);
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
      $("examples").hidden = true;
      $("result").hidden = false;
      $("reset").hidden = false;
      if (data.claims.length) {
        previous = question;
        if (!documentId) $("context").textContent = "可接着追问上一题";
      }
      field.value = "";
      $("asked").focus({ preventScroll: true });
      $("asked").scrollIntoView({ block: "nearest" });
    }

    connect.addEventListener("click", check);
    $("reset").addEventListener("click", reset);
    $("examples").querySelectorAll("button").forEach(button => {
      button.addEventListener("click", () => {
        field.value = button.dataset.q;
        field.focus();
      });
    });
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
      const message = $("message");
      message.textContent = "";
      $("submit").disabled = field.disabled = $("reset").disabled = true;
      $("examples").hidden = $("result").hidden = true;
      try {
        if (root.dataset.ready !== "yes" && !await check()) return;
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
          return;
        }
        message.textContent = "";
        display(data, question);
      } catch {
        message.textContent = "请求未完成，请确认服务已启动并稍后重试。";
        await check();
      } finally {
        $("submit").disabled = field.disabled = $("reset").disabled = false;
        if ($("result").hidden) $("examples").hidden = false;
      }
    });
    if (onDevice) check();
  }

  if (window.document$) window.document$.subscribe(mount);
  else if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", mount);
  else mount();
})();

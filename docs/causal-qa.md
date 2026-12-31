---
title: 因果推断问答
comments: false
hide:
  - navigation
  - toc
---

<section id="causal-qa" data-pagefind-ignore>
  <header class="cq-header">
    <h1>因果推断问答</h1>
    <button type="button" id="cq-connect" title="重新检查服务状态"><span></span><b>正在加载</b></button>
  </header>
  <p id="cq-status" role="status">从因果推断论文和讲座 PDF 原文中查找证据。</p>
  <form id="cq-form">
    <label for="cq-question">研究问题或关键词</label>
    <textarea id="cq-question" required maxlength="1200" rows="3" placeholder="例如，工具变量识别的是谁的因果效应？需要哪些假设？"></textarea>
    <div class="cq-actions">
      <button type="button" id="cq-reset" hidden>新问题</button>
      <span id="cq-context"></span>
      <button type="button" id="cq-search" hidden>仅检索文献</button>
      <button type="submit" id="cq-submit" disabled>检索文献</button>
    </div>
  </form>
  <div id="cq-examples" aria-label="常见问题"></div>
  <p id="cq-message" role="status" aria-live="polite"></p>
  <section id="cq-result" hidden>
    <h2 id="cq-asked" tabindex="-1"></h2>
    <div class="cq-grid">
      <div id="cq-claims"></div>
      <div id="cq-evidence"></div>
    </div>
  </section>
  <section id="cq-papers" hidden>
    <h2>相关文献</h2>
    <div id="cq-hits"></div>
  </section>
  <p class="cq-foot">资料来自论文和讲座 PDF。常见问答由交大模型起草，按原文核对整理。页码从收录文件的第一页起算，出版社版本可能不同。涉及公式、表格及 OCR 结果时，请核对原页。</p>
  <noscript>请启用 JavaScript 以检索文献。</noscript>
</section>

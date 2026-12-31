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
    <button type="button" id="cq-connect"><span></span><b>连接本机知识库</b></button>
  </header>
  <p id="cq-status" role="status">从论文和讲座 PDF 原文中找证据。提问和相关段落将发送到交大模型。</p>
  <div id="cq-help" hidden>
    <strong>此功能需要本机服务</strong>
    <p>在保存 PDF 的电脑上运行 <code>.\scripts\start-causal-rag.ps1</code>。若浏览器提示访问本地网络，请允许此站点连接，或直接打开<a href="http://127.0.0.1:8765/causal-qa/" target="_blank" rel="noopener noreferrer">本机问答页</a>。</p>
  </div>
  <form id="cq-form">
    <label for="cq-question">研究问题</label>
    <textarea id="cq-question" required maxlength="1200" rows="3" placeholder="例如，工具变量识别的是谁的因果效应？需要哪些假设？"></textarea>
    <div class="cq-actions">
      <button type="button" id="cq-reset" hidden>新问题</button>
      <span id="cq-context"></span>
      <button type="submit" id="cq-submit">检索并回答 <span aria-hidden="true">↗</span></button>
    </div>
  </form>
  <div id="cq-examples">
    <button type="button" data-q="分期实施政策时，传统双向固定效应估计为什么可能有偏？">分期实施与平行趋势</button>
    <button type="button" data-q="倾向得分接近零时，双重稳健估计还会遇到哪些问题？">重叠不足与双重稳健</button>
    <button type="button" data-q="双重机器学习为什么要交叉拟合？和正交性分别解决什么问题？">交叉拟合与正交性</button>
  </div>
  <p id="cq-message" role="status" aria-live="polite"></p>
  <section id="cq-result" hidden>
    <h2 id="cq-asked" tabindex="-1"></h2>
    <div class="cq-grid">
      <div id="cq-claims"></div>
      <div id="cq-evidence"></div>
    </div>
  </section>
  <p class="cq-foot">只检索本机 PDF。引文按文件页序定位，可能与印刷页码不同。涉及公式、表格或 OCR 识别结果时，请打开原页核对。</p>
  <noscript>请启用 JavaScript 以连接本机知识库。</noscript>
</section>

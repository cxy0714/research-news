# 因果推断问答

## 公开网站

[因果推断问答](https://cxy0714.github.io/research-news/causal-qa/) 面向所有读者。目录检索和已核对的常见问答在访客浏览器中运行，不需要登录、本机程序、校园网或 API 密钥。目录按中英文主题、英文标题词或 arXiv 编号匹配。主题命中页来自 PDF 正文检索，可能是文中提及该术语的任意一页。链接尽量指向 PDF 首页标明的 arXiv 版本，其余链接使用期刊 DOI 或 JMLR 页面。未匹配到公开链接的讲座只列标题和页码。

发布前在已有索引的电脑上更新公开目录。

~~~powershell
.\.venv\Scripts\python.exe -m research_news.causal_rag.catalog
node --test tests/causal-qa.test.cjs
~~~

生成的 <code>docs/data/causal-library.json</code> 仅含题名、公开链接、页数、主题页码以及已核实问答和短引文。更新问答时，可加 <code>--examples</code> 让交大模型在本机缓存区生成待审草稿，使用现有 API 额度。人工比对 PDF 并编辑 <code>research_news/causal_rag/examples.py</code> 后重新生成目录。构建时逐字验证每个引文，原页变化会报错，文献缺失会跳过该题。草稿不会自动上线。

## 实时问答的公开试用

公开目录与实时服务分开运行。<code>docs/data/causal-endpoint.json</code> 的 origin 指向本次试用的临时网址，清空时网页只查公开目录。网站不会连接访客电脑的本机服务。实时服务需要一台能正常访问交大 API 的后端主机，且运营者须同意承担公开用量。先确认令牌有效期、允许用途和额度，参阅[交大 API 说明](https://apps.hpc.sjtu.edu.cn/posts/claw-guide-sjtu-api)。

独立的 <code>serve-public</code> 入口只监听本机 8766，只有状态和提问两个接口。试用设计通过 Cloudflare 提供 HTTPS 并读取其传递的访客地址。网页只接受经核验的 <code>*.trycloudflare.com</code> HTTPS 地址，服务断开后退回目录检索。[临时隧道](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/) 仅适合测试，地址可能变更。正式运行需要稳定的域名和持续在线的后端。停用时关闭隧道和公开服务，将 origin 清空后重新发布。禁止向公网转发带原件浏览功能的 8765 端口。

本站通过上海交通大学网络信息中心的「交我算」平台调用校内部署的 DeepSeek V4 Flash（<code>deepseek-chat</code>）。平台和模型名称见[交大 API 文档](https://apps.hpc.sjtu.edu.cn/posts/claw-guide-sjtu-api)。

全站共享每日 200 次实时提问额度，北京时间零点重置。该上限由本站设置。<code>RAG_PUBLIC_DAILY</code> 可以调低限额，最高为 200。实时服务上线后，网页会显示后端报告的上限和今日剩余次数。检索目录和查看常见问答不占额度。每分钟全站最多提问 2 次，同一来源每 10 分钟最多 3 次，同时只生成一份答案。每个获准处理的问题计 1 次，模型请求失败也计入额度。一次提问可能触发多次模型请求。

CORS 和来源检查无法代替全局限额。额度库保存时间和加盐后的地址摘要。公开服务不记录问题正文，不返回本地文件路径或 PDF 下载接口。问题和回答经 Cloudflare 转发，问题、上一轮问题及检索片段按需发送给交大模型。请勿提交敏感信息。

### 检查、恢复和关闭试用

在保存 PDF 的电脑上进入仓库，运行 <code>.\scripts\causal-trial.ps1</code>。它向本机和临时公网地址查询状态与剩余额度，不消耗提问次数，也不会调用模型。要确认交大令牌可用，请在公开页面提一个新的研究问题。

若电脑重启或终端退出，在两个 PowerShell 窗口依次运行下列命令。待第一个窗口显示服务已启动，再运行第二条。两个窗口均须保持运行。

~~~powershell
.\scripts\causal-trial.ps1 -Action Api
.\scripts\causal-trial.ps1 -Action Tunnel
~~~

第二条命令只尝试恢复本机缓存中的 Cloudflare 临时通道。签名客户端和临时凭据位于已忽略的 <code>.cache/causal-rag/</code> 中，切勿上传。Cloudflare 不保证临时网址可恢复。若网址已失效，需要重新分配并验证新地址，更新 origin 后再发布网站。校内模型令牌失效时应暂停试用，更新本机配置后重启 API。

停止时，先在通道窗口按 Ctrl+C，再在 API 窗口按 Ctrl+C。需要长期关闭时，将 origin 设为空字符串后重新发布网站，公开目录和常见问答仍可使用。

## 本机完整问答

在保存 PDF 的 Windows 电脑上，从仓库根目录运行以下命令。重复执行会先检查现有服务。

~~~powershell
.\scripts\start-causal-rag.ps1
~~~

打开 [本机问答页](http://127.0.0.1:8765/causal-qa/)。服务只监听本机的 8765 端口，关闭或重启电脑后需要重新启动。

问题和上一轮问题发给交大模型生成英文检索词，本机以 SQLite FTS5 检索段落，用多语种 MiniLM 匹配文档并重排候选段落。第二次请求只附上候选 PDF 原文与标题页码。服务端按模型选择的编号取回原文，检查引文是否属于对应页。引文匹配不保证推理成立，关键结论要核对上下文。

引用可打开 PDF 原页。「只追问这篇」将检索范围限定到选中的 PDF，「新问题」清除上一题及范围。页面只在当前标签页的内存中保留问题。不要把服务转发到公网或共享的反向代理，接口没有多用户认证。

## 更新

~~~powershell
# 增量更新新增、变动及删除的 PDF，补齐 OCR 和文档向量
.\scripts\start-causal-rag.ps1 -Update

# 修改网站代码后重建本机网站
.\scripts\start-causal-rag.ps1 -BuildSite

# 查看处理数量或直接在终端提问
.\.venv\Scripts\python.exe -m research_news.causal_rag status
.\.venv\Scripts\python.exe -m research_news.causal_rag ask "交叉拟合和正交性分别解决什么问题？"
~~~

也可以在终端前台运行 <code>python -m research_news.causal_rag serve</code>，按 Ctrl+C 停止。启动脚本的后台服务可通过任务管理器结束，实际 Python 进程的 PID 见 <code>.cache/causal-rag/server.log</code> 的启动记录。修改模型或后端后需要重启服务。

## 新环境

1. 使用 Python 3.11 创建并激活仓库的 <code>.venv</code>，安装 Poppler，确认 <code>pdftotext -v</code> 可用。使用支持 FTS5 的 SQLite。
2. 运行 <code>python -m pip install -e ".[rag,docs]"</code>。在本机 <code>.env</code> 配置现有的 SJTU_API_BASE、SJTU_API_KEY。RAG_MODEL 默认继承 DAILY_MODEL 或 SJTU_MODEL_FAST。密钥只在服务端读取。
3. 按原目录放入 PDF 后启动脚本。初次运行下载固定版本的 [多语种 MiniLM](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2)，只使用分词器和量化 ONNX 文件，下载后校验 SHA-256。网络有需要时可在当前 PowerShell 中设置 <code>$env:HF_ENDPOINT</code> 指向可信镜像。OCR 使用 rapidocr-onnxruntime 包内的中英 PP-OCRv4。已下载的模型可以离线使用，回答仍需交大 API。

## 收录与限制

只扫描以下 PDF 缓存，不读取精读、摘要清单、讲座转写、网页或其他 JSON 和 Markdown 文件。

- <code>data/highlights/*/*.pdf</code>
- <code>data/conferences/*/pdfs/*.pdf</code>
- <code>data/talks/slides/*.pdf</code>

按文件内容去重，优先收录 causal_inference、efficiency_dml 和 OCIS，其他目录按前两页的原文术语筛选，缺少可读文字层的文件保留待 OCR。主题筛选可能误收或漏收。页码从文件第 1 页开始。Poppler 提取文字，PDFium 核对页数，稀疏页或乱码页走本地 OCR，识别结果更完整时才替换。公式、图表、双栏阅读顺序和个别标题可能识别不准。

索引、模型、本地构建及服务日志都在已被 Git 忽略的 <code>.cache/causal-rag/</code>。建库报错的文件会列出路径，下次更新重试。可用 <code>python -m research_news.causal_rag index --skip-ocr</code> 先建立文本索引，后续再运行完整更新。修改解析方式后，用 <code>python -m research_news.causal_rag index --refresh</code> 重建。

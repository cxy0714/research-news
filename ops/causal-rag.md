# 因果推断问答

在保存 PDF 的 Windows 电脑上，从仓库根目录运行以下命令。重复执行会先检查现有服务。

~~~powershell
.\scripts\start-causal-rag.ps1
~~~

打开 [本机问答页](http://127.0.0.1:8765/causal-qa/) 或网站导航中的「因果推断问答」。从网站使用时，浏览器需要允许连接本机。服务只监听本机的 8765 端口，关闭或重启电脑后需要重新启动。其他电脑打开静态页面时无法连接这台电脑的服务。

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

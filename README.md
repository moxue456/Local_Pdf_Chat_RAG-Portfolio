# Local PDF Chat RAG

上传文档、用自然语言提问，并通过文件名、页码和引文回查回答依据。提供 Gradio 页面和 FastAPI 接口，适合在本机检查文档问答的检索、生成和引用行为。

基于 Will Wei 的 MIT 开源项目。上游提供文档问答界面、API 和混合检索，Portfolio 补充统一解析、双索引原子发布、结构化引用、回归测试和检索消融。展示与评测基于 `main` 的冻结提交 `2287922ff7b4c57d7b17a38f1e2db91d5cc8db31`。[上游源码](https://github.com/weiwill88/Local_Pdf_Chat_RAG/tree/38b39f641a5228673fc46a64c802307e2e6d5209) · [MIT 许可](LICENSE) · [面试项目概览](PORTFOLIO_OVERVIEW.md)

## 工作流程

```mermaid
flowchart LR
    UI["Gradio"] --> Upload["文档上传"]
    API["FastAPI"] --> Upload
    Upload --> Parse["文档解析 · PDF 用 pdfplumber"]
    Parse --> Split["切分并保留页码或位置"]
    Split --> Build["同批构建 · 向量化与分词"]
    Build --> Store["进程内双索引快照 · FAISS 与 BM25"]
    UI --> Retrieve["递归检索 · Hybrid"]
    API --> Retrieve
    Store --> Retrieve
    Retrieve --> Rank["可配置重排"]
    Rank --> Context["组装候选证据"]
    Context --> LLM["LLM 生成结构化回答"]
    LLM --> Check["引用 ID 与引文校验"]
    Check --> Answer["答案、引用或拒答"]
    Retrieve -->|没有候选证据| Answer
```

- **文档入库**支持 PDF、TXT、Markdown、DOCX、XLS/XLSX、PPTX。pdfplumber 提取 PDF 文本和表格。FAISS 保存向量和来源元数据，BM25 提供关键词召回；同一批次的新索引构建成功后才一起替换当前快照。
- **问答**结合向量召回与关键词召回，按配置进行候选重排，再调用模型生成回答。Evidence ID 将候选和引用关联，校验器检查 ID 及引文。可从 API 单独取回候选和引用检查结果。
- **证据不足**时可以返回拒答。引用可回查来源；判断证据是否支持具体主张仍需人工核对或专门评测。

[完整架构与代码入口](openwiki/architecture/overview.md) · [关键技术决策](docs/design-decisions.md)

## 评测结果

冻结版本在最终评测中 **67/67 项离线测试通过**。原 18 题复跑复现五组排序指标和漏证据题号。扩充后的合成留出集共 **42 题，34 题可回答**，另有 8 道独立开发题。下表排序指标以 34 道可回答题计算，延迟覆盖全部 42 题。

| 方案 | Recall@5 | MRR@5 | nDCG@5 | CPU p50（ms） | CPU p95（ms） |
| --- | ---: | ---: | ---: | ---: | ---: |
| BM25 | 0.8382 | 0.5564 | 0.6269 | 0.56 | 0.77 |
| Dense | 0.7794 | 0.5475 | 0.5771 | 13.08 | 17.20 |
| Hybrid | 0.8235 | 0.5809 | 0.6240 | 12.89 | 16.75 |
| RRF | 0.8235 | 0.5441 | 0.6151 | 12.80 | 15.21 |
| RRF + CrossEncoder | 0.9118 | 0.9118 | 0.8923 | 2398.53 | 3901.04 |

CrossEncoder 将 RRF 的 Recall@5 提升 **8.82 个百分点**，CPU p95 从 **15.21 ms** 增至 **3901.04 ms**。另有 4 题的所需文本块未进入 RRF 前十。延迟为单轮检索观测，排除模型加载、索引构建与生成。

**历史 DeepSeek 三题烟测**中，JSON、Schema、引用 ID 和定位分别为 3/3，可回答题引用完整为 2/2，无答案拒答为 1/1。42 题消融发起 **0 次生成请求**。

[完整评测报告](FINAL_EVALUATION_REPORT.md) · [指标、失败案例与复算](docs/evaluation-guide.md) · [逐题结果](evaluation/final_review_20261216/replay42/)

## 本机运行

从包含冻结版本代码的 checkout 运行。以下以 Windows PowerShell 和 Python 3.10 为例。macOS 或 Linux 可用 `python3.10 -m venv .venv` 和 `source .venv/bin/activate`，后续将虚拟环境的解释器路径换为 `python`。

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item example.env .env }
```

任选一个运行后端。Ollama 须在本机监听 11434，并拉取 `OLLAMA_MODEL_NAME` 对应模型，代码默认 `deepseek-r1:8b`。SiliconFlow 使用 `SILICONFLOW_API_KEY`，Magick 使用 `MAGICK_API_KEY`、`MAGICK_API_URL` 和 `MAGICK_MODEL_NAME`。配置仅保存在本机，首次向量化和 CrossEncoder 执行可能需要下载模型。P2-003 的 DeepSeek 直连接口属于独立烟测。

```powershell
# Gradio，打开 http://127.0.0.1:7860
.\.venv\Scripts\python.exe -c "from rag_demo import demo, CSS, THEME_JS; demo.launch(server_name='127.0.0.1', server_port=7860, share=False, css=CSS, js=THEME_JS)"
# FastAPI，打开 http://127.0.0.1:8000/docs
.\.venv\Scripts\python.exe -m uvicorn api_router:app --host 127.0.0.1 --port 8000
```

选择 Gradio 或 FastAPI 完成整段演示。两者各自启动时持有进程内索引，需要在所选入口重新上传。可先生成合成语料，避免使用私人 PDF。

```powershell
.\.venv\Scripts\python.exe -m evaluation corpus .\demo-corpus
curl.exe http://127.0.0.1:8000/api/status
# atlas-a.pdf 第 1 页包含 AX-17 的额定压力
curl.exe -X POST -F "file=@demo-corpus/atlas-a.pdf" http://127.0.0.1:8000/api/upload
Invoke-RestMethod -Uri http://127.0.0.1:8000/api/ask -Method Post -ContentType 'application/json' -Body (@{question='AX-17 的额定压力是多少？';model_choice='ollama';enable_web_search=$false;include_candidates=$true} | ConvertTo-Json)
```

本次在冻结版的现有 Python 3.10 环境验证了 Gradio 首页（HTTP 200）、FastAPI OpenAPI 与状态接口（HTTP 200），以及空知识库问答拒答。依赖命令通过 `--dry-run --no-index` 核对，干净环境的联网安装未重新执行。Ollama 本机端口未监听，因此有证据的真实生成与引用演示仍待录制。

运行离线回归可安装开发依赖，然后在相同 checkout 执行测试。请先完成依赖安装。

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
$env:PYTHON_DOTENV_DISABLED = '1'
$env:RAG_SKIP_BACKEND_PROBE = '1'
$env:HF_HUB_OFFLINE = '1'
$env:GRADIO_ANALYTICS_ENABLED = 'False'
.\.venv\Scripts\python.exe -m pytest
```

## 演示与边界

待补真实运行截图或短视频。建议使用合成 PDF，依次录制 `atlas-a.pdf` 上传成功、AX-17 额定压力的回答与第 1 页引用、超出语料范围的问题获得拒答。此前上游示例 PDF 和截图的分发授权尚待确认。

当前适合单进程、本机实验。索引随进程结束消失，扫描件 OCR、多用户隔离、真实业务语料质量及大规模吞吐尚未验证。后续可先复盘前十候选漏证据，再测试候选规模与重排预算的取舍。

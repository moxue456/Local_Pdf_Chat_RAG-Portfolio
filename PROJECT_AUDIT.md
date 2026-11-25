# Local PDF Chat RAG 项目审计

审计日期 2026-11-23。版本 2.1.0，HEAD 为 `38b39f641a5228673fc46a64c802307e2e6d5209`。结论基于本地工作文件。Git 状态命令受工作树目录权限阻挡，不能确认工作树与 HEAD 完全一致。

**优先解决入库契约、索引一致性和引用溯源，再测检索质量。** 当前已经有 FAISS、BM25、混合检索、CrossEncoder、LLM 重排序和多后端生成，升级可沿现有模块推进。审计未读取真实密钥或原始 PDF，未启动服务或调用模型。

| 证据标记 | 含义 |
| --- | --- |
| 实测 | 本次实际执行并得到结果 |
| 源码 | 在本地文件核对的实现或配置 |
| 推断 | 从实现推演的影响，待补回归或集成测试 |
| 待验证 | 需要可运行环境、样本或实验数据 |

## 当前架构

```mermaid
flowchart TD
    UI[Gradio] --> In[process_multiple_files]
    API[FastAPI] -->|upload 临时文件| In
    In --> P[解析]
    P --> C[按页切块]
    C --> E[SentenceTransformer]
    E --> F[FAISS 与元数据]
    C --> B[jieba BM25]
    UI -->|问答| G[query_answer]
    API -->|ask| G
    G --> R[recursive_retrieval]
    F --> R
    B --> R
    R --> H[融合后本地候选重排序]
    R --> W[可选 SerpAPI 摘要]
    H --> K[累计去重证据]
    W --> K
    K -->|视情况改写| R
    K --> T[上下文和规则冲突检测]
    T --> L[Ollama 或云模型]
    L --> O[格式化回答]
    O --> UI
    O -->|正则提取来源| API
```

图中的索引是进程内运行时状态。独立启动 Gradio 与 API 时各有一套索引，多 worker 同理。单个进程内的调用共享同一套索引。

## 完整调用链与已有能力

1. **入库**。Gradio 上传事件调用 [process_multiple_files](rag_demo.py)。API `POST /api/upload` 将文件读入内存后写临时文件，通过 `asyncio.to_thread` 调用同一函数，只传临时文件名，再从展示字符串判定状态和抽取块数。入口先清空两套索引，然后逐文件解析。PDF 通过 pdfplumber 抽取 1-based 页码、文本和表格扁平行。TXT/Markdown 解码 UTF-8，DOCX 取段落，Excel 各工作表转字符串，PPTX 取文本形状。上述所有非 PDF 分支均以纯字符串输出，上传入口却统一传给期待 `(页码, 文本)` 序列的 splitter。非空纯字符串会迭代字符并触发解包错误，解析单测覆盖不到。PDF 不含通用 OCR，表格结构和阅读顺序待用合成样例验证。
2. **切块与索引**。使用 RecursiveCharacterTextSplitter，按页切分，中文标点优先，默认 400 字符、重叠 40。块携带来源名、页码、文档 ID，由时间秒和文件序号派生。编码使用惰性加载的 all-MiniLM-L6-v2，默认 384 维，生成 float32，无显式归一化。FAISS 以 L2 检索，按数量选择 FlatL2（≤10,000）、IVFFlat（≤100,000）或 IVFPQ，检索输出丢弃距离。BM25 使用 jieba 分词、BM25Okapi，只保留正分结果，同一上传末尾重复构建两次。文档分块浏览器通过全局缓存展示块内容，界面的 token 数是 jieba 分词数。
3. **检索与重排序**。Gradio 问答和 API 都调用 `query_answer`，Gradio 历史用于展示，当前生成只接收本次问题。无知识库且不开网时直接返回提示。每轮分别检索 FAISS 和 BM25 各 10 条，按块 ID 融合。密集分用线性名次折算，稀疏分除以当轮最大 BM25 分，权重 0.7/0.3。融合前 10 条进入默认 BAAI/bge-reranker-v2-m3 的批量 CrossEncoder 打分并取前 5，可切换为 Ollama 逐条评分。异常回退保序但可能绕过 top-k。独占 BM25 候选的元数据仍依赖全局向量库。
4. **联网与改写**。每轮有配置时调用 SerpAPI，摘要按 URL 或标题加摘要去重，直接进入上下文，绕过本地融合和 rerank。只有联网、空向量库时仍会调用查询 embedding。检索最多 3 轮，有材料时把前三条摘要交给 LLM 判断是否需要后续查询，用含“不需要”和长度上限控制停止。无严格改写响应类型、重复查询检测或全局上下文预算。跨轮按首次出现累积本地块，即使后续获得更高分也不重新排序。
5. **生成及返回**。按来源拼接上下文，调用规则冲突检测，提示模型依证据回答、忽略证据中的指令、标注文件和页码。SiliconFlow/Magick 走 OpenAI-compatible 客户端，Ollama 走本地 generate。独立 DeepSeek 适配可供 `call_llm_simple` 和事实脚本使用，主问答模型选项不包含该后端。回答经 think 标签格式化返回。已有 `stream_answer`，Ollama 可逐行读取，云分支一次返回全文，两个现行入口调用非流式函数。
6. **状态**。`GET /api/status` 返回配置布尔值、索引就绪、块数量、版本和固定 healthy。它可以作为存活信息基础，后端可调用性与知识库可服务性需要分别表示。

## 文件职责与耦合

| 文件 | 现有职责与接口 |
| --- | --- |
| config.py | dotenv、后端选择及 400/40、0.7、10/5、3 等参数。导入即探测 Ollama 并覆盖进程镜像、代理等设置 |
| rag_demo.py | Gradio UI、上传编排、聊天、块详情、监控、启动检查 |
| api_router.py | FastAPI/Pydantic、CORS、上传/问答/状态。上传依赖 UI 模块和字符串格式 |
| core/document_loader.py | 按扩展名解析，PDF 与其他格式返回契约分裂 |
| core/text_splitter.py | 对定位单元递归切块，继承页码 |
| core/embeddings.py | 模型缓存、批量与查询编码 |
| core/vector_store.py | FAISS 自动类型、位置到块 ID/正文/元数据映射、实例生命周期 |
| core/bm25_index.py | jieba 分词、BM25 构建、检索及清空 |
| core/retriever.py | 密集/稀疏融合、联网、局部重排序、查询改写。延迟回调 generator 造成双向依赖 |
| core/reranker.py | CrossEncoder 惰性实例、Ollama 相关性评分、保序降级 |
| core/generator.py | 上下文、提示、冲突标志、生成与格式化。流式和非流式准备逻辑重复 |
| core/llm_client.py | OpenAI-compatible URL、响应解析、云后端及短任务适配 |
| core/__init__.py、features/__init__.py、utils/__init__.py | 包标记与学习导引 |
| features/web_search.py | SerpAPI 请求和结果清洗，摘要不持久化 |
| features/conflict_detector.py | 基于年份、百分比和特定主题的布尔启发式，附有域名可信度函数 |
| features/fact_extractor.py | LLM 结构化事实提取与证据子串校验 |
| features/fact_comparator.py | LLM 三态比较、返回结构和逐字引用校验 |
| features/thinking_chain.py | 模型推理标签转可折叠 HTML |
| utils/network.py、version.py | HTTP session 和端口探测、共享版本 |
| requirements.txt、requirements-dev.txt、pytest.ini | 运行依赖、开发依赖、pytest 默认收集范围 |
| tests/、根目录 test_*.py、.github/workflows/ci.yml | 单元测试、手工实验、Ubuntu CI |
| README.md、README.zh-CN.md、openwiki/ | 快速入门、使用边界及模块参考 |

## 主要技术债务、引用与安全

| 优先级 | 证据与影响 | 建议验收 |
| --- | --- | --- |
| P0 | **源码** 解析输出和 splitter 输入不一致，pdfplumber 是直接导入却未声明；**推断** 干净安装可能缺 PDF 依赖，非 PDF 上传主路径失败 | 统一解析单元，声明直接依赖，合成 PDF 与全部声明格式分别入库和检索 |
| P0 | **源码** 上传先清空，逐步更新两个可变单例，BM25 重复建且空集合无守卫。FAISS build 在成功发布前修改映射。**推断** 失败可清空旧库或只留下部分新索引，并发可能读到错配内容或页码 | 定义成功上传替换语义，完整快照一次发布，失败保留旧快照。覆盖空文档、失败重试、并发读写和重复 rebuild |
| P0 | **源码** API 临时文件名进入来源字段，生成提示要求页码但无引用验证，API 通过正则扫描模型文本且丢弃文件名和页。网页日期可进入 URL 正则分组。**推断** 命中正确段落也可能返回空 sources 或虚假引用 | 上传保留逻辑文件名。记录 `document_id/chunk_id/page/offset/quote`；网页独立记录 URL、标题、采集时间。模型只引用候选证据 ID，校验存在、位置、逐字引用，再区分检索候选和实际引用 |
| P0 | **源码** 检索打印问题、摘要、片段和原始改写。SerpAPI 将密钥作为查询参数并记录原始请求异常。**推断** HTTP 异常可能把带密钥的 URL 写进日志。云生成及查询改写可把本地证据发送到第三方，改写后的搜索词也可能含证据 | 默认记录请求 ID、阶段、耗时和计数。敏感字段脱敏，定义本地/云/联网边界并用合成数据测试。用伪造 HTTP 错误断言日志不含敏感信息 |
| P0 | **源码** 默认脚本绑定 0.0.0.0，API 无鉴权、宽 CORS、无限制整文件读取、临时文件删除不在 finally，问题/模型参数约束弱，错误细节可能送回客户端。**推断** 不适合共享或公网部署 | 本地默认回环。外部访问再加鉴权和明确 CORS。限制字节、页数、并发和请求时长，校验格式，确保失败清理并映射 4xx/5xx |
| P1 | **源码** 错误文本和正常答案同类型，配置占位检查与底层仅检查真值不一致；HTTP retry 只挂载 HTTP 且默认 POST 不属于状态重试方法。导入配置触发网络探测。 | 集中类型化设置、显式启动探测及客户端生命周期。错误用稳定代码，定义超时与可重试条件，区分 liveness/readiness |
| P1 | **源码** think 格式化保留带属性的部分标签，反向配对时循环可能无法推进。**推断** 渲染安全依赖下游，异常模型输出可阻塞格式化 | 公共 API 返回纯文本结构，展示层生成固定标签，覆盖畸形和嵌套输入 |
| P1 | **源码** 当前融合不同尺度，BM25 丢弃零及负分，本地 rerank 与网页旁路，跨轮未统一排序。**待验证** 中文语料上的候选召回、rerank 净收益和延迟 | 对比原权重融合与 RRF、对比中文/多语言 embedding、固定候选评估 rerank，并记录实际降级、上下文长度及延迟 |

引用可靠性需分三层评测。**定位**检查文件、页码、块和原文，**引用准确率**检查被引用证据是否真正支持相邻主张，**忠实度**检查回答中所有可核实主张是否有证据支持。源码已有 PDF 页码传递起点，当前只能保证正常路径下候选块携带所提取页码。

## 事实功能审阅

- **源码** 主路径只使用 `detect_conflicts`。它按通用键比较数字/方法列表，未绑定主体、指标、单位、时间或范围；`evaluate_source_credibility` 未参与排序，域名子串判断也只适合作为弱信号。
- **实测** 单独提取执行 `_build_prompt` 函数，将 `conflict_detected` 在 True/False 之间切换，完整提示完全相同。代码把 `conflict_instruction` 传入 format，但模板未引用。两种生成流程均受影响。
- **源码** 事实提取与比较分工合理，和规则冲突检测有重叠但运行路径分离。抽取校验字段存在、来源和逐字证据，比较覆核三态以及引用是否出现在相应事实的 evidence。边界包括抽取提示允许 null 但 conditions 校验要求字典，比较允许空证据列表，相同 source_id 作为字典键会覆盖，逐字子串不能证明主体和结论获得支持。两处都重复解析模型 JSON 和围栏。
- **建议** 保留规则版本作为可评测基线，候选对按主体、指标、单位和可比范围预筛，再比较同类事实。用稳定 fact ID、证据 ID 和带定位原文统一校验，支持 `needs_more_info`。仅对评测证实有效的查询启用，记录规则、结构化方案各自精确率、召回率、弃权率与成本。

## 测试、CI 与文档差异

| 测试文件 | 源码覆盖 |
| --- | --- |
| tests/test_config.py | 占位密钥过滤和默认后端优先级 |
| tests/test_document_loader.py | TXT/Markdown UTF-8 内容与未知扩展名，未经过上传切块 |
| tests/test_no_key_fallback.py | 无 Key 时禁止 HTTP 访问的意图。静态发现从 generator 导入 `_call_openai_compatible_api`，实现已移至 llm_client，未重导出。待 pytest 确认收集错误 |
| tests/test_api_status.py | 直接执行状态处理函数并核对版本，未经过 HTTP 层 |
| tests/test_retrieval.py | BM25 排名、混合权重、mock 网页元数据、跨轮 URL/缺 URL 去重、提示词包含数据隔离指令 |
| test_conflict_baseline.py、test_fact_comparator.py、test_fact_extractor.py | 根目录手工实验。pytest.ini 只收集 tests，事实实验涉及真实模型配置，审计未运行 |

- **实测** 使用项目 Python 3.10.11 对 27 个 Python 源文件做内存编译，全部通过语法检查。在只复制指定源码与测试配置、不复制 dotenv 和 PDF 的临时副本里实际启动 pytest，解释器报 `No module named pytest`。随后借用本机 Anaconda 的 pytest 7.1.2 补跑，整套测试收集时在加载 FAISS 原生模块处出现 Windows 异常 0xc0000008。另行禁用 dotenv 和网络连接后，配置与解析测试两文件共 4 项通过（3.96 秒）。完整 CI 等价运行与行覆盖率仍待验证。语法检查不涵盖依赖导入或运行稳定性。
- **源码** CI 仅 Ubuntu/Python 3.10，push/PR 到 main，安装开发依赖，编译 Python，再禁用外部 pytest 插件自动加载、显式加载 pytest-cov，对 core/config 报告覆盖率，没有门槛。本次未使用历史 README badge 判定本地测试结果。官方文档确认 v7 用法。 [checkout](https://github.com/actions/checkout) · [setup-python](https://github.com/actions/setup-python)
- **待补** 优先做无密钥、无外网的合成 PDF 上传→搜索→带页码回答 E2E，以可控 embedding/LLM stub 固定结果。追加格式契约、双索引失败原子性、并发读取、CrossEncoder 排序/降级、API 返回状态、恶意或无效引用拒绝、事实假证据校验。真实模型能力在独立的实验入口验证。
- **文档核对** 两份 README 的流程与教学定位一致，其格式支持应区分解析与入库。openwiki 根导航、快速入门及八个分区的索引和正文均纳入检查。architecture/operations 的进程内状态符合代码，configuration 需补 DeepSeek 适配与导入副作用，core/document-processing 仍描述旧 pdfminer 接口，embeddings 指南需强调模型更换要重建索引。generation 与 features 冲突说明需修正提示未消费标志，web 搜索不走重排序。retrieval 指南可保留融合示例。Gradio/API 接口文档需标记实际启用的生成分支、上传替换语义和临时名问题；开发、测试指南的 CI 示例与真实覆盖证据分开维护。

## 依赖和技术栈

- 基线重现先声明 pdfplumber，检查 pdfminer.six 是否仍需作为直接依赖。运行依赖多为最低版本或未固定，优先生成可复现的 Windows/Linux 依赖约束，覆盖 FAISS、numpy、Torch、Sentence Transformers、FastAPI、Pydantic 兼容矩阵。Gradio 固定 5.2.2，按官方只向最新版本提供安全修复的策略，应优先核对公告并做接口烟测后升级。版本选择以干净安装和回归结果为准。 [Gradio 安全政策](https://github.com/gradio-app/gradio/blob/main/SECURITY.md)
- 保留 Python、FastAPI、Gradio、FAISS、BM25、Sentence Transformers 与当前 splitter 作为基线。以实测证明更换模型或索引的价值。LangChain 目前仅使用独立切块包，无需引入 LangChain 编排、LangGraph、GraphRAG 或多智能体。
- Docker 放在基础链路稳定之后。优先单 worker，给模型缓存、索引、非 root 用户与健康检查明确配置。Ollama 端点可配置，容器重启后验证持久化或重建策略，明确宿主机与容器网络。

## 保留与重构范围

| 保留 | 小步重构 |
| --- | --- |
| 已拆好的解析、切块、embedding、稀疏/密集索引与重排接口 | 从 UI 抽取共享入库服务，统一解析单元和结果类型 |
| PDF 逐页 metadata、FAISS/文本 ID 映射、网页去重与现有测试 | 双索引快照与可复现 chunk ID，统一排序结果与引用结构 |
| CrossEncoder 批量打分、Ollama 备选、云模型适配 | 按配置注入 LLM 客户端，复用生成准备逻辑，保留原 UI/API 行为的兼容层 |
| 三态比较与逐字证据校验、规则冲突基线 | 统一类型化 JSON 校验和证据映射，按可比性选事实对 |
| Gradio 分块演示、FastAPI 三个入口、双语文档与 CI | 修复上传状态、最小化日志、更新文档并增加编排测试 |

## 下一阶段优先级与预计工作量

按一名开发者净工作日估算，共 10–15 天。考虑 12 月中旬投递，先交付 P0 和评测主线，事实与部署以时间和实测收益决定范围。

| 优先级 | 工作量 | 交付和验收 |
| --- | --- | --- |
| P0 可运行基线 | 3–4 日 | 干净安装、修复测试收集、解析契约与快照发布、API 输入限制与脱敏，单个合成样例从上传到回答可重跑 |
| P0 引用与评测集 | 3–4 日 | 页码/块/原文定位和引用校验；建立约 40–60 条人工标注初版，覆盖关键词、语义、跨页、多文档、无答案与冲突，固定调参与留出集 |
| P1 检索消融 | 2–3 日 | 同语料比较 BM25、dense、现有融合、RRF、各融合加 rerank；固定模型版本/候选集，并单独验证查询改写与中文 embedding。输出 Recall@k、MRR/nDCG、引用准确率、忠实度、拒答质量、p50/p95、失败率及调用成本 |
| P2 结构化事实 | 1–2 日 | 对比规则基线和结构化三态，覆盖单位、时间、对象、条件缺失与真实冲突 |
| P2 Docker 与演示 | 1–2 日 | 构建和启动烟测、健康检查、重启验证、发布可复现演示与结果摘要 |

实验保存语料版本、文件哈希、样本/证据 ID、代码提交、模型 revision、参数、硬件、时延明细和逐题结果；固定评测提示词，人工抽查引用和忠实度，保留失败案例与原始指标。当前暂无实测性能提升数据。下一阶段从 **可运行基线** 着手，开发者学习及面试手册在实现和实验稳定后编写。

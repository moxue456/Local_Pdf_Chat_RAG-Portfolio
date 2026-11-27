# 开发问题日志

从 P2 起按问题追记。仅登记可核对的信息，保留失败路径。根因未证实的条目标注待确认。禁止写入凭据。

## P2-001 · 2026-11-23 · P2 · RESOLVED

- 现象与关键证据：`evaluation/metrics.py::ranking_scores` 使用 `1 / hits[0] if hits else 0.0`，第 6 名仍贡献 MRR@5；先去重再排名会把重复占用的名次压缩。当前引用定位的分母仅计 `len(sources)`。
- 排查：静态核对排名、候选、检查结果和报告的定义。P1 的 MRR 定义是全排名，本轮需要独立的 MRR@5。引用尝试失败导致来源不返回时会从原定位分母消失；没有生成时也需要明确不可测。
- 尝试：直接复用 P1 汇总口径未满足 P2 的截断排名及失败处理要求。
- 根因：两阶段指标口径与聚合分母不同。
- 解决方案：独立输出 MRR@K，重复 ID 占原位置且仅首次命中；保留 P1 全排名 MRR。定位按引用尝试/异常交付计数，同一引用不得被重复兑现；无生成记录的生成指标为空。
- 验证：待运行边界回归和完整测试。
- 影响与后续：消融比较需保留失败样本、分母、原始排名和可核对标注。

## P2-002 · 2026-11-23 · P2 · RESOLVED

- 现象与关键证据：`core/reranker.py::rerank_with_cross_encoder` 在初始化或预测失败时记录“交叉编码器不可用，跳过重排序”或“交叉编码器重排序失败”，返回保序结果。
- 排查：默认生产降级行为会使实验组结果看似正常。
- 尝试：直接调用生产包装器无法由返回结构区分模型预测与降级。
- 根因：返回结构无降级信号。
- 解决方案：消融框架直接使用现有模型加载器并进行批量 predict，任何失败独立记录，保持生产路径原状。
- 验证：待运行实验与注入失败测试。
- 影响与后续：无实际重排的记录不得作为 CrossEncoder 实测成绩。

## 历史回溯

下列条目来自实施报告、当前会话或已核对的 Git 记录。历史信息不完整处不推定。

### H-001 · P0 · RESOLVED

- 现象与关键报错：非 PDF 的解析返回字符串，切块要求页码与原文；Python 3.10 的 multipart spool 缺少 ZIP 读取接口，DOCX/XLSX/PPTX 上传返回 HTTP 422、详情“无法解析文档，请检查格式和文件内容”。原始内部异常历史信息不完整。
- 涉及与排查：`document_loader.extract_text`、`text_splitter.split_text`、`api_router.upload_file`；基于六种合成文件逐项隔离，直接流方案的三类 Office 测试失败。
- 根因与修复：契约不一致及 Python 3.10 spool 兼容性。采用 DocumentPart、保留定位，Office 兼容路径使用大小受限的内存流。
- 验证：P0 项目虚拟环境完整 pytest，28 项通过；影响为非 PDF 入库及引用定位。后续保留格式矩阵。

### H-002 · P0 · RESOLVED

- 现象与关键日志：上传开始“清理历史数据”，且日志阶段重复“构建BM25检索索引”；历史无完整故障运行日志。
- 涉及与排查：`rag_demo.process_multiple_files`、FAISS/BM25 build；静态发现失败可清空旧库，重复构建且读路径分别读取全局实例。未验证历史线上损失。
- 根因与修复：先清空后分次发布。共享入库先构建完整双索引，再原子发布快照；历史失败尝试细节不完整。
- 验证：P0 索引定向 pytest 7 项通过；影响为替换、并发一致性；多进程隔离仍存在。

### H-003 · 审计/P0 · OPEN

- 现象与关键报错：审计中借用 pytest 后 FAISS 扩展导入出现 `Windows fatal exception: code 0xc0000008`。
- 涉及与排查：FAISS swigfaiss 导入和 `core/vector_store.py`；审计环境完整收集失败，独立配置与文本测试 4 项通过。
- 根因：待确认。P0 在获准执行环境中导入 FAISS 1.15.1、创建 IndexFlatL2(2) 并 add，结果 ntotal=1；随后完整 pytest 通过，未复现。
- 影响与后续：不同执行环境可能不等价。再次出现时保存解释器、wheel、DLL 与权限差异。

### H-004 · P0 · RESOLVED

- 现象与关键报错：项目解释器报 `No module named pytest`；依赖检查报 `No matching distribution found for gradio==5.2.2`。另有旧测试从 generator 导入已移出的函数。
- 排查与失败尝试：原环境 pytest 无法启动，旧 Gradio 固定版本无法下载；检查依赖声明与实际迁移文件。
- 根因与修复：缺开发依赖、无可用 Gradio 版本与过时导入。D 盘隔离安装 pytest，更新 Gradio 版本和 llm_client 测试路径。
- 验证：P0 `pip install --dry-run -r ../requirements-dev.txt` 和全套 pytest 退出码 0。影响为环境可重现；干净安装仍可补测。

### H-005 · P0 · RESOLVED

- 现象与关键报错：测试启动器阻断所有 socket.connect 后，Windows asyncio socketpair 报 `OSError: Network disabled for tests`。
- 涉及与排查：P0 临时测试启动器、ASGI TestClient；全禁 socket 方案失败，查 traceback 确认发生在事件循环初始化。
- 根因与修复：误阻断本地事件循环；将离线拦截放在 HTTP 客户端。
- 验证：P0 全套 pytest 28 项通过；后续离线测试保留本地套接字。

### H-006 · 审计/P1 · RESOLVED

- 现象与关键证据：审计执行 `_build_prompt`，冲突参数真假输出相同；API 从回答正则抽取位置，无法验证文件名或页码，原始运行错误日志历史信息不完整。
- 涉及与排查：`core/generator.py`、`api_router.py`；检查提示格式化参数和正则来源。
- 根因与修复：冲突指导未进入模板，模型负责输出无校验位置。P1 注入指导，并使用候选白名单、逐字引文和服务端定位。
- 验证：P1 pytest 40 项通过，含合成 PDF 完整链、无效 ID 和虚构来源。语义支持仍需人工判断。

### H-007 · Git 历史 · RESOLVED

- 现象与关键证据：提交 `6017b29` 标题 `fix(retrieval): include web search results in final context (#55)`。
- 涉及与排查：检索与最终上下文，证据来自 Git 与当前联网候选回归；原始日志、失败尝试及更细根因历史信息不完整。
- 解决与验证：将网页检索结果纳入最终上下文；P1 的网页与本地混合引用测试通过。影响为可追踪网页引用，网页全文未校验。

## P2-003 · 2026-11-23 · P2 · RESOLVED

- 现象与关键报错：`Invoke-RestMethod http://127.0.0.1:11434/api/tags -TimeoutSec 3` 返回“无法连接到远程服务器”。
- 涉及文件与函数：`core/generator.py::query_answer_result` 的 Ollama 后端、`config.py` 本地服务探测。
- 排查与失败尝试：探测 Ollama 标签接口，未能获得模型列表；核对本机候选服务监听，后续结果另附。
- 根因：本次 Ollama 端点不可连接已确认；服务未启动、安装状态或端口差异的具体原因待确认。
- 处置与验证：保持模型生成指标未测，待核实本地可用生成服务；不加载真实 dotenv、不转向云端。
- 影响与建议：真实引用、拒答、协议失败率与端到端耗时均不能由纯检索或 stub 替代。

### P2-003 排查追加

- `Get-Command ollama` 未返回可执行项，候选监听端口 11434、1234、8000、8080 未见监听，常见安装路径未找到 Ollama。已发现本机 Embedding 与 CrossEncoder 的完整缓存，两者是检索模型，可继续实测检索。生成后端仍不可用，未读取云端配置。

## P2-004 · 2026-11-23 · P2 · OPEN

- 现象与关键证据：合成规范映射仅 7 个块，生产候选预算为 10。没有运行报错，限制来自 `evaluation/corpus.py::evidence_manifest` 与配置。
- 排查与尝试：尝试用原 18 题直接作方案选择，发现同批题用于选择和报告会泄漏评估信号，且小库可能使 Recall@5 饱和。
- 根因：P1 数据用于验证引用和基本检索，未包含独立调参集及足量干扰块。
- 解决方案：另标 8 个开发问题，保留原 18 个问题与标签，基于开发集选 E 的基准；固定候选预算，记录小库限制。
- 验证：待验证两个集合问题、ID 互不重叠，逐条标注与规范证据对齐。
- 影响与后续：本次数据足够做基线对比，候选规模与线上延迟决策需更大语料。

## P2-005 · 2026-11-23 · P2 · RESOLVED

- 现象与关键证据：`core/evidence.py::validate_answer` 的 JSON 解析错误和 `core/generator.py::query_answer_result` 的后端异常都暴露为 `status=error`。没有真实生成故障日志，本项来自静态核查。
- 排查与失败尝试：计划直接用状态统计协议失败率，发现会把网络/服务失败误计为非法 JSON。
- 根因：外部状态缺少错误来源维度。
- 解决方案：保留外部状态，内部标记 invalid_json、invalid_schema、generation_error；烟测只按可区分的结果计数。
- 验证：待运行针对性测试和本地探测。
- 影响与后续：可单列 JSON、协议结构与后端错误，不将未配置生成算作协议失败。

## P2-006 · 2026-11-23 · P2 · OPEN

- 现象与关键结果：实际 CPU 消融中 RRF + CrossEncoder 的 nDCG@5 为 0.9736，但 p50/p95 为 6001.68/8395.86 ms；同条件 RRF 为 0.6860 和 53.55/75.85 ms。运行返回 experiment exit=0，无重排回退或检索异常。
- 涉及文件与函数：evaluation/ablation.py::run_split、rerank_ids，实际 bge-reranker-v2-m3 推理。
- 排查与失败尝试：开发集先冻结对照，留出集逐题执行真实 predict，三次中位耗时。直接把重排固定加入 CPU 默认链路无法同时维持低延迟；未试 GPU 或裁剪候选。
- 根因：测得的额外开销集中在启用重排的实验组；具体算子和硬件利用率待 profiling。
- 解决方案：保留重排为可选能力，默认策略暂不更换，后续用隔离负载验证 GPU 与候选预算。
- 验证：python -m evaluation.ablation --repetitions 3，结果见 evaluation/results/p2-cpu/summary.json。
- 影响与建议：质量收益明显，CPU p95 超过 8 秒，端到端实际影响还需本地生成测量。
### P2-003 烟测结果追加

- 命令：python -m evaluation.smoke --output evaluation/results/p2-smoke.json。
- 诊断结果：blocked，generated_requests=0。实际错误：ConnectionError: HTTPConnectionPool(host='127.0.0.1', port=11434): Max retries exceeded with url: /api/tags (Caused by NewConnectionError("HTTPConnection(host='127.0.0.1', port=11434): Failed to establish a new connection: [WinError 10061] 由于目标计算机积极拒绝，无法连接。"))。启动器退出码 0 表示诊断已写入，未执行生成测试。
- 默认 Ollama 模型 manifests 目录不存在。服务拒绝连接已证实，软件实际安装及运行状态仍待确认。

## P2-007 · 2026-11-23 · P2 · OPEN

- 现象与关键结果：BM25 在 q06 返回空候选；q07 在 A–D 四组均缺 Atlas A 手册第 1 页，该页排第 6。Dense 和现有混合另在 q09、q14、q15 缺 Atlas A 第 1 页。均无执行异常。
- 涉及文件与函数：evaluation/ablation.py::run_split，core/bm25_index.py::search，core/retriever.py::hybrid_merge。
- 排查与失败尝试：复核各组原始排名与留出证据；BM25 单组对跨语言报警改写无有效候选，四种不带重排的策略均未解决 q07 的前五截断。
- 根因：所需块未进入前五已确认；q06 是否完全由分词、跨语言词面不匹配或 BM25 正分过滤造成，以及 q07 干扰排序原因，仍待细分。
- 解决方案与验证：同窗口加入真实 CrossEncoder，q07 两份手册页升为第 1、2 名，全部留出题前五已覆盖标注；没有更改原标注，暂不更换生产默认。
- 影响与建议：多证据与冲突题容易缺一侧来源。扩集后按照题型查看候选排名，并评估第 6 位以后证据与重排收益。

## P2 结束核验

- P2-001：RESOLVED。保留全排名 MRR，新增 MRR@K，回归覆盖第 6 名、重复证据、失败检索、无效与缺失引用。最终评分器重放核对 122 条逐题记录。影响为结果口径可重复，P1 历史报告保持原口径。
- P2-002：RESOLVED。实验使用项目同款 CrossEncoder 类及缓存的 bge-reranker-v2-m3 快照，调用真实 predict 并验证分数，不经过生产保序降级包装器。重排预热 ok，E 组留出 18 题无检索执行错误，非法分数注入测试通过。
- P2-003：OPEN。端点拒绝连接，实际生成为 0。后续连接本地生成服务后重运行三题。
- P2-004：OPEN。开发集/留出集隔离和标注一致性测试通过，7 块小语料的外部有效性限制仍在。
- P2-005：RESOLVED。非法 JSON 与错误结构测试通过，生成异常使用独立代号；烟测未连通，真实比例待测。
- P2-006：OPEN。重排 CPU 尾延迟，后续扩大语料后测 GPU 和独立候选预算。
- P2-007：OPEN。留出漏召回经逐题确认，真实重排修复该批前五覆盖，基础召回的排序原因待更大语料复核。
- 验证命令及耗时见 EXPERIMENT_REPORT_P2.md。定向 pytest 19 项通过，全套 pytest 47 项通过，Git 差异检查通过。
- 阶段统计：7 项问题，3 已解决，4 未解决；2 次实际失败尝试，均为本地端点探测。历史条目单独统计。主要教训是保留失败分母、探测真实执行、分开归因排序质量与生成质量，并用实测延迟约束重排决策。

### P2-003 · 2026-11-23 · DeepSeek 续测

- 配置核对：已存在 DeepSeek 凭据，变量名 DEEPSEEK_API_KEY；使用项目默认官方 HTTPS 端点及 deepseek-flash。凭据未输出。
- 新发现：常规递归流程可调用查询改写，旧云端包装器还会把 HTTP 错误折叠成字符串，无法用其直接保证三题三次及准确分错。
- 处置：沿用当前检索、提示与引用校验，烟测限定单轮；复用现有 DeepSeek 请求构造，串行专用传输关闭重试、重定向和代理继承，HTTP 发出前记录次数。原 Ollama 诊断保留。

### P2-003 · DeepSeek 续测结案 · RESOLVED

- 实际验证：evaluation.deepseek_smoke 单次执行，深度检索为原混合与重排，关闭查询改写。deepseek-flash 真实生成 3 次且均 HTTP 200；解析、Schema、引用 ID 与定位均 3/3，q01 和 q09 的事实逐项核对，q11 明确拒答且无引用。无新增失败请求。
- q01/q09/q11 端到端分别为 3519.92、5289.50、3171.48 ms；无权据此估计总体表现。原始拒答字段未保存，人工复核限于交付文本。
- 本次绕过无法连接的本机 Ollama，使用已有官方 DeepSeek 配置；Ollama 连接的底层原因仍待确认，旧诊断不覆盖。
- 指标、逐题 ID 及结果见 IMPLEMENTATION_REPORT_P2_003.md 和 evaluation/results/p2-deepseek-smoke.json。完整离线 pytest 49 项通过，Git 差异检查通过。


## P2-004 迁移审查 · 2026-11-24

- MIG-001 · RESOLVED。Windows 的 `rg ... README*` 返回 os error 123，原因是路径通配写法。改用明确文件名后核对到授权与截图引用。按实际 Git 清单构建 D 盘隔离快照，Gitleaks 无匹配，离线 pytest 49 项通过。后续使用明确路径或 rg -g。
- MIG-002 · OPEN。样例 PDF 已在上游历史 90073f1 出现，四张截图也受 Git 跟踪；已核对 LICENSE 为 MIT，未找到这些资产的独立授权记录，是否适用仍待确认。暂缓迁移，不删除本地文件。报告记录了许可依据、验收与替代演示方案。
- MIG-003 · RESOLVED。结果路径初筛对两份包含 URL 的文件产生误报；原因是正则没有约束盘符前的边界。用带边界规则复核无命中，848 条候选和 3 条引用与规范合成证据一致。
- 最终操作与命令见 PORTFOLIO_MIGRATION_AUDIT.md。本轮未提交、推送或修改远程，首次迁移仍待授权。


## P2-005 · 2026-11-25 · 推送待恢复

P2-005 独立迁移已在本地完成，首提 d2203461afeecede471b81c5ff708b24ab189102，共 111 个文件。离线 pytest 49 项通过，18.44 秒，无失败或跳过。Gitleaks 暂存扫描无匹配，暂存清单排除真实配置、虚拟环境、PDF 和截图。CI 禁用 dotenv、模型下载和后端探测，未执行付费调用。

已变更双语 README、example.env、协作文件和 CI，仅在独立目录统一换行与清理遗留 Markdown 尾空白。首次差异检查发现尾空白，初次修复因 Windows 默认 GBK 解码失败；随后使用 UTF-8 与字节级处理通过。新目录原无 Git 身份，使用账号 noreply，仅配置于新仓库。

HTTPS 推送失败，Git 报 Recv failure: Connection was reset，独立 curl 探测报 SSL/TLS connection timeout。失败发生在远程访问阶段，认证是否可用尚未确认。源项目和原 origin 未改。下一步恢复本机到 GitHub 的连接及必要的 Git 凭据，重新确认目标仍为空且私有，再正常推送，不强推。待 GitHub 核验后补记远程交付与 CI 状态。

## Issue #3 · 事实比较离线验证

原根目录脚本虽不在 pytest 默认 testpaths，导入和执行仍会调用模型。已拆出六个合成案例到 evaluation/fact_comparator_live_cases.json，observed_status 全为 null；根脚本需要显式 --live，纯导入无调用。fc05 仅确认数值等价，可比范围缺失，保留原预期但标记歧义；fc02 的简短引文未明示所有结构化条件。

修复同 ID 的两段证据相互覆盖，逐字检查各段且不拼接。非字符串状态与引用来源按无效输出处理，避免不可哈希类型异常。Windows 默认文本写入产生 CRLF 导致初次 diff --check 失败，转换本次四个修改文件为 LF 后通过。

项目 Python 使用 .venv/p0-test/run_p0.py 离线启动器，定向 tests/test_fact_comparator_offline.py --tb=short 为 18 通过（0.15 秒），完整 --tb=short 为 67 通过（19.14 秒），均无失败或跳过。未读取 .env 或调用模型。三态语义准确率、空证据策略与事实级定位仍待独立验证。分支 codex/issue-3-fact-comparator，未提交或推送。

## Issue #3 · DeepSeek 六题语义实测

2026-11-27 以冻结提交 9efa678daf5a949f1687b70552abbbd1c70c2c0b 的六题执行 deepseek-flash，获批预算 US$0.01。每题一次，共 6 次，不重试。正确 5/6，原始 JSON 6/6，逐字引用 12/12，空证据 0/6。API 返回 3585 输入、1166 输出 token，按非峰时官方费率核算 US$0.00123735。fc01 缺时间条件，模型仍判 conflict。保留失败与冻结标签，未改提示词。

## 2026-11-27 · Issue #3 版本冻结

2026-11-27 在运行相关 25 个本地文件与 PR HEAD `ee4cc7a28a935d33d55b6aa004c87f4b81d4edd6` 的 Git blob SHA 全部一致后执行隔离启动验收。Gradio 从 `rag_demo.demo` 以 `demo.launch(server_name="127.0.0.1", server_port=<空闲端口>, share=False, inbrowser=False, css=CSS, js=THEME_JS)` 启动，`GET /` 与 `/config` 均为 200，配置包含组件。FastAPI 从 `api_router.app` 以 `uvicorn.run(app, host="127.0.0.1", port=<空闲端口>)` 启动，状态与 OpenAPI 均为 200；两页合成 PDF 上传为 200，实际解析并发布 FAISS/BM25 索引，状态显示 2 块；空白上传返回 422，索引仍为 2 块。禁用 dotenv、后端探测和模型下载，使用固定数组替代文档 embedding。未运行真实回答或 Ollama；两进程均已停止。

未发现阻止交付的运行故障。默认脚本的全接口监听通过验收启动参数约束，保留为部署注意事项。本轮未改代码、依赖或 main。

# P2 检索消融与本地模型烟测报告

日期 2026-11-23。基于 [项目审计](PROJECT_AUDIT.md)、[P0 实施](IMPLEMENTATION_REPORT_P0.md) 和 [P1 实施](IMPLEMENTATION_REPORT_P1.md)。开始前检查 Git 状态，工作树已有未提交改动和未跟踪文件，本次未清理、暂存或回退。当前默认检索策略、原 18 条留出题标签、真实 PDF 和 .env 未修改。

## 结论

- **暂保留现有混合检索作为生产默认。** 留出集上 RRF 相比现有混合提高 Recall@5（0.8571 → 0.9643）和 nDCG@5（0.6546 → 0.6860），MRR@5 从 0.6310 降至 0.5952。保留 RRF 为可重复实验方案，扩集后再决定是否切换。
- **保留 CrossEncoder 能力，CPU 实时路径暂不强制开启。** 对开发集选出的 RRF 增加重排，留出集 nDCG@5 提升至 0.9736，前五覆盖所有标注证据，p95 从 75.85 ms 升至 8395.86 ms。没有实测 GPU，无法推定部署延迟。
- **保持候选预算 10。** 当前语料只有 7 个块，本轮没有改变候选预算，无法据此判断更大语料的最佳候选数。
- **真实生成烟测未能执行。** 本机 Ollama 标签接口两次探测失败，复查得到 WinError 10061，生成请求为 0。无法报告真实生成引用、拒答、JSON 协议失败率和端到端耗时。

## 代码与交付文件

| 文件 | 变更 |
| --- | --- |
| [DEVELOPMENT_LOG.md](DEVELOPMENT_LOG.md) | 本阶段持续问题记录及有证据的历史回溯 |
| [evaluation/metrics.py](evaluation/metrics.py) | 保留全排名 MRR，增加 MRR@K。重复证据占原名次、仅首次命中计分。失败检索不能凭残留候选获得命中 |
| [evaluation/development.jsonl](evaluation/development.jsonl) | 单独标注 8 条开发题，用于锁定重排对照 |
| [evaluation/ablation.py](evaluation/ablation.py) | 固定语料和参数，运行五组检索，保存逐题排名、失败和实测计时 |
| [evaluation/smoke.py](evaluation/smoke.py)、[evaluation/__main__.py](evaluation/__main__.py) | 本地生成探测及三题烟测，记录模型输出失败类别 |
| [core/evidence.py](core/evidence.py)、[core/generator.py](core/generator.py) | 内部区分非法 JSON、结构错误、后端错误，保持既有回答状态 |
| [core/vector_store.py](core/vector_store.py) | 实验可要求 FAISS 查询失败显式抛出，默认生产行为不变 |
| [evaluation/README.md](evaluation/README.md)、[tests/test_ablation.py](tests/test_ablation.py) | 指标和命令说明，新增 7 个边界回归 |
| [evaluation/results/](evaluation/results/) | 122 条逐题记录、汇总、真实本地烟测诊断 |

## 评测审查与实验设计

- 文档、块及证据 ID 在两个数据集中均与规范语料一致。开发题与留出题没有相同的问题文本或 ID，仍共享文档和部分事实类型。开发集 8 题中 7 条可回答，留出集 18 题中 14 条可回答、4 条无答案。A–E 共用同一留出集。
- Recall@5 计前五中唯一相关证据占标注总量；MRR@5 计前五首个命中倒数，首个相关项在第六名计 0；nDCG@5 用二值相关性和理想排名归一化。失败检索以空排名进入指标，重复 ID 不挤压原有名次。
- 已知无效引用、定位错误和可回答题生成后缺引用计入定位指标失败分母。ID 有效率单独以实际引用尝试计分。检索组未执行生成，因此定位率与拒答率为空，不算成功；无答案的服务错误也不算拒答。
- 统一使用 P1 的五份合成文档、共 7 个块，按 400 字符切块、重叠 40。每个召回分支的候选上限为 10，取前 5 计算排序指标。现有混合权重 0.7，RRF 常量 60。单轮，无联网、查询改写或生成。开发集按 nDCG@5、MRR@5、Recall@5 依次选出 RRF，E 组只在 D 组固定候选上增加真实 CrossEncoder。模型不可用时不得将保序回退计为 E。
- Windows，AMD Ryzen 9 8940HX，固定 CPU 4 线程，Python 3.10.11、PyTorch 2.14.1+cpu、Sentence Transformers 6.1.0。使用本机已有 all-MiniLM-L6-v2 快照 1110a243fdf4706b3f48f1d95db1a4f5529b4d41，和 bge-reranker-v2-m3 快照 953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e，无下载。每题每方案轮换顺序执行三次，取每题中位耗时，再计算 18 题的 p50/p95；不包含入库、模型加载与预热。

## 实际结果

[完整汇总](evaluation/results/p2-cpu/summary.json) 保留参数、文件 SHA-256、两个题集 SHA-256、逐题指标和错误计数。开发集 nDCG@5 依 A–D 为 0.6049、0.7404、0.7465、0.7754。真实重排预热成功，五组留出检索无执行异常。

| 留出组 | Recall@5 | MRR@5 | nDCG@5 | p50 / p95 (ms) | 引用定位准确率 | 无答案拒答率 |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| A BM25 | 0.8929 | 0.5238 | 0.6234 | 2.03 / 3.05 | 未测 | 未测 |
| B Dense | 0.8571 | 0.6190 | 0.6453 | 34.41 / 76.06 | 未测 | 未测 |
| C 当前混合 | 0.8571 | 0.6310 | 0.6546 | 64.30 / 83.83 | 未测 | 未测 |
| D RRF | 0.9643 | 0.5952 | 0.6860 | 53.55 / 75.85 | 未测 | 未测 |
| E RRF + CrossEncoder | 1.0000 | 0.9643 | 0.9736 | 6001.68 / 8395.86 | 未测 | 未测 |

### 失败样本

| 组 | 前五缺失及例子 |
| --- | --- |
| [A](evaluation/results/p2-cpu/test_bm25.jsonl) | q06 跨语言报警改写返回空候选；q07 缺 Atlas A 手册第 1 页 |
| [B](evaluation/results/p2-cpu/test_dense.jsonl) | q07、q09、q14、q15 缺 Atlas A 手册第 1 页，涉及多文档、跨页与冲突 |
| [C](evaluation/results/p2-cpu/test_hybrid.jsonl) | q07、q09、q14、q15 同样缺 Atlas A 手册第 1 页 |
| [D](evaluation/results/p2-cpu/test_rrf.jsonl) | q07 缺 Atlas A 手册第 1 页，所需块排名第 6 |
| [E](evaluation/results/p2-cpu/test_rrf_cross_encoder.jsonl) | 无前五漏召回；q07 两侧证据排第 1、2；q17 首个相关项仍排第 2 |

### 真实生成烟测

请求本机 http://127.0.0.1:11434/api/tags 返回连接拒绝。未找到 Ollama 命令、默认模型目录及所查候选监听端口。记录的计划题为 q01 正常回答、q09 跨页多证据及 q11 无答案。实际调用模型次数为零，引用 ID、定位、拒答、JSON 协议与端到端 p50/p95 均未测。没有调用付费 API。完整可审阅错误位于 [烟测诊断](evaluation/results/p2-smoke.json)。

## 实际验证与复现

本次使用项目虚拟环境。检索命令使用实际缓存快照路径，复现时将变量指向相同 revision 的本机文件夹，并选择新结果目录。运行期间将 TEMP、TMP 和缓存输出指向 D 盘。

~~~powershell
& .\.venv\Scripts\python.exe -B -X utf8 -m evaluation.ablation --embedding $mini --cross-encoder $cross --output evaluation/results/p2-cpu --repetitions 3
& .\.venv\Scripts\python.exe -B -X utf8 -m evaluation.smoke --output evaluation/results/p2-smoke.json
& .\.venv\Scripts\python.exe -B -X utf8 .\.venv\p0-test\run_p0.py tests/test_evaluation.py tests/test_ablation.py tests/test_citations.py --tb=short
& .\.venv\Scripts\python.exe -B -X utf8 .\.venv\p0-test\run_p0.py -vv --tb=short --junitxml=".venv\p2-test\junit.xml"
git diff --check
~~~

检索退出码 0。烟测退出码 0 代表阻塞诊断已写入。定向测试 19 项通过，完整 pytest **47 项通过，0 项失败或跳过**，耗时 12.72 秒。最终评分器从原始文件重放核对了 9 个方案/题集组合、合计 122 条逐题记录，汇总数字一致。Git 差异检查通过。

## 过程统计与下一阶段

P2 发现 **7 项问题，3 项已解决，4 项未解决**。实际失败尝试 **2 次**，两个独立本地服务探测分别以 PowerShell 连接失败与 Python WinError 10061 结束。方案设计阶段发现的口径不适用、同一题集不能同时选择与报告、保序降级不可计入重排成绩，记录在开发日志中；前五漏召回是结果级失败，未混入执行失败计数。历史条目单列，不计入 P2。

主要经验是分开衡量首条命中、证据覆盖、生成协议和语义支持，遇到工具回退先验证真实执行，并把质量变化与延迟同时纳入决策。下一阶段先连通本地生成后端补齐三题烟测，再扩大到更多文档及干扰块，保留独立留出集。优先比较 RRF 和现有混合，并在 GPU 或受限候选预算下重复 CrossEncoder 实验。

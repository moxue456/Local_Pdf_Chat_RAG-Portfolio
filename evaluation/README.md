# 合成 RAG 评测基线

dataset.jsonl 包含 18 条人工核对的合成问题。五个合成文件覆盖型号、报警、型号近似的 PDF、跨页定位，以及手册与公告对维护周期的冲突。corpus.py 从固定文本构造文件和规范证据映射，避免依赖仓库里的真实 PDF。扩展样本时追加唯一 query_id，更新证据标注，并用回归测试核对索引身份。

每行有 query_id、question、key_facts、relevant_document_ids、relevant_chunk_ids、relevant_evidence_ids、answerable、query_type。无答案题的相关证据列表留空，使用 key_facts 空数组。冲突题的两项来源各自保留。

```powershell
.\.venv\Scripts\python.exe -m evaluation corpus D:\rag-eval\synthetic
.\.venv\Scripts\python.exe -m evaluation run-local D:\rag-eval\predictions.jsonl
.\.venv\Scripts\python.exe -m evaluation score D:\rag-eval\predictions.jsonl --k 5
.\.venv\Scripts\python.exe -m evaluation review D:\rag-eval\predictions.jsonl D:\rag-eval\review.jsonl
```

run-local 需要系统已有 Ollama、已拉取的 Ollama 模型，以及本地已缓存的 Hugging Face 模型。它使用仅进程内合成索引、禁用 dotenv 和模型下载，模型选择固定为 Ollama，联网搜索关闭。自定义运行器可输出同样的 JSONL。预测记录包含最终候选顺序、结构化 sources、所有可解析的 citation_checks、status、answer 和 latency_ms。输出文件使用独占创建，避免覆盖现有实验。

| 指标 | 定义 |
| --- | --- |
| Recall@K | 前 K 个原始排名位置的唯一证据命中数除以该题标注的相关证据数，仅计可回答题 |
| MRR / MRR@K | 最终候选序列中首条相关证据名次的倒数，未命中为 0。MRR@K 也将 K 名后首次命中计 0，仅计可回答题 |
| nDCG@K | 二值相关性、log2 折扣，按该题理想排名归一化，仅计可回答题 |
| 引用 ID 有效率 | 模型提交的可解析引用尝试中，ID 位于该请求候选白名单的比例 |
| 引用定位准确率 | 已接受且与规范定位一致的引用数，除以引用尝试和已返回数量的较大值。可回答题若运行生成却没有引用，按一次缺失计入。 |
| 拒答率 | 无答案题中，明确返回 refused 的比例。校验失败和服务错误不计为拒答 |
| 耗时 | 查询总耗时，毫秒，按线性插值计算 p50/p95。包含检索和生成，不含入库 |

分母为零时返回 null，报告同时给出分母和逐题结果。定位正确只说明元数据一致。使用 review 导出的模板逐条填写回答主张、支持证据、关系和理由，再人工填写整体忠实度。自动评分不判断语义支持。

## P2 消融

使用 evaluation.ablation，显式传入现有 all-MiniLM-L6-v2 和 bge-reranker-v2-m3 的本地 snapshot 路径、全新的 --output 目录和 --repetitions。开发集仅用于选重排对照，指标比较使用原有 18 条留出题。脚本固定单轮，不使用 LLM 改写、联网或生成。用 evaluation.smoke --output <新文件> 单独探测并烟测本机 Ollama。

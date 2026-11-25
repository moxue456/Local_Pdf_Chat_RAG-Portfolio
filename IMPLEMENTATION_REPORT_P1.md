# P1 可信引用与 RAG 评测基线

实施以 [项目审计](PROJECT_AUDIT.md) 和 [P0 报告](IMPLEMENTATION_REPORT_P0.md) 为依据。保留 P0 回归与原有上传、索引替换及问答入口。本阶段没有调整 Embedding、混合融合或 Reranker 的参数。

## 修改文件

| 文件 | 变化 |
| --- | --- |
| [core/evidence.py](core/evidence.py) | 新增证据、引用、校验结果与安全渲染 |
| [core/knowledge_base.py](core/knowledge_base.py) | 文档 ID 由原始文件名和文件字节确定，块 ID 由文档 ID 和块顺序确定。同一批次的同名且字节相同文件去重 |
| [core/generator.py](core/generator.py) | 向模型提供带 ID 的候选，解析 JSON 并校验引用，共用候选准备逻辑。保留 query_answer 和 stream_answer 的文本输出签名 |
| [api_router.py](api_router.py)、[rag_demo.py](rag_demo.py) | FastAPI 和 Gradio 共用结构化问答结果。API 继续返回 answer、sources 和 metadata，新增状态与校验诊断 |
| [evaluation/](evaluation/) | 新增合成语料、18 条标注问题、评分器、本地运行入口和人工复核导出 |
| [tests/test_citations.py](tests/test_citations.py)、[tests/test_evaluation.py](tests/test_evaluation.py) | 新增引用与评测回归。P0 测试保留 |

## 证据结构与引用流程

| 对象 | 字段和来源 |
| --- | --- |
| Evidence | evidence_id、type、text。文档包含 document_id、chunk_id、filename、page、location。网页包含 url、title、timestamp，页码留空 |
| Citation | 服务端证据对象与模型提交的逐字 quote |
| CitationCheck | evidence_id、id_valid、quote_matches、supports_claim。ID 无效时 quote_matches 为空，语义支持一律标记 not_assessed |
| AnswerResult | answer、status、candidate_evidence、citations、citation_checks。状态为 answered、refused、unverified 或 error |

1. 文档 ID 使用文件名和字节的 SHA-256，块 ID 使用文档 ID 与块序号。本地 evidence_id 对块 ID 和原文取哈希，网页 evidence_id 对 URL、标题和摘要取哈希。相同文件与切块配置在重复入库时产生同一 ID，网页摘要发生变化时产生新 ID。
2. 生成提示列出候选证据，要求模型返回 status、answer 和 citations，各引用只提交 evidence_id、quote。无答案使用明确的 refused 状态。
3. 服务端按当前请求候选建立白名单，逐条检查 ID。通过后用精确子串检查非空引文。存在无效项或回答包含可识别的自造来源标记时，不发布原回答及其引用，返回 unverified；无法解析协议时返回 error。接受的文件名、页码、标题和 URL 全部来自候选元数据。
4. FastAPI 的 sources 只返回实际接受的引用。发送 include_candidates 为 true 才返回候选原文，默认 candidate_evidence 为 null。Gradio 沿用聊天文本与消息形状，来源区由同一个结果生成。旧的流式入口保留进度与最终结果，完整响应校验后才显示正文。

ID 存在与引文相符属于程序可验证的完整性。证据是否支持主张、回答是否忠实属于单独的人工复核维度。

## 评测集、指标和运行方式

[evaluation/dataset.jsonl](evaluation/dataset.jsonl) 包含 18 条对照合成语料逐题核对的问题，覆盖关键词、语义改写、多文档、跨页、无答案、来源冲突和文件名/页码混淆。每条包含 query_id、question、key_facts、relevant_document_ids、relevant_chunk_ids、relevant_evidence_ids、answerable、query_type。语料由两个多页 PDF、两份 TXT 和一份 Markdown 构成，可再增加 40–60 条规模的样本。真实解析和建索引测试验证了标注 ID 与实际证据一致。

[evaluation 使用说明](evaluation/README.md) 包含语料生成、离线预测输入、评分和人工复核命令。独立评分器计算可回答题的 Recall@K、MRR 和二值 nDCG@K，分别统计可解析引用尝试的候选 ID 命中率、已返回引用与规范证据的定位一致率、无答案题明确拒答率，以及查询耗时 p50/p95。服务错误和引用失败不计作拒答，分母为零返回 null。人工复核导出支持逐条主张记录 evidence_id、支持关系、备注，以及整体忠实度。

## 实际测试

在仓库根目录使用项目虚拟环境 Python 3.10.11、pytest 9.2.0 执行下列命令。沿用 P0 启动器，禁用 dotenv、清除进程中的真实密钥变量、拦截 requests HTTP；缓存、覆盖率和 JUnit 文件写入 D 盘。

~~~powershell
& .\.venv\Scripts\python.exe -B -X utf8 .\.venv\p0-test\run_p0.py -vv --tb=short -p pytest_cov.plugin --cov=core --cov=evaluation --cov-report=term --junitxml=".venv\p1-test\junit.xml"
git diff --check
~~~

**40 项通过，0 项失败，0 项跳过，耗时 41.25 秒。** core 与 evaluation 合计行覆盖率 72%，evidence 模块 90%，metrics 模块 91%。git diff --check 通过。单元测试验证引用协议和指标公式，集成测试使用实际上传、解析、FAISS、BM25 与候选检索，Embedding、重排序和 LLM 使用受控替身。评分回放只用于确认评分器可执行；未运行真实 Ollama、云端或真实业务文档实验，本报告无模型质量或性能比较数据。

### 逐测试结果

| pytest 用例 | 结果 |
| --- | --- |
| tests.test_api_status::test_status_reports_current_version_without_credentials | PASS |
| tests.test_citations::test_pdf_upload_to_verified_answer | PASS |
| tests.test_citations::test_rejects_invalid_model_references[unknown_id-False-None] | PASS |
| tests.test_citations::test_rejects_invalid_model_references[hallucinated_source-True-True] | PASS |
| tests.test_citations::test_rejects_invalid_model_references[wrong_quote-True-False] | PASS |
| tests.test_citations::test_mixed_web_and_local_multi_document_references | PASS |
| tests.test_citations::test_no_answer_is_explicit_and_has_no_citations | PASS |
| tests.test_citations::test_corpus_ids_match_ingestion_and_stay_stable_across_identical_uploads | PASS |
| tests.test_citations::test_provider_reasoning_is_removed_without_editing_raw_evidence | PASS |
| tests.test_config::test_api_key_validation_rejects_placeholders | PASS |
| tests.test_config::test_default_model_selection_order | PASS |
| tests.test_document_loader::test_extract_utf8_text_and_markdown | PASS |
| tests.test_document_loader::test_unsupported_extension_returns_no_parts | PASS |
| tests.test_evaluation::test_ranking_scores_known_values_and_no_duplicate_credit | PASS |
| tests.test_evaluation::test_dataset_labels_resolve_to_canonical_corpus | PASS |
| tests.test_evaluation::test_score_reports_invalid_ids_bad_locations_and_only_explicit_refusals | PASS |
| tests.test_evaluation::test_scoring_and_review_cli_accept_complete_offline_replay | PASS |
| tests.test_ingestion::test_upload_to_located_chunk[pdf-\u7b2c 1 \u9875-1] | PASS |
| tests.test_ingestion::test_upload_to_located_chunk[txt-\u5168\u6587-None] | PASS |
| tests.test_ingestion::test_upload_to_located_chunk[md-\u5168\u6587-None] | PASS |
| tests.test_ingestion::test_upload_to_located_chunk[docx-\u7b2c 1 \u6bb5-None] | PASS |
| tests.test_ingestion::test_upload_to_located_chunk[xlsx-\u5de5\u4f5c\u8868 Components-None] | PASS |
| tests.test_ingestion::test_upload_to_located_chunk[pptx-\u7b2c 1 \u5f20\u5e7b\u706f\u7247-None] | PASS |
| tests.test_ingestion::test_empty_or_invalid_upload_retains_active_knowledge_base[] | PASS |
| tests.test_ingestion::test_empty_or_invalid_upload_retains_active_knowledge_base[   \n] | PASS |
| tests.test_ingestion::test_empty_or_invalid_upload_retains_active_knowledge_base[\xff] | PASS |
| tests.test_ingestion::test_failed_second_index_keeps_both_indexes_and_closes_file | PASS |
| tests.test_ingestion::test_repeated_upload_replaces_both_indexes_and_old_snapshot_remains_readable | PASS |
| tests.test_ingestion::test_rejects_unsupported_and_oversized_files | PASS |
| tests.test_ingestion::test_gradio_upload_uses_shared_ingestion | PASS |
| tests.test_ingestion::test_reader_sees_old_pair_during_concurrent_replacement | PASS |
| tests.test_ingestion::test_blank_excel_retains_previous_knowledge_base | PASS |
| tests.test_no_key_fallback::test_cloud_provider_fails_cleanly_without_api_key | PASS |
| tests.test_no_key_fallback::test_web_search_failure_does_not_log_credentials | PASS |
| tests.test_retrieval::test_bm25_returns_relevant_document_first | PASS |
| tests.test_retrieval::test_hybrid_merge_combines_semantic_and_sparse_scores | PASS |
| tests.test_retrieval::test_recursive_retrieval_returns_web_results_with_source_metadata | PASS |
| tests.test_retrieval::test_recursive_retrieval_deduplicates_web_results_across_iterations[https://example.test/stable-source] | PASS |
| tests.test_retrieval::test_recursive_retrieval_deduplicates_web_results_across_iterations[] | PASS |
| tests.test_retrieval::test_build_prompt_treats_retrieved_content_as_untrusted_data | PASS |

## 已知局限与后续实验

- 校验只能判断引用 ID、引文和定位，无法检测正文里的任意语义幻觉。当前没有主张与证据的自动对齐。部分真实模型可能无法稳定按要求输出 JSON，协议失败率需在本地真实模型烟测后记录。
- 本地定位保留页码、段落、工作表、幻灯片或全文，暂无字符偏移和页面坐标。网页引用证据是检索摘要；URL 与标题来自检索记录，未复核网页全文。评测语料只标注本地合成文件。
- 下阶段先冻结语料、切块和模型版本，增加独立留出题及人工支持标注。分别运行 BM25、dense 和现有混合基线，再在同一候选预算下对比 RRF；固定候选后测开启/关闭重排序。记录召回、排序、协议失败、拒答、端到端 p50/p95 和逐题结果，用同一批人审样本比较忠实度。现阶段没有执行这些调参。

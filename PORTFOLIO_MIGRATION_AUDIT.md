# Portfolio 私有仓库迁移审查

日期 2026-11-24。已访问真实本地工作树 `D:\projects.agent\Local_Pdf_Chat_RAG`。当前分支 main，origin fetch/push 均指向上游 `weiwill88/Local_Pdf_Chat_RAG`。已保留原工作树修改。本轮仅新增本报告及追加开发日志，未提交、推送或修改远程仓库和 Git 配置。私有目标仓库为空依据前次 GitHub 只读核验，首次推送前需再次确认。

## 执行与结果

| 检查 | 实际操作 | 结果 |
| --- | --- | --- |
| 工作树 | `git status --short`、`git remote -v`、`git symbolic-ref --short HEAD`、`git ls-files --cached --others --exclude-standard` | main，有未提交及未跟踪开发成果 |
| 候选构建 | `git ls-files -z --cached` 和 `git ls-files -z --others --exclude-standard`，按精确路径复制当前文件字节到 D 盘虚拟环境下的隔离目录 | 原快照 106 个文件，其中已跟踪 65 个、未跟踪 41 个。清单记录各文件 SHA-256 |
| 密钥扫描 | `gitleaks version`、`gitleaks dir <snapshot> --redact=100 --no-banner --report-format json --report-path <本地报告>` | Gitleaks 8.30.1，原候选快照无匹配，退出码 0。未重扫历史、.env 或虚拟环境 |
| 结果审查 | 逐个解析 12 个 JSON/JSONL，按规范合成证据检查 ID、文件、页码及原文/引文；检查凭据样式、个人邮箱和绝对路径 | 848 条候选、3 条引用均对齐。未见密钥/认证头样式或邮箱；初筛把 URL 错判为盘符路径，加入路径边界后无命中。结果保留官方端点与回环地址、错误摘要和实验元数据 |
| 离线回归 | 在隔离快照用项目 Python 执行 `python -B -X utf8 <repo>/.venv/p0-test/run_p0.py --tb=short`，用仓库 .venv 内已有 pytest 依赖，TEMP/TMP 及缓存指向 D 盘 | 49 项通过，无失败或跳过，15.14 秒，退出码 0。启动器禁用 dotenv、移除凭据变量并拦截 Requests HTTP，无付费 API |
| 授权来源 | 读取 LICENSE，`git log -1 --oneline -- '*.pdf'`，检查双语 README | MIT，原版权所有者 Will Wei；PDF 在 90073f1 已出现，未找到 PDF 独立授权 |

### 排查记录

- 第一次 README 检索使用 `rg ... README*`，Windows 返回“文件名、目录名或卷标语法不正确 (os error 123)”。改用显式 README 文件名后确认了截图引用、上游徽章和归属。一次对审计文件名使用相同写法也触发同类错误，采用显式文件名处理。
- 结果路径检测最初宽泛匹配发生两次文件级误报，因为模式可把 URL 尾部的字母和冒号解释为盘符。带分隔边界的复核无命中。扫描未证明所有未来产物都安全，首次提交前需复扫当时的精确候选。

## 迁移范围与授权

- 保留入口、核心模块、扩展功能、工具、依赖、GitHub Actions、测试和根目录手工实验脚本。后者需按现有 pytest 范围排除真实模型手工试验。保留双语文档、OpenWiki、评测脚本与合成题集、原始实验结果、开发日志及各阶段报告。
- 保留 `LICENSE` 的原版权和许可全文，README 标注上游及基线提交，并分别描述上游成果与 Portfolio 新增功能。上游星标、CI、发行版数字应明确归属。MIT 允许复制和修改软件及随附文档，要求保留版权与许可声明。现有证据不足以独立确认样例 PDF 或截图内素材的权利。建议首批暂缓五个资产，修正 README 截图引用并以合成资料演示。 [OSI MIT 许可](https://opensource.org/license/mit)
- 暂缓已跟踪的 `挖掘机维修案例(样例）.pdf` 与 `images/demo-current.png`、`images/demo1.jpeg`、`images/demo2.jpeg`、`images/demo3.jpeg`。本地均保留。排除真实 .env、虚拟环境、Git 管理文件、缓存、模型权重、本地索引、测试产物、凭据和真实用户文档。保留示例配置 `example.env`。结果文件适合本次私有范围，未来公开前应复核内部路径、诊断文字及个人数据。

## 首次提交与协作方案

1. 获得下一阶段授权后，在 D 盘独立目录建立经过批准的 Portfolio 快照，以精确清单复制，保留本地源仓库及其历史。建议为私有仓库建立独立首次提交，README 链接上游和基线 SHA。直接推现有 main 会连同历史中的 PDF 一起传输，即使最新树移除该文件。若要求保留完整祖先历史，先解决历史资产授权，单独审查。
2. 在独立仓库将私有仓库设为 origin，将原开源仓库设为 upstream。源工作树原 origin 保持原值。初始化 main 后按清单暂存，核对 staged diff、忽略规则和经脱敏的 Gitleaks，复跑离线测试，再进行获准的首次推送。建立 main 的 PR/CI 合并流程，后续使用 codex/issue-N-描述 分支。
3. **Issue 交接**：ChatGPT 将需求收敛为包含目标、基线 SHA、文件范围、禁止事项、验收命令、API 预算和证据链接的 Issue 草稿。经授权发布后，Codex 从 Issue 读取要求，独立分支工作。遇到失败，按编号更新 DEVELOPMENT_LOG，并将脱敏信息和阻塞原因回链 Issue。
4. **PR 交接**：Codex 提交后开草稿 PR，关联 Issue，注明真实测试、未验证项目、结果文件与问题编号。ChatGPT 复查变更与验收证据，负责人审批合并。PR 合并后的 commit SHA、可重放命令和仍开放的问题写回 Issue 或开发日志。密钥、完整用户文档及原始敏感响应不进入 Issue、PR 或日志。

**验收标准**：远程仅含批准的文件；上游归属与许可清楚；原 origin 和源历史保持；无真实凭据或排除资产；离线回归通过；首次推送获授权后验证私有仓库 main、首次提交 SHA、默认分支和 PR/CI 入口。本轮尚未完成首次提交、远程配置、资产授权确认及私有仓库 CI。

## 精确候选清单

以下为原始核对快照的 106 个路径，另建议纳入本审查报告，并使用本轮追加后的开发日志。首次提交以重新核对的准入清单为准。

- `.github/ISSUE_TEMPLATE/bug_report.yml`
- `.github/ISSUE_TEMPLATE/config.yml`
- `.github/ISSUE_TEMPLATE/feature_request.yml`
- `.github/PULL_REQUEST_TEMPLATE.md`
- `.github/workflows/ci.yml`
- `.gitignore`
- `CHANGELOG.md`
- `CODE_OF_CONDUCT.md`
- `CONTRIBUTING.md`
- `DEVELOPMENT_LOG.md`
- `EXPERIMENT_REPORT_P2.md`
- `IMPLEMENTATION_REPORT_P0.md`
- `IMPLEMENTATION_REPORT_P1.md`
- `IMPLEMENTATION_REPORT_P2_003.md`
- `LICENSE`
- `PROJECT_AUDIT.md`
- `README.md`
- `README.zh-CN.md`
- `SECURITY.md`
- `api_router.py`
- `config.py`
- `core/__init__.py`
- `core/bm25_index.py`
- `core/document_loader.py`
- `core/embeddings.py`
- `core/evidence.py`
- `core/generator.py`
- `core/knowledge_base.py`
- `core/llm_client.py`
- `core/reranker.py`
- `core/retriever.py`
- `core/text_splitter.py`
- `core/vector_store.py`
- `evaluation/README.md`
- `evaluation/__init__.py`
- `evaluation/__main__.py`
- `evaluation/ablation.py`
- `evaluation/corpus.py`
- `evaluation/dataset.jsonl`
- `evaluation/deepseek_smoke.py`
- `evaluation/development.jsonl`
- `evaluation/metrics.py`
- `evaluation/results/p2-cpu/dev_bm25.jsonl`
- `evaluation/results/p2-cpu/dev_dense.jsonl`
- `evaluation/results/p2-cpu/dev_hybrid.jsonl`
- `evaluation/results/p2-cpu/dev_rrf.jsonl`
- `evaluation/results/p2-cpu/summary.json`
- `evaluation/results/p2-cpu/test_bm25.jsonl`
- `evaluation/results/p2-cpu/test_dense.jsonl`
- `evaluation/results/p2-cpu/test_hybrid.jsonl`
- `evaluation/results/p2-cpu/test_rrf.jsonl`
- `evaluation/results/p2-cpu/test_rrf_cross_encoder.jsonl`
- `evaluation/results/p2-deepseek-smoke.json`
- `evaluation/results/p2-smoke.json`
- `evaluation/smoke.py`
- `example.env`
- `features/__init__.py`
- `features/conflict_detector.py`
- `features/fact_comparator.py`
- `features/fact_extractor.py`
- `features/thinking_chain.py`
- `features/web_search.py`
- `openwiki/INSTRUCTIONS.md`
- `openwiki/architecture/index.md`
- `openwiki/architecture/overview.md`
- `openwiki/configuration/environment-and-models.md`
- `openwiki/configuration/index.md`
- `openwiki/core/document-processing.md`
- `openwiki/core/embeddings-and-vector-store.md`
- `openwiki/core/generation.md`
- `openwiki/core/index.md`
- `openwiki/core/retrieval-and-reranking.md`
- `openwiki/development/development-guide.md`
- `openwiki/development/index.md`
- `openwiki/features/index.md`
- `openwiki/features/thinking-chain.md`
- `openwiki/features/web-search-and-conflict-detection.md`
- `openwiki/index.md`
- `openwiki/interfaces/gradio-ui.md`
- `openwiki/interfaces/index.md`
- `openwiki/interfaces/rest-api.md`
- `openwiki/operations/index.md`
- `openwiki/operations/running-the-application.md`
- `openwiki/quickstart.md`
- `openwiki/testing/index.md`
- `openwiki/testing/overview.md`
- `pytest.ini`
- `rag_demo.py`
- `requirements-dev.txt`
- `requirements.txt`
- `test_conflict_baseline.py`
- `test_fact_comparator.py`
- `test_fact_extractor.py`
- `tests/test_ablation.py`
- `tests/test_api_status.py`
- `tests/test_citations.py`
- `tests/test_config.py`
- `tests/test_deepseek_smoke.py`
- `tests/test_document_loader.py`
- `tests/test_evaluation.py`
- `tests/test_ingestion.py`
- `tests/test_no_key_fallback.py`
- `tests/test_retrieval.py`
- `utils/__init__.py`
- `utils/network.py`
- `version.py`

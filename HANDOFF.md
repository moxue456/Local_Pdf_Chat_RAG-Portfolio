# 最近任务交接

P2-005 已推送并完成核验。首提 d2203461afeecede471b81c5ff708b24ab189102，111 个文件。本地与 GitHub main 的核验时的共同 HEAD 为 385c2ab069a86ac6cef89bca7bdfc6d83197a0b9。

- 验收：首提 Gitleaks 暂存扫描无匹配，49 项离线 pytest 通过（18.44 秒，无失败或跳过）。首提至已发布 HEAD 仅变更 DEVELOPMENT_LOG.md 和 HANDOFF.md，复用离线结果。
- 远程：[CI #1](https://github.com/moxue456/Local_Pdf_Chat_RAG-Portfolio/actions/runs/45574158885) 由 main 推送触发，已成功完成，核验 SHA 与本地一致。
- 收尾核验时工作区干净，本轮文档变更仅涉及 PROJECT_STATUS.md 与 HANDOFF.md。此前 HTTPS 推送阻塞已不影响交付，原诊断保留于开发日志。
- 后续：从 TASK_QUEUE.md 选择任务，通过 Issue 和草稿 PR 交接。样例 PDF 和四张截图继续暂缓分发。

## Issue #3 · 事实比较离线验证

原根目录脚本虽不在 pytest 默认 testpaths，导入和执行仍会调用模型。已拆出六个合成案例到 evaluation/fact_comparator_live_cases.json，observed_status 全为 null；根脚本需要显式 --live，纯导入无调用。fc05 仅确认数值等价，可比范围缺失，保留原预期但标记歧义；fc02 的简短引文未明示所有结构化条件。

修复同 ID 的两段证据相互覆盖，逐字检查各段且不拼接。非字符串状态与引用来源按无效输出处理，避免不可哈希类型异常。Windows 默认文本写入产生 CRLF 导致初次 diff --check 失败，转换本次四个修改文件为 LF 后通过。

项目 Python 使用 .venv/p0-test/run_p0.py 离线启动器，定向 tests/test_fact_comparator_offline.py --tb=short 为 18 通过（0.15 秒），完整 --tb=short 为 67 通过（19.14 秒），均无失败或跳过。未读取 .env 或调用模型。三态语义准确率、空证据策略与事实级定位仍待独立验证。分支 codex/issue-3-fact-comparator，未提交或推送。

## Issue #3 · 冻结启动验收

2026-11-27 在运行相关 25 个本地文件与 PR HEAD `ee4cc7a28a935d33d55b6aa004c87f4b81d4edd6` 的 Git blob SHA 全部一致后执行隔离启动验收。Gradio 从 `rag_demo.demo` 以 `demo.launch(server_name="127.0.0.1", server_port=<空闲端口>, share=False, inbrowser=False, css=CSS, js=THEME_JS)` 启动，`GET /` 与 `/config` 均为 200，配置包含组件。FastAPI 从 `api_router.app` 以 `uvicorn.run(app, host="127.0.0.1", port=<空闲端口>)` 启动，状态与 OpenAPI 均为 200；两页合成 PDF 上传为 200，实际解析并发布 FAISS/BM25 索引，状态显示 2 块；空白上传返回 422，索引仍为 2 块。禁用 dotenv、后端探测和模型下载，使用固定数组替代文档 embedding。未运行真实回答或 Ollama；两进程均已停止。

`compare_facts` 尚未接入主问答，主链仍使用规则冲突检测。独立语义评测只有六题，5/6 正确，保留 fc01 错例。CPU CrossEncoder p95 约 8.4 秒，Ollama 未验证，原 PDF 和四张截图因授权待确认未发布。本轮只更新文档，等待审查者批准合并。

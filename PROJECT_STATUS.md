# 项目状态

P2-005 迁移已完成。2026-11-25 核验本地 main 与 GitHub main 均指向 385c2ab069a86ac6cef89bca7bdfc6d83197a0b9。GitHub Actions CI #1 已成功完成。

P0 已实现统一解析和原子索引发布，P1 已实现结构化引用与合成评测，P2 已记录五组检索消融和三题 DeepSeek 烟测。首提的 49 项离线测试全部通过；之后至已发布 HEAD 仅变更交接与开发日志，本次未重跑。

默认检索策略未调整。当前结果限于小型合成语料，CPU CrossEncoder 尾延迟较高，Ollama 连接未验证，样例 PDF 与四张截图暂缓分发。后续见 TASK_QUEUE.md。

## 版本冻结 · Issue #3

冻结范围包括现有解析、索引、问答、引用与独立比较器交付。两服务回环启动验收通过。`compare_facts` 尚未接入主问答，主链仍使用规则冲突检测。独立语义评测只有六题，5/6 正确，保留 fc01 错例。CPU CrossEncoder p95 约 8.4 秒，Ollama 未验证，原 PDF 和四张截图因授权待确认未发布。等待批准合并 Draft PR #4。

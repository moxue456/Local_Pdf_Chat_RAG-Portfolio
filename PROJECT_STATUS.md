# 项目状态

P2-005 迁移已完成。2026-11-25 核验本地 main 与 GitHub main 均指向 385c2ab069a86ac6cef89bca7bdfc6d83197a0b9。GitHub Actions CI #1 已成功完成。

P0 已实现统一解析和原子索引发布，P1 已实现结构化引用与合成评测，P2 已记录五组检索消融和三题 DeepSeek 烟测。首提的 49 项离线测试全部通过；之后至已发布 HEAD 仅变更交接与开发日志，本次未重跑。

默认检索策略未调整。当前结果限于小型合成语料，CPU CrossEncoder 尾延迟较高，Ollama 连接未验证，样例 PDF 与四张截图暂缓分发。后续见 TASK_QUEUE.md。

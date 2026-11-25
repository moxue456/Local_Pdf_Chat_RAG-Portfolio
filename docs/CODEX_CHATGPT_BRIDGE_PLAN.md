# ChatGPT ↔ Codex 自动协作桥：可行性与实施方案

> 状态：只读可行性任务书；先验证，不改 RAG 业务代码。
> 仓库：moxue456/Local_Pdf_Chat_RAG-Portfolio

## 1. 结论：GitHub 共享不等于 ChatGPT 与 Codex 原生互通

当前普通 ChatGPT 聊天没有可直接启动用户 Codex 网页任务、向现有 Codex 会话发消息、或在 Codex 完成后自动恢复当前 ChatGPT 会话的原生工具接口。GitHub 连接只提供仓库读写能力，不会自动启动 Codex，也不会把 Codex 本地未推送结果回传给 ChatGPT。

OpenAI 官方帮助文档将 Chat、Work、Codex 视为不同体验；Codex 历史与 Chat/Work 分开。官方说明 Codex 不在 ChatGPT web/mobile 中作为可选体验，支持的桌面 Codex 会话可通过移动端 Remote 访问，但不会合并进 web/mobile 聊天历史。请按实际客户端核验，不要混淆网页、桌面和云端任务。

## 2. 已找到的案例与可借鉴技术

### 案例 A：OpenAI Developer Community 的有界协作循环

2026-11-02 的社区案例描述了跨现有 ChatGPT Work/Codex 会话的受控协调流程：协调端派发任务，执行端把结构化结果写回共享通道，协调端读取结果、发出下一条指令，并核验 ACK。作者明确说明这是一个已完成的案例，不代表官方原生功能或普遍可靠性。

可借鉴：任务 ID、接收/完成 ACK、结构化结果、幂等处理、权限边界。不能据此推断当前账号已具备同样连接器或接口。

案例：https://community.openai.com/t/a-bounded-chatgpt-work-codex-coordination-loop-across-existing-conversations-with-readback-and-acknowledgment/1411794

### 案例 B：Codex Agents API（托管执行）

OpenAI Agents API 提供托管 Codex harness。应用可以创建持久 session、发送任务、流式接收事件，并通过 webhook/事件跟踪完成、失败或等待输入。

边界：这是开发者 API 集成，不是把 ChatGPT 订阅里的 Codex 网页会话直接暴露给普通聊天。模型调用按 API 计费，可能另有沙箱/工具成本；需要协调服务、身份验证、任务状态和权限控制。

官方文档：https://developers.openai.com/api/docs/guides/agents-api/overview

### 案例 C：Codex SDK / App Server（本地执行）

Codex SDK 与 App Server 支持程序化启动、继续或恢复 Codex thread/turn，并接收增量事件，适合本地 Codex CLI/桌面执行端的自建客户端。

边界：这不是远程控制 ChatGPT 网页左侧 Codex 会话的 API。需要本机安装并运行 Codex CLI/App Server，授权后由本地桥接服务调用；电脑休眠或服务退出时本地执行端不可用。

官方文档：https://learn.chatgpt.com/docs/codex-sdk
https://learn.chatgpt.com/docs/app-server

### 官方产品边界

ChatGPT Work 可由支持的 GitHub PR 活动等事件触发，但这不等于 Work 能直接唤醒一个既有 Codex 会话，也不保证结果自动回到发起的普通聊天线程。

官方说明：https://help.openai.com/en/articles/20001275-chatgpt-work-and-codex
https://help.openai.com/en/articles/20001545-using-codex-cloud

## 3. 推荐架构

目标闭环：ChatGPT 发任务 → Codex 执行端收到 → ACK → 执行并测试 → 结构化结果回传 → ChatGPT 审查并可继续派发。

### 路线 1：低成本半自动桥（先验证）

- ChatGPT 通过 GitHub 集成创建任务 Issue。
- Codex Cloud 由用户启动一次任务，读取 Issue，执行并创建 PR/回写结果。
- ChatGPT 通过 GitHub 集成读取 PR、评论和结果。
- 仍需要用户启动 Codex；不能宣称完全自动。

### 路线 2：程序化自动桥（API 预算批准后再做）

- 执行端二选一：托管 Agents API，或本机 Codex SDK/App Server；不要两套都部署。
- ChatGPT 侧需要明确授权的 MCP/Connector/服务端工具，提供 create_task、get_task、send_followup、get_result。
- 协调服务保存任务队列、session/thread ID、幂等键、状态机和审计日志。
- 执行端通过事件/webhook 回传，再写入 ChatGPT 可读取的结果记录。
- 即使结果自动回写 GitHub，普通 ChatGPT 聊天也不会因此自动被唤醒；除非产品提供相应事件恢复接口，用户仍需主动查询或重新打开聊天。

## 4. 交给 Codex 的实施任务：先只读调查

1. 核对仓库 GitHub Actions、Issue、PR 权限和 Codex Cloud 环境状态。
2. 核验本机是否已安装 Codex CLI；未安装则只记录，不擅自安装。
3. 若已安装，检查官方支持的 SDK/App Server 能力与版本；禁止读取、输出或上传 token、Cookie、密钥。
4. 确认用户实际使用的是 ChatGPT 网页 Codex、桌面 Codex 还是 Codex Cloud；不可混为一谈。
5. 对照 Agents API 与 SDK/App Server，列出自动派发和回传所需组件、成本、权限、维护负担。
6. 设计最小 PoC：派发任务、接收 ACK、结构化结果、ChatGPT 侧读取结果、同一 session/thread follow-up（若执行端支持）。
7. 明确普通 ChatGPT 对话如何调用该桥；若需要自定义 MCP/Connector，说明安装/授权入口和账号可用性。
8. 未获 API 预算批准前，不调用付费 API、不创建云资源、不部署常驻服务。
9. 产出 docs/CODEX_CHATGPT_BRIDGE_DECISION.md，比较方案、成本、限制、安全和推荐决策。
10. 不改 RAG 业务代码，不改检索/生成架构，不提交或推送；先报告结论等待用户批准。

## 5. 安全与项目约束

- 禁止把 API key、GitHub PAT、SSH 私钥、Cookie、refresh token 写进仓库、Issue、日志或报告。
- 只使用环境变量/系统凭据存储；报告只写变量名。
- 默认只读；创建云资源、付费 API、写远程仓库、部署服务或开放网络入口前必须取得用户明确批准。
- 自动任务限制仓库、分支、文件范围、网络权限、运行时间和预算。
- 代码修改使用独立分支和 PR；不得直接 push main，不得 force push。
- 遵守最小必要改动原则：非致命且不影响运行、可信度、简历展示和面试解释的问题，记录为技术债，不为了优化而优化。

## 6. 验收标准

- 明确选定一种执行端（Agents API 或本地 App Server/SDK）。
- 明确普通 ChatGPT 侧如何发起调用；做不到必须直说。
- 完成不含秘密信息的端到端 PoC，或明确列出阻塞。
- 有 ACK、任务状态、结构化结果和审计记录。
- 成本、权限、维护责任和失败恢复方案明确。
- 用户批准前不发生付费调用或远程部署。
# P2-003 DeepSeek 真实生成烟测实施报告

日期 2026-11-23。P2-003 **RESOLVED**，已通过现有 DeepSeek 配置执行三题真实生成烟测。本机 Ollama 仍未验证，保留 [原 Ollama 诊断](evaluation/results/p2-smoke.json)。

## 原有配置与改动

- 现有 DeepSeek 客户端使用 requests 调用 OpenAI-compatible Chat Completions。项目从环境变量优先读取 DEEPSEEK_API_KEY、DEEPSEEK_API_URL、DEEPSEEK_MODEL_NAME，缺失时使用 dotenv 及代码默认值。烟测验证已有凭据，采用默认官方 base URL https://api.deepseek.com 和 deepseek-flash。没有 .env.example，example.env 未声明这三项。实际请求路径为 /chat/completions。模型及端点与 [DeepSeek 官方文档](https://api-docs.deepseek.com/) 一致。
- 现有云端函数超时为 180 秒，将 HTTP 错误转换为文本，正常生产问答也没有把 DeepSeek 纳入可选模型。原烟测仅探测 Ollama。现有 invalid_json、invalid_schema、generation_error 三类保持原义。
- [config.py](config.py) 增加烟测进程可显式启用的跳过后端探测开关；[core/generator.py](core/generator.py) 支持烟测限定单轮检索；[core/llm_client.py](core/llm_client.py) 支持在已有 DeepSeek 请求构造上注入受限传输并获取 HTTP 状态。正常调用时沿用原路径。
- 新增 [evaluation/deepseek_smoke.py](evaluation/deepseek_smoke.py)、[tests/test_deepseek_smoke.py](tests/test_deepseek_smoke.py)、[真实结果](evaluation/results/p2-deepseek-smoke.json)和本报告，更新 [开发日志](DEVELOPMENT_LOG.md)。未改原留出题、真实 PDF、.env 或生产默认检索策略。原有 Git 改动未清理、回退或暂存。

## 运行方式与安全

使用合成语料，保留生产单轮混合召回、现有 Embedding 和 CrossEncoder、提示构造及程序引用校验。烟测设置单轮、关闭联网，避免查询改写消耗额外请求；没有向模型提交标准答案或人工补证据。使用本机已缓存权重。专用传输仅接受官方 HTTPS 路径，关闭重试、重定向和代理继承，连接/读取超时 10/60 秒，顺序执行，每题一次，总上限三次。禁用模型思考，最大输出 512 tokens。模型生成命令只执行一次，结果独占创建，禁止覆盖重跑。

~~~powershell
& .\.venv\Scripts\python.exe -B -X utf8 -m evaluation.deepseek_smoke --embedding $mini --cross-encoder $cross
~~~

这里的变量指向 P2 使用的本机缓存快照。烟测退出码 0。本次只发送了三次授权生成请求，三次 HTTP 200，无额外后端请求。结果保存候选 ID、HTTP 状态、分类和脱敏后的对外交付答案及引用，未保存完整原始响应、请求头或凭据。

## 逐题真实结果

| 题号 | 检索 | HTTP / JSON / Schema | 事实与引用核对 | 检索 / 生成 / 端到端 |
| --- | --- | --- | --- | --- |
| q01 | 成功，5 个候选 | 200 / 通过 / 通过 | AX-17 额定压力 210 bar，由 atlas-a.pdf 第 1 页逐字证据支持 | 2132.63 / 1387.29 / 3519.92 ms |
| q09 | 成功，5 个候选 | 200 / 通过 / 通过 | 210 bar 和 230 bar 分别由 atlas-a.pdf 第 1、2 页支持，两项都引用 | 4058.57 / 1230.93 / 5289.50 ms |
| q11 | 成功，5 个候选 | 200 / 通过 / 通过 | 返回 refused，交付文本明确证据不足，无编造的直径，无无关引用。归一化前拒答文本未保存，无法复核该字段 | 2085.72 / 1085.76 / 3171.48 ms |

三个已提交引用 ID 都在各自请求实际候选中，在规范语料存在且引文与原文相符。人工逐项核对支持关系，q01 一项、q09 两项事实均受引用支持。q11 无引用，拒答是单独结果。所有实际候选与返回引用 ID、HTTP 结果、耗时和错误分类均保存在 [结果 JSON](evaluation/results/p2-deepseek-smoke.json)。

| 指标 | 实测 |
| --- | --- |
| 请求次数及成功生成 | 3 次，3 次 HTTP 200 且返回可读完成文本 |
| JSON 解析成功 / Schema 合规 | 3/3、3/3 |
| JSON 协议失败 | 0/3 |
| 引用 ID 有效 / 引用定位准确 | 3/3、3/3 |
| 可回答题引用完整 | 人工核对 2/2 |
| 无答案拒答 | q11 明确拒答，1/1 |
| 端到端耗时 | 三题 p50 3519.92 ms、p95 5112.54 ms，线性插值，不含模型加载与入库 |
| API 失败原因 | 无失败，三题错误分类均为空 |
| 未能测量 | 归一化前拒答文本、总体准确率或具有统计意义的延迟分位数、实际账单金额 |

## 回归与后续

使用项目 Python 3.10.11、pytest 9.2.0 和 P0 离线启动器。启动器禁用 dotenv 并拦截 Requests HTTP，回归不会增加真实 API 调用。

~~~powershell
& .\.venv\Scripts\python.exe -B -X utf8 .\.venv\p0-test\run_p0.py -vv --tb=short --junitxml=".venv\p2-test\deepseek-junit.xml"
git diff --check
~~~

完整 pytest **49 项通过，0 项失败或跳过，12.62 秒**。覆盖已有生成器、评测与引用回归，以及新增的发出前记账、每题一次上限、拒绝非官方端点和脱敏测试。Git 差异检查通过。另在进程内核对实际配置凭据是否进入 Git 差异、新增文件和结果，并检查结果中的凭据样式，仅打印布尔结论。

下一阶段在另行批准的预算下扩大真实模型样本与人工复核。当前三题足以验证接入和协议链路。

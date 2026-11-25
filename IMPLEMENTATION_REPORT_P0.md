# P0 基础链路修复实施报告

日期 2026-11-23。依据 [项目审计](PROJECT_AUDIT.md) 实施。开始开发前用 `git status --short` 记录工作树。已有改动涉及 config、入口、核心模块及 requirements，另有未跟踪的 LLM 客户端、事实功能、实验脚本和审计报告。本次以这些本地文件为基础做定向修改，未提交、暂存或回退已有改动。

## 根因与实施

| 任务 | 根因 | 关键改动 |
| --- | --- | --- |
| 文档解析 | PDF 返回页列表，其他格式返回字符串，上传却统一按页解包；API 的临时文件名被记录为来源 | 统一产出 `DocumentPart(location, text, page)`，切块继承定位。PDF 保留 1 起始页码，DOCX 按段落，Excel 按工作表，PPTX 按幻灯片，TXT/MD 使用全文定位。元数据记录原始逻辑文件名。Python 3.10 的 multipart spool 缺少 ZIP 读取所需的 IO 方法，Office 上传在此环境使用有大小上限的内存兼容路径 |
| 索引一致性 | 上传首先清空全局索引，分别构建 FAISS、BM25，稀疏索引还被重复构建；问答依次读取两个可变单例 | 抽取共享入库函数，整批解析、编码和两套索引构建成功后才持锁发布。空白、损坏文件或构建异常保留旧库，批次内任一文件失败即保留旧批次。成功上传沿用替换语义，重复上传不会叠加。读取方持锁捕获两套索引，再释放锁，用同一快照完成整次问答和多轮检索 |
| 测试和依赖 | 直接使用 pdfplumber 却没有声明；无密钥测试仍从 generator 导入已移动的函数；Gradio 5.2.2 无法从包索引解析 | 声明 pdfplumber，修正无密钥测试和 HTTP mock 到 llm_client。使用本机已验证可用的 Gradio 6.29.1，Pydantic 上限允许兼容的 2.x 版本，开发依赖显式声明 httpx。开发依赖解析 dry-run 成功 |
| 上传与日志安全 | API 整文件读取并另写临时文件，异常时可能泄漏临时文件；检索和上游故障日志记录正文或原始异常 | FastAPI 直接使用 multipart 流，并在 finally 关闭。Gradio 启动和入库服务分别应用文件大小检查。入库限制单文件 25 MiB，按扩展名白名单和实际解析结果拒绝无效文件。API 分别返回 413、415、422，内部错误返回 500。查询、片段和改写输出从检索日志中移除，上游故障只记录错误类别 |

## 修改文件

- 入库与定位：[document_loader.py](core/document_loader.py)、[text_splitter.py](core/text_splitter.py)、[knowledge_base.py](core/knowledge_base.py)（新增）。
- 索引和问答：[vector_store.py](core/vector_store.py)、[bm25_index.py](core/bm25_index.py)、[retriever.py](core/retriever.py)、[generator.py](core/generator.py)、[reranker.py](core/reranker.py)。
- 入口和网络日志：[rag_demo.py](rag_demo.py)、[api_router.py](api_router.py)、[llm_client.py](core/llm_client.py)、[web_search.py](features/web_search.py)。
- 依赖：[requirements.txt](requirements.txt)、[requirements-dev.txt](requirements-dev.txt)。
- 测试：[test_document_loader.py](tests/test_document_loader.py)、[test_no_key_fallback.py](tests/test_no_key_fallback.py)、[test_retrieval.py](tests/test_retrieval.py)、[test_ingestion.py](tests/test_ingestion.py)（新增）。

## 实际验证

在仓库根目录用项目 `.venv\Scripts\python.exe` 执行。pytest 9.2.0 和 pytest-cov 7.1.0 安装到 `.venv\p0-test\deps`，测试启动器及生成文件也位于该 D 盘目录。启动器禁用 pytest 插件自动加载和缓存，屏蔽 dotenv、真实凭据和 requests HTTP 请求，保留 Windows 事件循环的本地套接字。最初关闭全部 socket connect 使 ASGI 测试无法启动，修正测试隔离方式后重新运行。

| 检查 | 实际命令（PowerShell） | 结果 |
| --- | --- | --- |
| 解析与上传 | `& $py -B $harness tests/test_document_loader.py tests/test_ingestion.py -k 'document_loader or upload_to_located'` | 8 项通过 |
| 索引回滚、重复上传和并发读写 | `& $py -B $harness tests/test_ingestion.py -k 'retains or repeated or failed_second or concurrent'` | 7 项通过 |
| 缺密钥与日志 | `& $py -B $harness tests/test_no_key_fallback.py` | 2 项通过 |
| 文件拒绝、流关闭、Gradio 回调及日志 | `& $py -B $harness tests/test_ingestion.py tests/test_no_key_fallback.py -k 'oversized or closes or gradio or log_credentials'` | 4 项通过 |
| 完整本地测试 | `& $py -B $harness -p pytest_cov.plugin --cov=core --cov=config --cov-report=term-missing` | 28 项通过，无跳过，65.10 秒，core/config 行覆盖率 63% |
| 依赖和差异 | `& $py -B -m pip --isolated --disable-pip-version-check install --dry-run --no-cache-dir --retries 0 --timeout 8 -r ../requirements-dev.txt` 与 `git diff --check` | 退出码均为 0，依赖验证基于现有虚拟环境 |

其中 `$py` 为项目虚拟环境解释器，`$harness` 为 `.venv\p0-test\run_p0.py`，运行前设置 `PYTHONPATH=.venv\p0-test\deps` 和 D 盘 TEMP/TMP 等缓存路径。

- **单元测试**覆盖解析、配置、缺密钥、日志和混合检索逻辑。**集成测试**用合成文件、实际 ASGI 请求、真实解析器、FAISS 和 BM25，以及确定性的测试 embedding，验证六种文件从上传到定位块。另直接调用 Gradio 上传回调与 FastAPI 异常路径。**真实模型端到端测试**本阶段未执行，未下载模型、调用付费接口或读入项目原始 PDF。
- **FAISS 原生模块**。前次审计环境在导入 FAISS 扩展时遇到 Windows `0xc0000008`。本阶段在批准的执行环境用项目解释器单独导入 FAISS 1.15.1，创建 `IndexFlatL2(2)` 并写入一条向量，结果 `ntotal=1`。集成测试使用同一真实模块。先前异常的具体系统原因未确认，本轮验证环境中未复现。

## 未解决的问题与下一阶段

- 索引快照在单进程内生效。多 worker、跨入口进程共享、持久化和增量合并留待后续设计。并发上传按完成发布顺序生效。
- FastAPI 的每文件检查发生在 multipart 解析后。代理层总请求限额、复杂文档的解压及页数限制、身份鉴权仍待实施。Gradio 框架管理自己的上传缓存。
- API 的回答引用仍依赖模型文本。下一阶段优先建立证据 ID、结构化引用、逐字证据校验，以及合成 PDF 到回答的完整回归，再开始人工标注和检索消融。旧版 XLS 解析入口保留，本轮合成工作表测试使用 XLSX。
- 尚未运行全新虚拟环境安装、GitHub Actions、浏览器端实测或真实模型问答。

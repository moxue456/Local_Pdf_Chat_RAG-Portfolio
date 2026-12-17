---
type: architecture
title: Architecture Overview
description: 冻结版本的入库与问答调用链
tags: [architecture, data-flow]
---

# 系统架构

适用冻结提交 `2287922ff7b4c57d7b17a38f1e2db91d5cc8db31`。

```mermaid
flowchart LR
    UI["Gradio"] --> Upload["文档上传"]
    API["FastAPI"] --> Upload
    Upload --> Parse["文档解析 · PDF 用 pdfplumber"]
    Parse --> Split["切分并保留页码或位置"]
    Split --> Build["同批构建 · 向量化与分词"]
    Build --> Store["进程内双索引快照 · FAISS 与 BM25"]
    UI --> Retrieve["递归检索 · Hybrid"]
    API --> Retrieve
    Store --> Retrieve
    Retrieve --> Rank["可配置重排"]
    Rank --> Context["组装候选证据"]
    Context --> LLM["LLM 生成结构化回答"]
    LLM --> Check["引用 ID 与引文校验"]
    Check --> Answer["答案、引用或拒答"]
    Retrieve -->|没有候选证据| Answer
```

## 入库与索引

Gradio 的 `process_multiple_files` 接收一批文件，FastAPI 的 `POST /api/upload` 接收单文件。两者调用 `ingest_documents`，由 `extract_text` 和 `split_text` 保留结构位置，随后向量化并构建 FAISS 与 BM25。构建成功后在同一锁内发布两个索引，查询通过 `index_snapshot` 成对读取。每次成功入库替换当前知识库，同一进程内失败的上传保留旧快照。独立运行的两个入口不共享内存。[Gradio](../../rag_demo.py) · [FastAPI](../../api_router.py) · [入库](../../core/knowledge_base.py)

## 问答与来源

Gradio 调用生成器的问答包装，FastAPI 的 `POST /api/ask` 调用 `query_answer_result`。生成器获取双索引快照，递归检索对每轮检索结果执行 Hybrid 融合和配置的重排。候选转换为 Evidence 后交给 LLM。验证器检查候选允许的 ID 与逐字引文，最终返回回答、通过校验的引用和检查状态。外部网页搜索是选择开启的分支，网页证据用 URL 等信息定位。RRF 属于消融路径，独立语义事实比较器未接入该调用链。[检索](../../core/retriever.py) · [生成](../../core/generator.py) · [证据](../../core/evidence.py) · [消融](../../evaluation/ablation.py)

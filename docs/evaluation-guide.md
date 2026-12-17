# 评测与复现

评测冻结版本为 `2287922ff7b4c57d7b17a38f1e2db91d5cc8db31`。[完整报告及环境、模型 revision 和数据 SHA-256](../FINAL_EVALUATION_REPORT.md)

## 评测数据与指标

- 初版留出集 18 题（14 题可回答）；扩充留出集 42 题（34 题可回答），覆盖单文档、多文档、跨页、改写、冲突及无答案。独立开发集 8 题（7 题可回答），留出集在检索前固定。
- Recall@5 是前五取回的相关证据占该题全部标注证据的比例。MRR@5 是第一个命中名次的倒数，前五无命中则为 0。二值 nDCG@5 衡量多个相关块的排序，按理想排序归一化。三项对可回答题做宏平均，执行错误按无命中。
- p50/p95 是单轮检索观测分位数，覆盖全部题，排除模型加载、预热、入库和生成。原 18 题每题三次取中位数，扩充集每题每方案一次。

固定 400 字符块、40 字符重叠、候选上限 10、Hybrid 权重 0.7、RRF 常量 60、CPU 四线程和同一模型快照。Dense 使用 all-MiniLM-L6-v2，CrossEncoder 使用 bge-reranker-v2-m3。比较 BM25、Dense、Hybrid、RRF 和 RRF 加重排，消融未调整主应用配置。

| 方案 | Recall@5 | MRR@5 | nDCG@5 | CPU p50（ms） | CPU p95（ms） |
| --- | ---: | ---: | ---: | ---: | ---: |
| BM25 | 0.8382 | 0.5564 | 0.6269 | 0.56 | 0.77 |
| Dense | 0.7794 | 0.5475 | 0.5771 | 13.08 | 17.20 |
| Hybrid | 0.8235 | 0.5809 | 0.6240 | 12.89 | 16.75 |
| RRF | 0.8235 | 0.5441 | 0.6151 | 12.80 | 15.21 |
| RRF + CrossEncoder | 0.9118 | 0.9118 | 0.8923 | 2398.53 | 3901.04 |

RRF 加重排将 q06、q07、q32 的目标证据提升进前五。q20 需匹配序列号范围，q24、q25 涉及手册与通告冲突，q26 需跨手册与库存取证。这四题仍有目标块未进入 RRF 前十。BM25 在同义改写题 q06 返回空列表。CrossEncoder 带来 8.82 个百分点的 Recall@5 收益，同时使 CPU p95 达到 3.90 秒。小型合成库的观测范围有限。

[冻结题集](../evaluation/final_review_20261216/holdout-v2.jsonl) · [逐题结果](../evaluation/final_review_20261216/replay42/) · [独立复算结果](../evaluation/final_review_20261216/independent_review.json)

## 复算与复跑

复算读取已保存的 JSONL 和标签，并生成 `independent_review.json`。下方命令将输出写入副本，原始证据文件可原样保留。下例从包含评测证据的 Portfolio 工作目录运行 PowerShell。

```powershell
$review = Join-Path (Get-Location) ('review-' + [guid]::NewGuid().ToString('N'))
Copy-Item evaluation/final_review_20261216 $review -Recurse
git archive -o "$review/frozen.zip" 2287922ff7b4c57d7b17a38f1e2db91d5cc8db31
Expand-Archive "$review/frozen.zip" "$review/snapshot"
python -B -X utf8 "$review/verify_scores.py" $review
```

复跑使用真实本地模型，从 `snapshot` 目录运行。先安装依赖，再将两个路径替换为 [报告](../FINAL_EVALUATION_REPORT.md) 指定 revision 的本地快照。新输出目录应为空或尚未创建。命令不调用生成模型。

```powershell
Push-Location "$review/snapshot"
$env:HF_HUB_OFFLINE = '1'
$env:PYTHON_DOTENV_DISABLED = '1'
$env:RAG_SKIP_BACKEND_PROBE = '1'
$env:PYTHONPATH = (Get-Location).Path
$embedding = 'D:\models\all-MiniLM-L6-v2-snapshot'
$crossEncoder = 'D:\models\bge-reranker-v2-m3-snapshot'
python -B -X utf8 -m evaluation.ablation --embedding $embedding --cross-encoder $crossEncoder --output ../new-replay18 --repetitions 3
python -B -X utf8 ../expanded.py ../holdout-v2.jsonl --embedding $embedding --cross-encoder $crossEncoder --output ../new-replay42 --repetitions 1
Pop-Location
```

生成质量只有 [P2-003 三题历史烟测](../IMPLEMENTATION_REPORT_P2_003.md)。42 题实验真实生成请求为零。

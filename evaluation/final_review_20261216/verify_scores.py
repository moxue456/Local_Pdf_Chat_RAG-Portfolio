
import json, math, statistics, sys, hashlib, collections
from pathlib import Path
d=Path(sys.argv[1]); s=d/'snapshot'
def load(p):
    return json.loads(p.read_text(encoding='utf8'))
def lines(p):
    return [json.loads(x) for x in p.read_text(encoding='utf8').splitlines()]
def percentile(values,q):
    values=sorted(values);a=(len(values)-1)*q; i=int(a)
    return values[i]+(values[min(i+1,len(values)-1)]-values[i])*(a-i)
def score(folder,gold):
    result={}
    for path in folder.glob('test_*.jsonl'):
        rows=lines(path)
        assert len(rows)==len(gold) and {r['query_id'] for r in rows}=={r['query_id'] for r in gold}
        gold_map={r['query_id']:r for r in gold}
        metrics=[]; misses=[]; errors={}
        for row in rows:
            key=row['query_id']; target=set(gold_map[key]['relevant_evidence_ids'])
            retrieves=row['retrieval_status']=='ok'
            assert row.get('latency_ms',-1)>=0
            if not retrieves: errors[key]=row['failure']
            if not target: continue
            ids=[c['evidence_id'] for c in row['candidate_evidence'][:5]] if retrieves else []
            ranks=[ids.index(t)+1 for t in target if t in ids]
            rc=len(ranks)/len(target)
            mrr=1/min(ranks) if ranks else 0
            ndcg=sum(1/math.log2(r+1) for r in ranks)/sum(1/math.log2(i+2) for i in range(min(5,len(target))))
            missing=sorted(target-set(ids))
            assert missing==row['missing_top_5']
            if missing:misses.append(key)
            metrics.append([rc,mrr,ndcg])
        stats=[statistics.mean(x) for x in zip(*metrics)]
        duration=[r['latency_ms'] for r in rows]
        stats.extend([percentile(duration,q) for q in (.50,.95)])
        method=path.stem[5:]
        existing=load(folder/'summary.json')['held_out'][method]
        keys=['recall_at_k','mrr_at_k','ndcg_at_k','latency_p50_ms','latency_p95_ms']
        assert all(math.isclose(existing[k],x,abs_tol=1e-12) for k,x in zip(keys,stats))
        assert errors==existing['retrieval_errors']
        result[method]={'metrics':stats,'misses':misses,'errors':errors}
    assert set(result)=={'bm25','dense','hybrid','rrf','rrf_cross_encoder'}
    return result
old=lines(s/'evaluation/dataset.jsonl')
new=lines(d/'holdout-v2.jsonl')
suites={'history':(s/'evaluation/results/p2-cpu',old),
        'replay18':(d/'replay18',old),'replay42':(d/'replay42',new)}
summary={}
for name,(folder,gold) in suites.items():
    if (folder/'summary.json').exists():
        summary[name]=score(folder,gold)
        summary[name+'_config']=load(folder/'summary.json')['configuration']
summary['datasets']={n:{'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
     'n':len(lines(path)),'types':dict(collections.Counter(r['query_type'] for r in lines(path))),
     'answerable':sum(r['answerable'] for r in lines(path))}
     for n,path in [('v1',s/'evaluation/dataset.jsonl'),('v2',d/'holdout-v2.jsonl'),('dev',s/'evaluation/development.jsonl')]}
(d/'independent_review.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
print(json.dumps({k:v for k,v in summary.items() if not k.endswith('_config')},ensure_ascii=False))


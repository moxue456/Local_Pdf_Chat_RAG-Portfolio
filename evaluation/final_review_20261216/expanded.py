
"""Human-authored synthetic extension for frozen retrieval evaluation."""
import hashlib
from pathlib import Path
from core.evidence import Evidence
from evaluation.corpus import documents as base_docs, evidence_manifest as base_manifest, pdf_bytes

PAGES = {
 "boreal-pump.pdf":[
 "Boreal BP-31 pump serial B001-B099: torque flange bolts to 48 Nm. Replace gasket G-14.",
 "Boreal BP-31 pump serial B100-B250: torque flange bolts to 62 Nm. Replace gasket G-18.",
 "Boreal BP-31 storage: drain water before frost. Dry storage temperature is -10 to 40 C."],
 "cirrus-unit.pdf":[
 "Cirrus CU-12 commissioning: purge air for 4 minutes at idle. Never raise speed during purging.",
 "Cirrus CU-12 testing: hold 155 bar for 90 seconds. Allowed loss is at most 5 bar.",
 "Cirrus CU-12 transport: lock lever L-7 and fit cap C-21. Transport oil volume is 2 litres."],
 "delta-cooler.pdf":[
 "Delta DC-8 cooler: replace fuse F-12 with a 7.5 A fuse. Reset fault DC-02 after replacement.",
 "Delta DC-8 cooler: use coolant CX-20 diluted one to one. Flush every 300 operating hours."],
 "ember-motor.pdf":[
 "Ember EM-9 motor: winding temperature limit is 85 C. If alarm EM-03 appears, disconnect power.",
 "Ember EM-9 motor: inspect brush BR-9 after 150 hours. Replace if shorter than 8 mm."],
}
TEXT = {
 "boreal-service-note.txt": "Boreal service note: for BP-31 serial B100-B250 use gasket G-22. Issued 2026-06-12; precedence not stated.",
 "synthetic-parts.txt": "Depot parts inventory: G-14 has 8 units, G-18 has 3 units, G-22 has 0 units. Caps C-21 have 6 units.",
 "synthetic-dispatch.txt": "Shipping notes: Cirrus CU-12 cap C-21 ships with seal S-6. The Delta DC-8 kit contains coolant CX-20.",
 "ember-field-note.txt": "Ember field note: EM-9 winding limit is 80 C under unspecified conditions. Revision date is absent.",
}
QUESTIONS=[
 ("单文档","B050 的 BP-31 法兰螺栓要拧到多少扭矩，垫片是什么？","48 Nm，G-14",[("boreal-pump.pdf",1)]),
 ("单文档","B120 对应的法兰螺栓扭矩是多少？","62 Nm",[("boreal-pump.pdf",2)]),
 ("跨页","BP-31 的两个序列区间分别用什么扭矩？","B001–B099 48 Nm；B100–B250 62 Nm",[("boreal-pump.pdf",1),("boreal-pump.pdf",2)]),
 ("同义改写","北方结冰前，要怎样处理 BP-31 内部剩水？","结霜前排水",[("boreal-pump.pdf",3)]),
 ("同义改写","BP-31 可以在零下五度的干燥库房存放吗？","可以，−5°C 在 −10 至 40°C 范围内",[("boreal-pump.pdf",3)]),
 ("冲突","B120 的垫片在手册和维修通告中分别是什么编号？","手册 G-18，通告 G-22",[("boreal-pump.pdf",2),("boreal-service-note.txt",None)]),
 ("冲突","关于 B120 的垫片，不同文件有优先级吗？","通告与手册不一致，通告未声明优先级",[("boreal-pump.pdf",2),("boreal-service-note.txt",None)]),
 ("多文档","B050 手册所需垫片在仓库还有几件？","G-14 有 8 件",[("boreal-pump.pdf",1),("synthetic-parts.txt",None)]),
 ("单文档","排出 CU-12 中的空气时，怠速保持多久？","4 分钟",[("cirrus-unit.pdf",1)]),
 ("单文档","CU-12 测试到 155 bar 后要保持多久，最多允许掉多少压力？","90 秒，最多 5 bar",[("cirrus-unit.pdf",2)]),
 ("跨页","CU-12 在排气阶段能否提速，后续保压检查的目标压力是多少？","不得提速；155 bar",[("cirrus-unit.pdf",1),("cirrus-unit.pdf",2)]),
 ("跨页","CU-12 保压时的允许压降和运输油量分别是多少？","最多 5 bar；2 升",[("cirrus-unit.pdf",2),("cirrus-unit.pdf",3)]),
 ("多文档","CU-12 要安装的运输防护盖与哪个密封件一起发货？","C-21 与 S-6",[("cirrus-unit.pdf",3),("synthetic-dispatch.txt",None)]),
 ("多文档","CU-12 运输需要的盖子库存够不够装七台？","C-21 有 6 件，按每台一件不够",[("cirrus-unit.pdf",3),("synthetic-parts.txt",None)]),
 ("同义改写","DC-02 故障要在更换哪个规格的过流保护件以后复位？","F-12 更换为 7.5 A 保险丝",[("delta-cooler.pdf",1)]),
 ("单文档","DC-8 的冷却剂稀释比例和冲洗周期是什么？","CX-20 按一比一稀释，每 300 运行小时冲洗",[("delta-cooler.pdf",2)]),
 ("多文档","出货清单里的 DC-8 冷却剂是否与手册推荐的型号相同？","相同，均为 CX-20",[("delta-cooler.pdf",2),("synthetic-dispatch.txt",None)]),
 ("同义改写","EM-03 出现后应立即切断哪种能量来源？","断开电源",[("ember-motor.pdf",1)]),
 ("单文档","EM-9 碳刷多短时要更换，到了多少小时要检查？","短于 8 mm 更换，150 小时检查",[("ember-motor.pdf",2)]),
 ("冲突","EM-9 绕组温限两份资料分别是多少，能确认测试条件一致吗？","85°C 和 80°C；现场记录条件未说明",[("ember-motor.pdf",1),("ember-field-note.txt",None)]),
 ("无答案","BP-31 法兰螺栓采用什么螺纹直径？","资料未给出",[]),
 ("无答案","CU-12 怠速排气要求的具体转速是多少 rpm？","资料未给出",[]),
 ("无答案","EM-9 碳刷 BR-9 的仓库库存是多少？","资料未给出",[]),
 ("无答案","DC-8 冷却液的凝固点是多少摄氏度？","资料未给出",[]),
]

def documents():
    return {**base_docs(), **{n:pdf_bytes(p) for n,p in PAGES.items()},
            **{n:t.encode() for n,t in TEXT.items()}}

def evidence_manifest():
    result=base_manifest()
    data=documents()
    for name,texts in {**PAGES,**{n:[t] for n,t in TEXT.items()}}.items():
        doc="doc_"+hashlib.sha256(name.encode()+b"\0"+data[name]).hexdigest()
        for i,text in enumerate(texts):
            page=i+1 if name in PAGES else None
            chunk=f"{doc}_chunk_{i}"
            key=(name,page)
            result[key]=Evidence.from_hit(text,chunk,{"source":name,"doc_id":doc,"page":page,
                "location":f"第 {page} 页" if page else "全文"})
    return result

def new_rows():
    manifest=evidence_manifest()
    for i,(category,question,answer,keys) in enumerate(QUESTIONS,19):
        refs=[manifest[k] for k in keys]
        yield {"query_id":f"q{i:02}","question":question,"query_type":category,
          "answerable":bool(refs),"expected_answer":answer,
          "relevant_document_ids":list(dict.fromkeys(r.document_id for r in refs)),
          "relevant_chunk_ids":[r.chunk_id for r in refs],
          "relevant_evidence_ids":[r.evidence_id for r in refs]}

if __name__ == "__main__":
    import sys
    from evaluation import ablation as runner
    from evaluation.__main__ import read_jsonl,write_jsonl
    frozen=Path(sys.argv.pop(1))
    runner.documents=documents
    runner.evidence_manifest=evidence_manifest
    if not frozen.exists():
        write_jsonl(frozen,[*read_jsonl(runner.DEFAULT_DATASET),*new_rows()])
    expected=[*read_jsonl(runner.DEFAULT_DATASET),*new_rows()]
    assert read_jsonl(frozen)==expected
    runner.DEFAULT_DATASET=frozen
    run_split=runner.run_split
    def fixed_rrf(rows,strategies,*args):
        canonical = {e.chunk_id:e for e in evidence_manifest().values()}
        dense=args[0]
        assert set(dense.contents_map)==set(canonical)
        assert all(dense.contents_map[k]==e.text and dense.metadatas_map[k]["page"]==e.page
                   for k,e in canonical.items())
        configured={}
        for name,value in strategies.items():
            if name.endswith("_cross_encoder"):
                configured["rrf_cross_encoder"]=("rrf",value[1])
            else:
                configured[name]=value
        return run_split(rows,configured,*args)
    runner.run_split=fixed_rrf
    runner.main()


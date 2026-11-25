
from features.fact_extractor import extract_facts

sources = [
    {
        "text": "2025年，甲型号挖掘机在低温环境下的启动成功率为90%。",
        "source": "维修报告A"
    },
    {
        "text": "甲型号挖掘机在低温环境下的启动成功率为70%。",
        "source": "维修报告B"
    }
]

facts = extract_facts(sources)

for index, fact in enumerate(facts, 1):
    print(f"\n第 {index} 条事实：")
    print(fact)


from features.fact_comparator import compare_facts


# 测试 1 的基础事实
fact1 = {
    "source_id": "S1",
    "subject": "甲型号挖掘机",
    "predicate": "启动成功率",
    "value": "90%",
    "conditions": {
        "时间": "2025年",
        "环境": "低温环境下",
        "统计对象": "同一批100台设备",
        "计算方法": "成功启动设备数/参与测试设备总数"
    },
    "evidence": "2025年，甲型号挖掘机在低温环境下，同一批100台设备的启动成功率为90%。"
}


# 测试 1：缺少时间条件
fact2 = {
    "source_id": "S2",
    "subject": "甲型号挖掘机",
    "predicate": "启动成功率",
    "value": "70%",
    "conditions": {
        "环境": "低温环境下",
        "统计对象": "同一批100台设备",
        "计算方法": "成功启动设备数/参与测试设备总数"
    },
    "evidence": "甲型号挖掘机在低温环境下，同一批100台设备的启动成功率为70%。"
}


# 测试 2：完全相同的事实
fact3 = {
    "source_id": "S3",
    "subject": "甲型号挖掘机",
    "predicate": "启动成功率",
    "value": "90%",
    "conditions": {
        "时间": "2025年",
        "环境": "低温环境下",
        "统计对象": "同一批100台设备",
        "计算方法": "成功启动设备数/参与测试设备总数"
    },
    "evidence": "2025年甲型号挖掘机低温环境下的启动成功率为90%。"
}


# 测试 3：相同条件下，数值不同
fact4 = {
    "source_id": "S4",
    "subject": "甲型号挖掘机",
    "predicate": "启动成功率",
    "value": "70%",
    "conditions": {
        "时间": "2025年",
        "环境": "低温环境下",
        "统计对象": "同一批100台设备",
        "计算方法": "成功启动设备数/参与测试设备总数"
    },
    "evidence": "2025年甲型号挖掘机在低温环境下，同一批100台设备的启动成功率为70%。"
}


# 测试 4：主体不同
fact5 = {
    "source_id": "S5",
    "subject": "乙型号挖掘机",
    "predicate": "启动成功率",
    "value": "70%",
    "conditions": {
        "时间": "2025年",
        "环境": "低温环境下"
    },
    "evidence": "2025年乙型号挖掘机低温环境下的启动成功率为70%。"
}


# 测试 5：数值表达方式不同，但实际含义相同
fact6 = {
    "source_id": "S6",
    "subject": "甲型号挖掘机",
    "predicate": "启动成功率",
    "value": "0.9（比例值）",
    "conditions": {
        "时间": "2025年",
        "环境": "低温环境下"
    },
    "evidence": "2025年甲型号挖掘机低温环境下的启动成功率为0.9（即90%）。"
}


# 测试 6：统计口径不同
fact7 = {
    "source_id": "S7",
    "subject": "甲型号挖掘机",
    "predicate": "启动成功率",
    "value": "70%",
    "conditions": {
        "时间": "2025年",
        "环境": "低温环境下",
        "统计口径": "成功启动次数/总启动次数"
    },
    "evidence": "2025年甲型号挖掘机低温环境下，按成功启动次数除以总启动次数计算，启动成功率为70%。"
}

fact8 = {
    "source_id": "S8",
    "subject": "甲型号挖掘机",
    "predicate": "启动成功率",
    "value": "90%",
    "conditions": {
        "时间": "2025年",
        "环境": "低温环境下",
        "统计口径": "成功启动设备数/参与测试设备总数"
    },
    "evidence": "2025年甲型号挖掘机低温环境下，按成功启动设备数除以参与测试设备总数计算，启动成功率为90%。"
}


# 测试案例及预期结果
test_cases = [
    ("缺少时间条件", fact1, fact2, "needs_more_info"),
    ("完全相同的事实", fact1, fact3, "no_conflict"),
    ("相同条件但数值不同", fact1, fact4, "conflict"),
    ("主体不同", fact1, fact5, "no_conflict"),
    ("数值表达方式不同", fact1, fact6, "no_conflict"),
    ("统计口径不同", fact8, fact7, "no_conflict")
]


for name, first, second, expected in test_cases:
    print(f"\n===== {name} =====")
    print(f"预期结果：{expected}")

    try:
        result = compare_facts(first, second)
        print(f"实际结果：{result}")

        actual = result.get("status")
        if actual == expected:
            print("测试判断：符合预期")
        else:
            print("测试判断：与预期不一致，需要分析")

    except Exception as e:
        print(f"测试执行失败：{type(e).__name__}: {e}")

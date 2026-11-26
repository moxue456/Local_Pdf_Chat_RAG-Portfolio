
import json



def build_comparison_prompt(fact1, fact2):
    """
    构建事实比较提示词，让大模型判断两条事实是否矛盾。
    """

    prompt = f"""
你是一个严谨的事实比较助手。

请比较下面两条从资料中提取的事实，判断它们之间的关系。

第一条事实：
{json.dumps(fact1, ensure_ascii=False, indent=2)}

第二条事实：
{json.dumps(fact2, ensure_ascii=False, indent=2)}

请严格遵守以下原则：

1. 只能依据输入事实中的字段和 evidence 原文进行判断。
2. 不得自行补充统计对象、样本数量、计算方法、时间范围等未提供的信息。
3. 必须区分已知信息、未知信息和推测，不得把推测写成已知事实。
4. 先判断主体、指标和统计范围是否相同或具有可比性。
5. 如果主体或指标不同，且两条事实可以同时成立，判断为 no_conflict。
6. 如果两条事实描述的是同一个可比较的事实，但数值或结论不一致，判断为 conflict。
7. 如果可能描述同一个事实，但缺少影响比较的重要条件，判断为 needs_more_info。
8. 不要要求所有事实都必须具备时间、地点等固定字段，应根据实际情况判断。
9. reason 只能解释输入中有依据的信息，不得引入输入中没有的事实。
10. supporting_evidence 必须引用输入事实中的 evidence 原文，逐字引用，不得改写或编造。
11. 每条 supporting_evidence 必须注明对应的 source_id。
12. 如果无法找到足够的原文证据支持判断，应谨慎选择 needs_more_info。

只返回合法 JSON，不要输出 Markdown 代码块或其他解释。

返回格式：
{{
    "status": "conflict 或 no_conflict 或 needs_more_info",
    "reason": "判断理由",
    "missing_conditions": [],
    "supporting_evidence": [
        {{
            "source_id": "来源编号",
            "quote": "从对应 evidence 中逐字引用的原文"
        }}
    ]
}}
"""
    return prompt



def compare_facts(fact1, fact2, model_choice="deepseek"):
    """
    调用大模型比较两条事实，并校验返回结果。
    """

    from core.llm_client import call_llm_simple

    # 1. 构建提示词
    prompt = build_comparison_prompt(fact1, fact2)

    # 2. 调用大模型
    raw_result = call_llm_simple(prompt, model_choice)

    if not isinstance(raw_result, str):
        raise ValueError("模型返回结果不是字符串")

    raw_result = raw_result.strip()
    if not raw_result:
        raise ValueError("模型返回了空内容，请检查 API 调用和模型响应。")

    # 3. 兼容 Markdown 代码块
    if raw_result.startswith("```"):
        raw_result = raw_result.split("\n", 1)[1]
        raw_result = raw_result.rsplit("```", 1)[0].strip()

    # 4. 解析 JSON
    try:
        result = json.loads(raw_result)
    except json.JSONDecodeError as e:
        raise ValueError(
            f"事实比较结果不是合法 JSON：{e}\n原始结果：{raw_result}"
        )

    # 5. 校验返回结构
    if not isinstance(result, dict):
        raise ValueError("事实比较结果必须是 JSON 对象")

    allowed_statuses = {
        "conflict",
        "no_conflict",
        "needs_more_info"
    }

    status = result.get("status")

    if not isinstance(status, str) or status not in allowed_statuses:
        raise ValueError(f"模型返回了不支持的状态：{status}")

    if not isinstance(result.get("reason"), str):
        raise ValueError("事实比较结果缺少有效的 reason")

    if not isinstance(result.get("missing_conditions"), list):
        raise ValueError("missing_conditions 必须是数组")

    # 6. 校验模型引用的证据
    supporting_evidence = result.get("supporting_evidence")

    if not isinstance(supporting_evidence, list):
        raise ValueError("supporting_evidence 必须是数组")

    # 建立来源编号与原文证据的对应关系
    source_evidence = {}
    for fact in (fact1, fact2):
        source_id = fact.get("source_id")
        original_text = fact.get("evidence")
        if isinstance(source_id, str) and isinstance(original_text, str):
            source_evidence.setdefault(source_id, []).append(original_text)

    for item in supporting_evidence:
        if not isinstance(item, dict):
            raise ValueError("证据项必须是 JSON 对象")

        source_id = item.get("source_id")
        quote = item.get("quote")

        if not isinstance(source_id, str) or source_id not in source_evidence:
            raise ValueError(f"证据引用了不存在的来源：{source_id}")

        if not isinstance(quote, str) or not quote.strip():
            raise ValueError("证据引用内容不能为空")

        if not any(quote in excerpt for excerpt in source_evidence[source_id]):
            raise ValueError(
                f"模型引用的内容不在原文中，来源：{source_id}，引用：{quote}"
            )

    return result

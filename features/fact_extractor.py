
import json


def build_fact_extraction_prompt(sources):
    """
    根据多个来源构建事实提取提示词。
    只负责提取事实，不负责判断是否冲突。
    """

    source_blocks = []

    for index, item in enumerate(sources, 1):
        source_id = f"S{index}"
        text = item.get("text", item.get("excerpt", ""))

        source_info = (
            item.get("title")
            or item.get("source")
            or item.get("url")
            or item.get("type")
            or "未知来源"
        )

        source_blocks.append(
            f"[{source_id}] 来源：{source_info}\n"
            f"原文：\n{text}"
        )

    source_text = "\n\n".join(source_blocks)

    prompt = f"""
你是一个严谨的信息抽取助手。

请从以下资料中提取具有明确含义的事实。

【提取要求】

1. 每条事实单独提取，不要把多个不同事实合并。
2. subject 表示事实描述的主体。
3. predicate 表示主体具有的属性、发生的行为或事件。
4. value 表示具体数值、状态或结论。
5. conditions 表示原文明确提到的相关条件。
   可以包含时间、地点、环境、对象范围、实验条件、
   统计口径等，但不要局限于这些类型。
6. 不要自行推测或补充原文没有的信息。
7. 如果某个字段无法从原文确定，填写 null。
8. evidence 必须是原文中真实存在的内容，
   尽量保留完整句子。
9. 每条事实必须保留对应的 source_id。
10. 本任务只提取事实，不判断事实之间是否矛盾。

【输出格式】

只输出合法 JSON，不要输出解释或 Markdown 代码块。

格式如下：

{{
  "facts": [
    {{
      "source_id": "S1",
      "subject": "事实主体",
      "predicate": "事实描述",
      "value": "事实取值",
      "conditions": {{
        "条件名称": "原文中的条件"
      }},
      "evidence": "原文证据"
    }}
  ]
}}

【资料】

{source_text}
"""

    return prompt


def extract_facts(sources, model_choice="deepseek"):
    """
    调用大模型提取事实，并对返回结果进行基本校验。
    """

    # 延迟导入 LLM 客户端，避免模块加载时引入不必要的依赖
    from core.llm_client import call_llm_simple

    # 1. 构建提示词
    prompt = build_fact_extraction_prompt(sources)

    # 2. 调用大模型
    raw_result = call_llm_simple(prompt, model_choice)

    # 3. 解析 JSON
    raw_result = raw_result.strip()

    # 兼容模型偶尔返回 Markdown 代码块的情况
    if raw_result.startswith("```"):
        raw_result = raw_result.split("\n", 1)[1]
        raw_result = raw_result.rsplit("```", 1)[0].strip()

    try:
        result = json.loads(raw_result)
    except json.JSONDecodeError as e:
        raise ValueError(
            f"模型返回的内容不是合法 JSON：{e}\n原始结果：{raw_result}"
        )

    # 4. 检查整体结构
    if not isinstance(result, dict):
        raise ValueError("模型返回结果必须是 JSON 对象")

    facts = result.get("facts")

    if not isinstance(facts, list):
        raise ValueError("模型返回结果中缺少有效的 facts 数组")

    # 5. 建立来源映射，用于校验证据
    source_map = {
        f"S{i}": item.get("text", item.get("excerpt", ""))
        for i, item in enumerate(sources, 1)
    }

    # 6. 逐条校验事实
    required_fields = [
        "source_id",
        "subject",
        "predicate",
        "value",
        "conditions",
        "evidence"
    ]

    for index, fact in enumerate(facts):
        if not isinstance(fact, dict):
            raise ValueError(f"第 {index + 1} 条事实不是对象")

        for field in required_fields:
            if field not in fact:
                raise ValueError(
                    f"第 {index + 1} 条事实缺少字段：{field}"
                )

        source_id = fact["source_id"]

        if source_id not in source_map:
            raise ValueError(
                f"第 {index + 1} 条事实引用了不存在的来源：{source_id}"
            )

        if not isinstance(fact["conditions"], dict):
            raise ValueError(
                f"第 {index + 1} 条事实的 conditions 必须是对象"
            )

        evidence = fact["evidence"]

        if not isinstance(evidence, str) or not evidence.strip():
            raise ValueError(
                f"第 {index + 1} 条事实缺少有效原文证据"
            )

        if evidence not in source_map[source_id]:
            raise ValueError(
                f"第 {index + 1} 条事实的 evidence "
                f"无法在原始来源中找到：{evidence}"
            )

    return facts

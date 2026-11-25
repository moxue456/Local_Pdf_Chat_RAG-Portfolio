
import json
import logging
import requests

from config import (
    SILICONFLOW_API_KEY,
    SILICONFLOW_API_URL,
    SILICONFLOW_MODEL_NAME,
    OLLAMA_MODEL_NAME,
    MAGICK_API_KEY,
    MAGICK_API_URL,
    MAGICK_MODEL_NAME
)
from utils.network import get_session
from config import (
    SILICONFLOW_API_KEY,
    SILICONFLOW_API_URL,
    SILICONFLOW_MODEL_NAME,
    OLLAMA_MODEL_NAME,
    MAGICK_API_KEY,
    MAGICK_API_URL,
    MAGICK_MODEL_NAME,
    DEEPSEEK_API_KEY,
    DEEPSEEK_API_URL,
    DEEPSEEK_MODEL_NAME
)


def _normalize_chat_completions_url(api_url):
    """兼容用户填写 base URL 或完整 chat completions URL。"""
    if not api_url:
        return ""
    url = api_url.strip().rstrip("/")
    if url.endswith("/chat/completions"):
        return url
    return f"{url}/chat/completions"


def _extract_openai_compatible_content(result):
    """从 OpenAI-compatible 响应中提取回答文本和推理内容。"""
    if "choices" not in result or not result["choices"]:
        return "API返回结果格式异常"

    message = result["choices"][0].get("message", {})
    content = message.get("content", "")
    reasoning = message.get("reasoning_content", "")

    if isinstance(content, list):
        content = "".join(
            item.get("text", "") if isinstance(item, dict) else str(item)
            for item in content
        )

    logging.warning(
        "API响应诊断：finish_reason=%r, content长度=%d, reasoning长度=%d",
        result["choices"][0].get("finish_reason"),
        len(content) if isinstance(content, str) else -1,
        len(reasoning) if isinstance(reasoning, str) else -1
    )

    if reasoning:
        return f"{content}<think>{reasoning}</think>"
    return content


def _call_openai_compatible_api(
    provider_name,
    api_key,
    api_url,
    model_name,
    prompt,
    temperature=0.7,
    max_tokens=1024,
    extra_payload=None,
    *, transport=None,
):
    """调用 OpenAI-compatible Chat Completions API 获取回答。"""
    if not api_key:
        logging.error(f"未设置 {provider_name} API Key")
        return f"错误：未配置 {provider_name} API Key。"
    if not api_url:
        logging.error(f"未设置 {provider_name} API URL")
        return f"错误：未配置 {provider_name} API URL。"

    chat_url = _normalize_chat_completions_url(api_url)
    def send(post):
        payload = {
            "model": model_name,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "max_tokens": max_tokens,
            "temperature": temperature
        }
        if extra_payload:
            payload.update(extra_payload)

        headers = {
            "Authorization": f"Bearer {api_key.strip()}",
            "Content-Type": "application/json; charset=utf-8"
        }
        json_payload = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        return post(chat_url, data=json_payload, headers=headers, timeout=180)

    if transport is not None:
        return send(transport)

    try:
        response = send(requests.post)
        response.raise_for_status()
        result = response.json()
        return _extract_openai_compatible_content(result)

    except requests.exceptions.HTTPError as e:
        logging.error("调用 %s API 失败 (%s)", provider_name, type(e).__name__)
        return (
            f"调用{provider_name} API时出错。"
            f"请检查 API Key、API URL 和模型名称 {model_name} 是否可用。"
        )
    except requests.exceptions.RequestException as e:
        logging.error("调用 %s API 失败 (%s)", provider_name, type(e).__name__)
        return f"调用{provider_name} API时出错。"
    except Exception as e:
        logging.error("%s API 未知错误 (%s)", provider_name, type(e).__name__)
        return "API 请求处理失败。"


def call_siliconflow_api(prompt, temperature=0.7, max_tokens=1024):
    """调用 SiliconFlow 云端 API 获取回答"""
    return _call_openai_compatible_api(
        "SiliconFlow",
        SILICONFLOW_API_KEY,
        SILICONFLOW_API_URL,
        SILICONFLOW_MODEL_NAME,
        prompt,
        temperature,
        max_tokens,
        extra_payload={
            "top_p": 0.7,
            "top_k": 50,
            "frequency_penalty": 0.5,
            "n": 1,
            "response_format": {"type": "text"}
        }
    )


def call_magick_api(prompt, temperature=0.7, max_tokens=1024):
    """调用 Magick API 获取回答。"""
    return _call_openai_compatible_api(
        "Magick API",
        MAGICK_API_KEY,
        MAGICK_API_URL,
        MAGICK_MODEL_NAME,
        prompt,
        temperature,
        max_tokens
    )

def call_deepseek_api(prompt, temperature=0.7, max_tokens=1024, extra_payload=None, *, transport=None):
    """调用 DeepSeek 官方 API 获取回答。"""
    return _call_openai_compatible_api(
        "DeepSeek",
        DEEPSEEK_API_KEY,
        DEEPSEEK_API_URL,
        DEEPSEEK_MODEL_NAME,
        prompt,
        temperature,
        max_tokens,
        extra_payload=extra_payload, transport=transport,
    )


def call_cloud_api(prompt, model_choice="siliconflow",
                   temperature=0.7, max_tokens=1024,extra_payload=None):
    """统一调用云端 OpenAI-compatible 模型服务。"""
    if model_choice == "siliconflow":
        return call_siliconflow_api(prompt, temperature, max_tokens)
    if model_choice == "magick":
        return call_magick_api(prompt, temperature, max_tokens)
    if model_choice == "deepseek":
        return call_deepseek_api(prompt, temperature, max_tokens,extra_payload=extra_payload)

    raise ValueError(f"未知云端模型服务: {model_choice}")

def call_llm_simple(prompt, model_choice="siliconflow"):
    """简单的 LLM 调用（用于递归检索中的查询改写判断）"""
    if model_choice in ("siliconflow", "magick", "deepseek"):
        result = call_cloud_api(prompt, model_choice)
        result = result.strip() if isinstance(result, str) else result[0].strip()
        if "<think>" in result:
            before_think = result.split("<think>")[0]

            logging.warning(
                "think处理诊断：原始结果长度=%d, think前内容长度=%d, 是否以think开头=%s",
                len(result),
                len(before_think),
                result.startswith("<think>")
            )

            result = before_think.strip()
        return result

    elif model_choice == "ollama":
        response = get_session().post(
            "http://localhost:11434/api/generate",
            json={
                "model": OLLAMA_MODEL_NAME,
                "prompt": prompt,
                "stream": False
            },
            timeout=180
        )
        return response.json().get("response", "").strip()

    raise ValueError(f"未知模型选择: {model_choice}")

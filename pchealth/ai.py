"""
AI 智能分析模块 — 支持 Claude / OpenAI / DeepSeek
用户自行配置 API Key，将诊断结果发送给 LLM 获取深度分析和建议
"""

import json
import urllib.request
import urllib.error
from typing import Any, Dict, List, Optional

from pchealth.config import get_config


# =============================================
# 提供商配置
# =============================================
PROVIDERS = {
    "claude": {
        "name": "Anthropic Claude",
        "url": "https://api.anthropic.com/v1/messages",
        "header_key": "x-api-key",
        "header_prefix": "",
        "default_model": "claude-haiku-4-5-20251001",
        "body_builder": lambda model, system_prompt, user_msg: {
            "model": model,
            "max_tokens": 1024,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_msg}],
        },
        "response_parser": lambda data: data.get("content", [{}])[0].get("text", ""),
    },
    "openai": {
        "name": "OpenAI GPT",
        "url": "https://api.openai.com/v1/chat/completions",
        "header_key": "Authorization",
        "header_prefix": "Bearer ",
        "default_model": "gpt-4o-mini",
        "body_builder": lambda model, system_prompt, user_msg: {
            "model": model,
            "max_tokens": 1024,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_msg},
            ],
        },
        "response_parser": lambda data: data.get("choices", [{}])[0].get("message", {}).get("content", ""),
    },
    "deepseek": {
        "name": "DeepSeek",
        "url": "https://api.deepseek.com/v1/chat/completions",
        "header_key": "Authorization",
        "header_prefix": "Bearer ",
        "default_model": "deepseek-chat",
        "body_builder": lambda model, system_prompt, user_msg: {
            "model": model,
            "max_tokens": 1024,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_msg},
            ],
        },
        "response_parser": lambda data: data.get("choices", [{}])[0].get("message", {}).get("content", ""),
    },
}


def _build_diagnosis_prompt(results: List[Dict[str, Any]]) -> str:
    """将诊断结果格式化为 LLM 友好的提示词"""
    lines = ["以下是一台电脑的系统诊断结果，请帮我分析：\n"]
    for r in results:
        status = r.get("status", "unknown")
        name = r.get("display_name", r.get("name", "未知项目"))
        msg = r.get("message", "")
        details = r.get("details", {})

        status_label = {"good": "✅正常", "info": "ℹ️信息", "warn": "⚠️警告", "error": "🔴严重"}.get(status, status)
        lines.append(f"- [{status_label}] {name}: {msg}")

        # 展开关键 details
        if details:
            for k, v in details.items():
                if isinstance(v, (str, int, float)) and v:
                    lines.append(f"    {k}: {v}")

    lines.append("\n请用中文给出：")
    lines.append("1. 健康评分（0-100）和整体判断")
    lines.append("2. 需要立即处理的严重问题（按优先级排序）")
    lines.append("3. 潜在风险和预防建议")
    lines.append("4. 具体的修复操作步骤")
    return "\n".join(lines)


def analyze(
    results: List[Dict[str, Any]],
    provider: str = None,
    api_key: str = None,
    model: str = None,
) -> Dict[str, Any]:
    """
    使用 AI 分析诊断结果。

    Args:
        results: 诊断结果列表
        provider: LLM 提供商 (claude/openai/deepseek)，默认从 config 读取
        api_key: API Key，默认从 config 读取
        model: 模型名称，默认使用提供商默认模型

    Returns:
        {"success": bool, "analysis": str, "provider": str, "error": str}
    """
    cfg = get_config()
    ai_cfg = cfg.get("ai", {})

    if provider is None:
        provider = ai_cfg.get("provider", "claude")
    if api_key is None:
        api_key = ai_cfg.get("api_key", "")
    if model is None:
        model = ai_cfg.get("model", "")

    # 从环境变量回退
    if not api_key:
        env_map = {"claude": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY", "deepseek": "DEEPSEEK_API_KEY"}
        import os
        api_key = os.environ.get(env_map.get(provider, ""), "")

    if not api_key:
        return {
            "success": False,
            "analysis": "",
            "provider": provider,
            "error": "未配置 API Key。请在 settings.json 的 ai.api_key 字段中设置，"
                     "或设置环境变量 ANTHROPIC_API_KEY / OPENAI_API_KEY / DEEPSEEK_API_KEY",
        }

    if provider not in PROVIDERS:
        return {"success": False, "analysis": "", "provider": provider, "error": f"不支持的提供商: {provider}，可选: claude, openai, deepseek"}

    prov = PROVIDERS[provider]
    if not model:
        model = prov["default_model"]

    system_prompt = (
        "你是一位资深的电脑健康诊断专家。请根据系统扫描数据，"
        "用简体中文给出专业、具体、可操作的诊断分析和修复建议。"
        "保持简洁，重点突出最关键的问题。"
    )
    user_msg = _build_diagnosis_prompt(results)
    body = prov["body_builder"](model, system_prompt, user_msg)

    try:
        req = urllib.request.Request(
            prov["url"],
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                prov["header_key"]: prov["header_prefix"] + api_key,
                "User-Agent": "PCHealthAgent/1.0",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        analysis = prov["response_parser"](data)
        if not analysis:
            return {"success": False, "analysis": "", "provider": provider, "error": f"API 返回为空: {json.dumps(data, ensure_ascii=False)[:300]}"}

        return {"success": True, "analysis": analysis, "provider": provider, "model": model}

    except urllib.error.HTTPError as e:
        error_body = ""
        try:
            error_body = e.read().decode("utf-8")[:500]
        except Exception:
            pass
        return {"success": False, "analysis": "", "provider": provider, "error": f"HTTP {e.code}: {e.reason} — {error_body}"}
    except Exception as e:
        return {"success": False, "analysis": "", "provider": provider, "error": str(e)}

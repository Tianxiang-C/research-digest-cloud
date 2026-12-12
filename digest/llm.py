"""Minimal provider-agnostic text LLM transport for a private academic digest.

All four providers expose an OpenAI-compatible Chat Completions endpoint.
Provider credentials must only be read from environment variables.
"""
from __future__ import annotations

import logging
from typing import Callable, TypeVar

from .settings import env

LOG = logging.getLogger(__name__)
T = TypeVar("T")

# Deliberately do not expose arbitrary endpoint URLs through user YAML.
PROVIDERS = {
    "gemini": ("GEMINI_API_KEY", "https://generativelanguage.googleapis.com/v1beta/openai/"),
    "deepseek": ("DEEPSEEK_API_KEY", "https://api.deepseek.com"),
    "openrouter": ("OPENROUTER_API_KEY", "https://openrouter.ai/api/v1"),
    "openai": ("OPENAI_API_KEY", "https://api.openai.com/v1"),
}
DEFAULT_MODELS = {
    "gemini": "gemini-3.8-flash",
    "deepseek": "deepseek-flash",
    "openrouter": "openrouter/free",
    "openai": "gpt-4.1-mini",
}


def _targets(cfg: dict, sub: dict | None = None) -> list[tuple[str, str]]:
    opts = dict(cfg.get("settings", {}).get("ai") or {})
    opts.update((sub or {}).get("ai") or {})
    configured_provider = str(opts.get("provider") or "openai").lower().strip()
    primary = (env("AI_PROVIDER") or configured_provider).lower().strip()
    legacy_model = env("OPENAI_MODEL") if primary == "openai" else ""
    # Provider overrides must not accidentally carry a Gemini model ID into
    # DeepSeek, OpenRouter, or OpenAI.
    configured_model = str(opts.get("model") or "") if primary == configured_provider else ""
    model = env("AI_MODEL") or legacy_model or configured_model or DEFAULT_MODELS.get(primary, "")
    candidates = [(primary, model)]
    # Models may be retired or inaccessible on newly created API projects.
    # These alternatives use the SAME provider/key before trying a different
    # (possibly billed) provider. Opt-in explicitly in YAML.
    alternate_models = (opts.get("alternate_models") or []) if primary == configured_provider else []
    if not isinstance(alternate_models, list):
        raise ValueError("ai.alternate_models 必须是模型 ID 列表")
    for alternate_model in alternate_models:
        if not isinstance(alternate_model, str) or not alternate_model.strip():
            raise ValueError("ai.alternate_models 必须包含非空模型 ID")
        alternate = (primary, alternate_model.strip())
        if alternate not in candidates:
            candidates.append(alternate)
    fallback = opts.get("fallback") or {}
    if fallback.get("enabled", False):
        secondary = str(fallback.get("provider") or "").lower().strip()
        secondary_model = str(fallback.get("model") or DEFAULT_MODELS.get(secondary, ""))
        if secondary and (secondary, secondary_model) not in candidates:
            candidates.append((secondary, secondary_model))
    for provider, model_id in candidates:
        if provider not in PROVIDERS:
            raise ValueError(f"不支持的 AI 服务商: {provider}; 可选：{', '.join(PROVIDERS)}")
        if not model_id:
            raise ValueError(f"{provider} 没有设置模型 ID")
    return candidates


def _request(provider: str, model: str, system: str, prompt: str,
             *, json_mode: bool, max_tokens: int, fast_failover: bool = False) -> str:
    from openai import OpenAI

    secret_name, base_url = PROVIDERS[provider]
    key = env(secret_name)
    if not key:
        raise RuntimeError(f"缺少 {secret_name}")

    # When a separately configured backup is ready, keep the free primary
    # a single chance to recover from transient 503, then switch providers.
    # Without a working backup, allow the original two automatic retries.
    client = OpenAI(api_key=key, base_url=base_url,
                    timeout=60.0 if fast_failover else 90.0,
                    max_retries=1 if fast_failover else 2)
    params = {
        "model": model,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
    }
    # OpenRouter's free router may select models without JSON mode support.
    # Other providers document json_object; response shape is still verified by us.
    if json_mode and provider != "openrouter":
        params["response_format"] = {"type": "json_object"}
    # DeepSeek V4 Flash defaults to thinking mode, which spends output tokens
    # before producing JSON. For constrained academic digest JSON, opt out.
    if json_mode and provider == "deepseek":
        params["extra_body"] = {"thinking": {"type": "disabled"}}
    result = client.chat.completions.create(**params)
    if not result.choices:
        raise ValueError("没有返回候选回答")
    choice = result.choices[0]
    if choice.finish_reason == "length":
        raise ValueError("输出达到模型长度限制；已拒绝不完整的内容")
    content = choice.message.content
    if not isinstance(content, str) or not content.strip():
        raise ValueError("模型没有返回文本")
    return content.strip()


def generate(system: str, prompt: str, cfg: dict, *, sub: dict | None = None,
             json_mode: bool = False, max_tokens: int = 8192,
             validate: Callable[[str], T] | None = None,
             on_provider_failure: Callable[[], None] | None = None) -> T | str:
    """Try primary, then configured fallback. Validate *before* declaring success.

    The fallback is never attempted if its API key is absent. Configuring a
    paid fallback is an explicit choice made by adding its key and enabling it.
    The optional callback distinguishes provider failures from rejected output.
    """
    failures = []
    targets = _targets(cfg, sub)
    for index, (provider, model) in enumerate(targets):
        secret_name, _ = PROVIDERS[provider]
        if not env(secret_name):
            if on_provider_failure:
                on_provider_failure()
            failures.append(f"{provider}: 未设置 {secret_name}")
            continue
        received_output = False
        try:
            # Prefer the independent provider promptly if Gemini is
            # genuinely unavailable, but permit one retry for transient 503.
            has_other_provider = any(
                other != provider and env(PROVIDERS[other][0])
                for other, _ in targets[index + 1:]
            )
            result = _request(provider, model, system, prompt,
                              json_mode=json_mode, max_tokens=max_tokens,
                              fast_failover=(provider == "gemini" and bool(has_other_provider)))
            received_output = True
            value = validate(result) if validate else result
            LOG.info("AI 请求成功: %s / %s", provider, model)
            return value
        except Exception as exc:
            if not received_output and on_provider_failure:
                on_provider_failure()
            # Never log raw exception payloads, which may include service data.
            status = getattr(exc, "status_code", None)
            reason = type(exc).__name__ + (f" (HTTP {status})" if status else "")
            if status == 404:
                reason += "；该模型可能已弃用或当前 API 项目无访问权限，请更换模型 ID"
            elif status == 429:
                reason += "；请求超过配额或速率限制，请查看 AI Studio 配额"
            elif status == 503:
                reason += "；上游服务暂时不可用或过载，稍后重试（请先运行 probe 检查）"
            LOG.warning("AI 请求失败: %s / %s: %s", provider, model, reason)
            failures.append(f"{provider}/{model}: {reason}")
    raise RuntimeError("所有已配置的 AI 模型均不可用或输出不符合要求：" + "; ".join(failures))

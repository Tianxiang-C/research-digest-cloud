import json
from types import SimpleNamespace

import pytest

from digest import ai, llm


def _cfg(provider="gemini", model="gemini-2.5-flash", fallback=True):
    return {"settings": {"ai": {"provider": provider, "model": model,
             "fallback": {"enabled": fallback, "provider": "deepseek", "model": "deepseek-flash"}}}}


def _paper(abstract="abstract text"):
    return {"key": "doi:10.1234/a", "title": "A study", "abstract": abstract}


def _good_json(papers=None):
    return json.dumps({"overview": "本周研究综述", "papers": [{
        "key": p["key"], "summary": "研究主题", "method": "研究方法",
        "findings": "研究结果", "limitations": "摘要未报告", "evidence_level": "摘要级",
    } for p in (papers or [_paper()])]}, ensure_ascii=False)


def test_gemini_primary_json_and_matching_ids(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-gemini")
    monkeypatch.delenv("AI_PROVIDER", raising=False)
    monkeypatch.delenv("AI_MODEL", raising=False)
    called = []
    def fake(provider, model, system, prompt, **kw):
        called.append((provider, model, kw["json_mode"]))
        return _good_json()
    monkeypatch.setattr(llm, "_request", fake)
    result = ai.summarize({"name": "研究", "custom_instructions": "关注方法"}, [_paper()], _cfg())
    assert result["overview"] == "本周研究综述"
    assert called == [("gemini", "gemini-2.5-flash", True)]


def test_fallback_after_invalid_json(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "dummy")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "dummy")
    called = []
    def fake(provider, model, *args, **kw):
        called.append(provider)
        return "not valid json" if provider == "gemini" else _good_json()
    monkeypatch.setattr(llm, "_request", fake)
    result = ai.summarize({"name": "研究"}, [_paper()], _cfg())
    assert result["papers"][0]["key"] == "doi:10.1234/a"
    assert called == ["gemini", "deepseek"]


def test_missing_primary_key_fallback_without_unwanted_calls(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "dummy")
    calls = []
    def fake(provider, model, *args, **kw):
        calls.append(provider)
        return "答复"
    monkeypatch.setattr(llm, "_request", fake)
    assert ai.answer(_paper(), "什么方法？", cfg=_cfg()) == "答复"
    assert calls == ["deepseek"]


def test_no_credentials_fail_closed(monkeypatch):
    for key in ("GEMINI_API_KEY", "DEEPSEEK_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        ai.summarize({"name": "研究"}, [_paper()], _cfg())


def test_duplicate_or_missing_paper_rejected(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "dummy")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    def fake(*a, **kw):
        d = json.loads(_good_json())
        d["papers"].append(d["papers"][0])
        return json.dumps(d, ensure_ascii=False)
    monkeypatch.setattr(llm, "_request", fake)
    with pytest.raises(RuntimeError, match="不可用或输出不符合要求"):
        ai.summarize({"name": "研究"}, [_paper()], _cfg())


def test_title_only_label_is_clamped(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "dummy")
    monkeypatch.setattr(llm, "_request", lambda *a, **kw: _good_json())
    result = ai.summarize({"name": "研究"}, [_paper("")], _cfg(fallback=False))
    assert result["papers"][0]["evidence_level"] == "标题级"


def test_environment_override_and_legacy(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "openrouter")
    monkeypatch.setenv("AI_MODEL", "openrouter/free")
    assert llm._targets(_cfg())[0] == ("openrouter", "openrouter/free")
    monkeypatch.delenv("AI_PROVIDER", raising=False)
    monkeypatch.delenv("AI_MODEL", raising=False)
    monkeypatch.setenv("OPENAI_MODEL", "gpt-4.1-mini")
    assert llm._targets(_cfg("openai", "gpt-4.1-mini", False))[0] == ("openai", "gpt-4.1-mini")
    assert llm._targets(_cfg())[0] == ("gemini", "gemini-2.5-flash")


def test_openrouter_no_strict_json_param(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    captured = {}
    class Client:
        def __init__(self, **kwargs): captured["base"] = kwargs["base_url"]
        class chat:
            class completions:
                @staticmethod
                def create(**kw):
                    captured.update(kw)
                    return SimpleNamespace(choices=[SimpleNamespace(
                        finish_reason="stop", message=SimpleNamespace(content=_good_json()))])
    import sys
    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=Client))
    assert llm._request("openrouter", "openrouter/free", "sys", "prompt", json_mode=True, max_tokens=400)
    assert "response_format" not in captured
    assert captured["base"].endswith("/api/v1")


def test_deepseek_json_object_param(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test")
    captured = {}
    class Client:
        def __init__(self, **kwargs): pass
        class chat:
            class completions:
                @staticmethod
                def create(**kw):
                    captured.update(kw)
                    return SimpleNamespace(choices=[SimpleNamespace(
                        finish_reason="stop", message=SimpleNamespace(content=_good_json()))])
    import sys
    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=Client))
    llm._request("deepseek", "deepseek-flash", "sys", "JSON only", json_mode=True, max_tokens=300)
    assert captured["response_format"] == {"type": "json_object"}


def test_openrouter_subscription_override(monkeypatch):
    monkeypatch.delenv("AI_PROVIDER", raising=False)
    monkeypatch.delenv("AI_MODEL", raising=False)
    sub = {"ai": {"provider": "openrouter", "model": "openrouter/free", "fallback": {"enabled": False}}}
    assert llm._targets(_cfg(), sub) == [("openrouter", "openrouter/free")]


def test_current_gemini_defaults_and_same_provider_alternate(monkeypatch):
    monkeypatch.delenv("AI_PROVIDER", raising=False)
    monkeypatch.delenv("AI_MODEL", raising=False)
    cfg = {"settings": {"ai": {
        "provider": "gemini", "model": "gemini-3.8-flash",
        "alternate_models": ["gemini-3.5-flash-lite"],
        "fallback": {"enabled": False},
    }}}
    assert llm._targets(cfg) == [
        ("gemini", "gemini-3.8-flash"),
        ("gemini", "gemini-3.5-flash-lite"),
    ]


def test_fallback_to_same_provider_on_404(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "dummy")
    monkeypatch.delenv("AI_PROVIDER", raising=False)
    monkeypatch.delenv("AI_MODEL", raising=False)
    seen = []

    class MissingModel(Exception):
        status_code = 404

    def mocked_request(provider, model, *args, **kwargs):
        seen.append((provider, model))
        if model == "gemini-3.8-flash":
            raise MissingModel("not found")
        return _good_json()

    monkeypatch.setattr(llm, "_request", mocked_request)
    cfg = {"settings": {"ai": {
        "provider": "gemini", "model": "gemini-3.8-flash",
        "alternate_models": ["gemini-3.5-flash-lite"],
        "fallback": {"enabled": False},
    }}}
    r = ai.summarize({"name": "test"}, [_paper()], cfg)
    assert r["overview"] == "本周研究综述"
    assert seen == [
        ("gemini", "gemini-3.8-flash"),
        ("gemini", "gemini-3.5-flash-lite"),
    ]


def test_invalid_alternate_models_fail_at_configuration(monkeypatch):
    monkeypatch.delenv("AI_PROVIDER", raising=False)
    monkeypatch.delenv("AI_MODEL", raising=False)
    cfg = {"settings": {"ai": {"provider": "gemini", "model": "gemini-3.8-flash",
             "alternate_models": "gemini-3.5-flash-lite"}}}
    with pytest.raises(ValueError, match="alternate_models"):
        llm._targets(cfg)



def test_repo_defaults_gemini_then_deepseek_without_second_gemini(monkeypatch):
    from pathlib import Path
    import yaml

    monkeypatch.delenv("AI_PROVIDER", raising=False)
    monkeypatch.delenv("AI_MODEL", raising=False)
    monkeypatch.delenv("OPENAI_MODEL", raising=False)

    root = Path(__file__).resolve().parents[1]
    config = yaml.safe_load((root / "config" / "subscriptions.yaml").read_text(encoding="utf-8"))
    assert llm._targets(config) == [
        ("gemini", "gemini-3.5-flash-lite"),
        ("deepseek", "deepseek-flash"),
    ]


def test_gemini_http_503_falls_back_directly_to_deepseek(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-deepseek")
    monkeypatch.delenv("AI_PROVIDER", raising=False)
    monkeypatch.delenv("AI_MODEL", raising=False)
    calls = []

    class TemporaryServiceFailure(Exception):
        status_code = 503

    def fake_request(provider, model, *args, **kwargs):
        calls.append((provider, model))
        if provider == "gemini":
            raise TemporaryServiceFailure("upstream unavailable")
        return _good_json()

    monkeypatch.setattr(llm, "_request", fake_request)
    config = {"settings": {"ai": {
        "provider": "gemini", "model": "gemini-3.5-flash-lite",
        "alternate_models": [],
        "fallback": {"enabled": True, "provider": "deepseek", "model": "deepseek-flash"},
    }}}
    result = ai.summarize({"name": "研究"}, [_paper()], config)
    assert result["papers"][0]["key"] == "doi:10.1234/a"
    assert calls == [("gemini", "gemini-3.5-flash-lite"),
                     ("deepseek", "deepseek-flash")]


def test_primary_success_never_calls_paid_fallback(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-deepseek")
    monkeypatch.delenv("AI_PROVIDER", raising=False)
    monkeypatch.delenv("AI_MODEL", raising=False)
    calls = []

    def fake_request(provider, model, *args, **kwargs):
        calls.append(provider)
        return _good_json()

    monkeypatch.setattr(llm, "_request", fake_request)
    config = {"settings": {"ai": {
        "provider": "gemini", "model": "gemini-3.5-flash-lite",
        "alternate_models": [],
        "fallback": {"enabled": True, "provider": "deepseek", "model": "deepseek-flash"},
    }}}
    ai.summarize({"name": "研究"}, [_paper()], config)
    assert calls == ["gemini"]

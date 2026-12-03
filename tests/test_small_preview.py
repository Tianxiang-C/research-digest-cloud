"""Regression tests for small-preview and safer small-batch generation."""
from datetime import datetime
from zoneinfo import ZoneInfo
import json

from digest import ai
from digest import __main__ as runner


def _paper(i):
    return {"key": f"doi:10.1234/{i}", "title": f"Paper {i}",
            "abstract": f"Abstract for paper {i}", "doi": f"10.1234/{i}"}


def test_summarize_in_batches_retains_every_id(monkeypatch):
    papers = [_paper(i) for i in range(5)]
    seen = []
    def fake_generate(system, prompt, cfg, *, validate, **kwargs):
        # The requested paper IDs are all present in the JSON payload.
        ids = [p["key"] for p in papers if f'"key": "{p["key"]}"' in prompt]
        seen.append(ids)
        text = json.dumps({"overview": "本组研究综述", "papers": [
            {"key": key, "summary": "研究主题", "method": "研究设计",
             "findings": "主要发现", "limitations": "需要核查全文",
             "evidence_level": "摘要级"} for key in ids]}, ensure_ascii=False)
        return validate(text)
    monkeypatch.setattr(ai, "generate", fake_generate)
    cfg = {"settings": {"ai": {"batch_size": 2}}}
    result = ai.summarize({"name": "测试主题"}, papers, cfg)
    assert seen == [
        ["doi:10.1234/0", "doi:10.1234/1"],
        ["doi:10.1234/2", "doi:10.1234/3"],
        ["doi:10.1234/4"],
    ]
    assert [p["key"] for p in result["papers"]] == [p["key"] for p in papers]
    assert "分批研究概览" in result["overview"]


def test_summarize_fails_whole_digest_when_later_batch_fails(monkeypatch):
    import pytest
    counter = 0
    def fake_generate(*args, **kwargs):
        nonlocal counter
        counter += 1
        if counter == 2:
            raise RuntimeError("upstream HTTP 503")
        return {"overview": "已生成第一批", "papers": [
            {"key": "doi:10.1234/0", "summary": "a", "method": "b",
             "findings": "c", "limitations": "d", "evidence_level": "摘要级"}]}
    monkeypatch.setattr(ai, "generate", fake_generate)
    with pytest.raises(RuntimeError, match="503"):
        ai.summarize({"name": "测试主题"},
                     [_paper(0), _paper(1), _paper(2)],
                     {"settings": {"ai": {"batch_size": 1}}})


def test_preview_small_limits_crossref_and_never_marks_delivered(monkeypatch):
    papers = [_paper(i) for i in range(3)]
    records = [{"paper": p.copy()} for p in papers]
    state = {"papers": {}, "last_delivery": {}}
    cfg = {"settings": {"max_detailed_papers": 8, "save_reports": False,
                         "email_empty_digests": False}}
    sub = {"id": "test", "name": "测试主题"}
    calls = []
    monkeypatch.setattr(runner, "pending", lambda *_: records)
    monkeypatch.setattr(runner, "enrich_crossref",
                        lambda p: (calls.append(p["key"]), p)[1])
    monkeypatch.setattr(runner, "apa7", lambda p: "Citation")
    monkeypatch.setattr(runner, "apa7_html", lambda p: "Citation")
    monkeypatch.setattr(runner, "summarize",
                        lambda s, ps, c: {"overview": "单篇报告",
                        "papers": [{"key": p["key"]} for p in ps]})
    monkeypatch.setattr(runner, "render_digest",
                        lambda sections, now: ("<html>preview</html>", "preview"))
    html, md, deliveries = runner.create_reports(
        cfg, state, [sub],
        datetime(2026, 11, 20, tzinfo=ZoneInfo("Asia/Shanghai")),
        preview_sample_size=1)
    assert html and md
    assert calls == ["doi:10.1234/0"]
    assert deliveries == [("test", ["doi:10.1234/0"])]
    assert state["last_delivery"] == {}

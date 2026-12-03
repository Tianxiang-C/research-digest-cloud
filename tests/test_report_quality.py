"""Evidence-grounded output, metadata sanitation and relevance selection."""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import json
import pytest

from digest import __main__ as runner
from digest import checkpoint, synthesis
from digest.citation import apa7
from digest.metadata import clean_paper, clean_text
from digest.ranking import assess, order_records
from digest.source import enrich_crossref


def _paper(key, title, abstract="", date="2026-11-20"):
    return {"key": key, "title": title, "doi": key[4:], "year": 2026,
            "journal": "Example Journal", "abstract": abstract,
            "publication_date": date, "authors": [{"name": "John Doe"}]}


def _analysis(papers):
    return {"overview": "分批摘要", "papers": [{
        "key": p["key"], "summary": "研究概述",
        "method": "横断面／随机实验的研究设计需要区分",
        "findings": "研究发现统计上的关联而非因果。",
        "limitations": "样本和研究设计限制了推断。",
        "evidence_level": "摘要级",
    } for p in papers]}


def test_crossref_markup_becomes_readable_plain_text():
    raw = "Disordered Eating With <scp>BMI</scp> &gt; 27 kg/m<sup>2</sup> &amp; Mood"
    assert clean_text(raw) == "Disordered Eating With BMI > 27 kg/m² & Mood"
    assert clean_text("test<script>alert(1)</script> end") == "test end"
    assert clean_text(" A\u2009 B\n C ") == "A B C"


def test_normalization_does_not_mutate_source_or_leak_markup_to_apa():
    source = _paper("doi:10.1234/test",
                    "Understanding <scp>BMI</scp> &gt; 27 kg/m<sup>2</sup>")
    original = source["title"]
    cleaned = clean_paper(source)
    assert source["title"] == original
    assert "<scp>" not in cleaned["title"]
    cite = apa7(source)
    assert "<scp>" not in cite and "<sup>" not in cite
    assert "BMI" in cite and "27" in cite


def test_enrich_crossref_strips_embedded_publisher_markup():
    class Response:
        status_code = 200
        def raise_for_status(self):
            return None
        def json(self):
            return {"message": {"title": ["Text <scp>ABC</scp> &gt; 10"],
                                "container-title": ["<i>Journal</i>"]}}
    class HTTP:
        def get(self, *args, **kwargs):
            return Response()
    p = enrich_crossref(_paper("doi:10.1234/test", "Original"), http=HTTP())
    assert p["title"] == "Text ABC > 10"
    assert p["journal"] == "Journal"


def test_relevance_ranking_prefers_on_topic_rct_without_dropping_others():
    settings = {"ranking": {"enabled": True}}
    sub = {"id": "body-image", "ranking": {"enabled": True}}
    generic = _paper("doi:10.1/general", "Social media and overall health",
                     "Social networks and nutrition are discussed.")
    relevant = _paper("doi:10.1/rct", "Randomized controlled trial of body image and disordered eating",
                      "Intervention comparing body image outcomes and eating disorder risk.")
    records = [{"paper": generic}, {"paper": relevant}]
    result = order_records(records, sub, settings)
    assert [r[0]["paper"]["key"] for r in result] == [
        "doi:10.1/rct", "doi:10.1/general"]
    assert result[0][1] > result[1][1]
    assert any("身体意象" in x for x in result[0][2])
    assert len(result) == len(records)


def test_disabled_ranking_preserves_prior_order():
    a = _paper("doi:a", "Body image and eating disorders")
    b = _paper("doi:b", "Meta-analysis of body appreciation")
    records = [{"paper": a}, {"paper": b}]
    assert [x[0]["paper"]["key"] for x in order_records(records, {},
           {"ranking": {"enabled": False}})] == ["doi:a", "doi:b"]


def test_synthesis_uses_distinct_valid_source_keys_and_is_cached(tmp_path, monkeypatch):
    papers = [
        _paper("doi:10.1234/a", "Body image and eating disorders"),
        _paper("doi:10.1234/b", "Randomized intervention for body appreciation"),
    ]
    monkeypatch.setattr(checkpoint, "CACHE_DIR", tmp_path)
    monkeypatch.delenv("AI_PROVIDER", raising=False)
    monkeypatch.delenv("AI_MODEL", raising=False)
    calls = []
    def fake_generate(system, prompt, cfg, *, validate, **kwargs):
        calls.append(prompt)
        return validate(json.dumps({
            "overview": "两项研究关注身体意象，但研究设计不同，证据强度并不相同。"
                        "相关结果应分别考虑各自的研究人群和测量方法，不应推断未经检验的因果关系。",
            "cited_keys": ["doi:10.1234/a", "doi:10.1234/b"]
        }, ensure_ascii=False))
    monkeypatch.setattr(synthesis, "generate", fake_generate)
    cfg = {"settings": {"ai": {"cache_enabled": True, "provider": "gemini",
            "model": "gemini-3.5-flash-lite", "fallback": {"enabled": False}}}}
    results = synthesis.synthesize({"name": "身体意象"}, papers,
                                  _analysis(papers), cfg)
    assert results["synthesis_refs"] == ["doi:10.1234/a", "doi:10.1234/b"]
    assert "设计不同" in results["overview"]
    again = synthesis.synthesize({"name": "身体意象"}, papers,
                                _analysis(papers), cfg)
    assert again == results
    assert len(calls) == 1


def test_synthesis_refuses_unseen_or_one_source(monkeypatch):
    papers = [
        _paper("doi:a", "Study A"), _paper("doi:b", "Study B")]
    def generated(system, prompt, cfg, *, validate, **kwargs):
        return validate(json.dumps({
            "overview": "很长的综合段落，涉及不同样本和多个研究设计，但引文标注不可靠。",
            "cited_keys": ["doi:a", "doi:invented"],
        }, ensure_ascii=False))
    monkeypatch.setattr(synthesis, "generate", generated)
    with pytest.raises(ValueError, match="有效输入文献"):
        synthesis.synthesize({"name": "主题"}, papers, _analysis(papers),
                             {"settings": {"ai": {"cache_enabled": False}}})


def test_report_reorders_and_preserves_all_papers_for_delivery(monkeypatch):
    generic = _paper("doi:10.1234/generic", "Social media and mental health",
                     "Digital health and generic nutrition topics.")
    relevant = _paper("doi:10.1234/rct",
                      "Randomized controlled trial of body image and disordered eating",
                      "A study of intervention effects on body appreciation.")
    records = [{"paper": generic.copy()}, {"paper": relevant.copy()}]
    state = {"papers": {}, "last_delivery": {}}
    cfg = {"settings": {"max_detailed_papers": 1, "save_reports": False,
                        "email_empty_digests": False,
                        "ranking": {"enabled": False}}}
    sub = {"id": "body-image", "name": "身体意象",
           "ranking": {"enabled": True}}
    selected = []
    monkeypatch.setattr(runner, "pending", lambda *_: records)
    monkeypatch.setattr(runner, "enrich_crossref", lambda p: p)
    monkeypatch.setattr(runner, "apa7", lambda p: "APA example")
    monkeypatch.setattr(runner, "apa7_html", lambda p: "APA example")
    def summarize(sub, ps, cfg):
        selected.extend([p["key"] for p in ps])
        return _analysis(ps)
    monkeypatch.setattr(runner, "summarize", summarize)
    html, md, deliveries = runner.create_reports(cfg, state, [sub],
        datetime(2026, 11, 21, tzinfo=ZoneInfo("Asia/Shanghai")))
    assert selected == ["doi:10.1234/rct"]
    assert md.index("Randomized controlled") < md.index("Social media")
    assert "为什么值得读" in md
    assert "重点解读" in md
    assert deliveries == [("body-image",
                            ["doi:10.1234/rct", "doi:10.1234/generic"])]
    assert state["last_delivery"] == {}


def test_annotated_synthesis_cites_selected_papers(monkeypatch):
    papers = [_paper("doi:one", "Body image"), _paper("doi:two", "Eating disorders")]
    from digest.render import make_section
    analysis = {**_analysis(papers), "overview": "跨研究综述",
                "synthesis_refs": ["doi:two", "doi:one"]}
    html, md = make_section({"name": "主题"}, papers, analysis)
    assert "跨研究综合参考" in html
    assert "跨研究综合依据：本期第 2、1 篇" in md

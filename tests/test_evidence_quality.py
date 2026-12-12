"""v0.9.7 evidence validation: no live models or source downloads."""
from __future__ import annotations

import json

import pytest

from digest import ai, daily_ai, evidence_quality as q, render

ABSTRACT = (
    "A cross-sectional survey included 3,278 healthcare students. "
    "EAT-26 and DASS-21 were used. Female students accounted for 60.0%. "
    "The study found a positive association (r=.42, p<.001). "
    "Results explained R2=0.32 of variation. "
    "The study did not test causal effects."
)
KEY = "doi:10.1234/quality"


def p(**updates):
    paper = {
        "key": KEY,
        "title": "Risk factors associated with eating disorders",
        "year": 2026, "abstract": ABSTRACT,
        "_ai_evidence_level": "摘要级",
    }
    paper.update(updates)
    return paper


def day(summary, **fields):
    return json.dumps({
        "overview": "本批研究关注身体意象。",
        "papers": [{"key": KEY, "summary": summary, "evidence_level": "摘要级",
                    **fields}]
    }, ensure_ascii=False)


def week(summary, *, method="研究使用横断面调查。",
         findings="研究报告了相关关联。",
         limitations="横断面结果不能确定因果关系。", **fields):
    return json.dumps({
        "overview": "本批研究涉及身体意象与进食行为。",
        "papers": [{
            "key": KEY, "summary": summary, "method": method,
            "findings": findings, "limitations": limitations,
            "evidence_level": "摘要级", **fields
        }]
    }, ensure_ascii=False)


def test_match_numeric_formatting_without_false_rejection():
    source = p()
    allowed = (
        "该横断面调查纳入3,278名医卫学生，女性约占60%；"
        "EAT-26和DASS-21用于测量，相关系数r=0.42，p<0.001，R²=0.32。"
    )
    safe, warning = q.audit_claim(allowed, source)
    assert not warning and safe == allowed
    assert q._numeric_values("3,278") == q._numeric_values("3278")
    assert q._numeric_values("0.001") == q._numeric_values(".001")


def test_reject_unsupported_sample_and_statistics_without_leaking_source():
    for text in (
        "样本共3,279人，开展了横断面调查。",
        "在3,278人中，焦虑相关系数达到r=0.43。",
        "女性比例为81%。",  # The only available percentage is 60%
    ):
        safe, warning = q.audit_claim(text, p())
        assert safe == q.HIDDEN_TEXT
        assert warning == q.HIDDEN_NOTE
        assert "3278" not in warning and "81%" not in warning
        assert text not in safe


def test_reject_unsupported_design_causality_and_significance():
    for text in (
        "这是一项随机对照试验，纳入了3278人。",
        "这项前瞻性研究说明了相关因素。",
        "研究证实了社会比较导致进食障碍。",
    ):
        safe, warning = q.audit_claim(text, p())
        assert warning and safe == q.HIDDEN_TEXT
    safe, warning = q.audit_claim(
        "横断面研究发现变量相关，但不能证明因果关系。", p())
    assert safe and not warning
    value, warning = q.audit_claim(
        "研究结果显示具有显著差异。", p(abstract="This is a survey."))
    assert warning and value == q.HIDDEN_TEXT


def test_title_only_never_claims_a_finding_or_numeric_effect():
    title_only = p(abstract="", _ai_evidence_level="标题级")
    assert q.audit_claim("这篇论文讨论身体意象。", title_only)[1] == ""
    assert q.audit_claim("研究发现了显著的关联。", title_only)[1]
    assert q.audit_claim("样本含300人。", title_only)[1]


def test_known_mixed_chinese_term_is_repaired_without_inventing_facts():
    corrected, warning = q.audit_claim(
        "研究涉及身体不 dissatisfaction以及外貌比较。", p())
    assert "身体不满意" in corrected
    assert "dissatisfaction" not in corrected
    assert not warning


def test_bounded_evidence_cues_locate_methods_results_and_discussion():
    text = (
        "[Methods] Participants completed a body image instrument.\n"
        "[Results] A relation was identified between constructs.\n"
        "[Discussion] These findings are observational."
    )
    cues = q.evidence_cues(p(_ai_fulltext=text))
    assert cues["methods"].startswith("Participants")
    assert cues["results"].startswith("A relation")
    assert cues["discussion"].startswith("These findings")
    assert all(len(x) <= 360 for x in cues.values())
    assert q.evidence_cues(p(_ai_fulltext="")) == {}


def test_overview_does_not_invent_gastric_bypass_when_only_balloon():
    source = p(
        abstract="The study evaluated gastric balloon placement in adults.",
        title="Effects of gastric balloon treatment.")
    assert "概览已简化" in q.audit_overview(
        "本期介绍了胃旁路/胃气囊减重研究。", [source])
    safe = q.audit_overview(
        "本期讨论胃气囊相关研究与心理健康。", [source])
    assert "胃气囊" in safe


def test_daily_validation_replaces_only_bad_note_and_ignores_model_warnings():
    good, bad = p(), p(key="doi:10.1234/quality-2")
    payload = {
        "overview": "本批研究关注饮食行为。",
        "papers": [
            {"key": good["key"], "summary": "样本纳入3278人，完成横断面调查。",
             "evidence_level": "摘要级"},
            {"key": bad["key"], "summary": "样本纳入9999人。",
             "evidence_level": "全文级", "quality_note": "模型声称无需校验"},
        ],
    }
    result = daily_ai._validate(
        json.dumps(payload, ensure_ascii=False), [good, bad])
    assert "3278" in result["papers"][0]["summary"]
    assert not result["papers"][0].get("quality_note")
    assert result["papers"][1]["summary"] == q.HIDDEN_TEXT
    assert result["papers"][1]["quality_note"] == q.HIDDEN_NOTE
    assert result["papers"][1]["evidence_level"] == "摘要级"
    rerun = daily_ai._validate(
        json.dumps(result, ensure_ascii=False), [good, bad])
    assert rerun == result


def test_weekly_validation_hides_unsupported_fields_but_keeps_safe_ones():
    result = ai._validate(
        week("本研究纳入3278人。", findings="相关系数为r=0.43。",
             quality_note="伪造的质量标记"), [p()])
    item = result["papers"][0]
    assert "3278" in item["summary"]
    assert item["findings"] == q.HIDDEN_TEXT
    assert item["quality_note"].startswith("自动核验")
    assert "横断面" in item["method"]
    assert ai._validate(json.dumps(result, ensure_ascii=False), [p()]) == result


def test_evidence_warnings_are_visible_and_html_escaped(monkeypatch):
    monkeypatch.setattr(render, "apa7", lambda paper: "APA")
    monkeypatch.setattr(render, "apa7_html", lambda paper: "APA")
    item = {
        "key": KEY, "summary": q.HIDDEN_TEXT,
        "evidence_level": "摘要级",
        "quality_note": "存疑内容 <script>不可执行</script>",
        "method": "无法核实。",
        "findings": "无法核实。",
        "limitations": "摘要未报告。",
    }
    paper = p(journal="Body Image", source_type="journal", openalex_type="article")
    for brief_only in (True, False):
        html, md = render.make_section(
            {"name": "身体意象", "brief_only": brief_only},
            [paper], {"overview": "测试", "papers": [item]})
        assert "自动核验：存疑内容" in md
        assert "<script>" not in html
        assert "&lt;script&gt;" in html


def test_named_statistics_require_matching_direction_and_p_operator():
    correct, warning = q.audit_claim(
        "结果显示r=0.42，p<0.001。", p())
    assert correct and not warning
    for claim in (
        "结果显示r=-0.42，p<0.001。",
        "结果显示r=0.42，p>0.001。",
        "结果显示r=0.42，p=0.001。",
    ):
        safe, note = q.audit_claim(claim, p())
        assert safe == q.HIDDEN_TEXT and note == q.HIDDEN_NOTE


def test_no_false_claim_of_verified_context_from_matching_number_alone():
    """The numeric guard checks presence, not statistical meaning."""
    # 0.32 exists in the abstract, so lexical validation is a pass even if
    # the prose misinterprets what R² represents. The README must be candid.
    safe, warning = q.audit_claim(
        "报告中的解释率为0.32。", p())
    assert safe and not warning


def test_editorial_direction_guard_rejects_false_bidirectional_summary_only_in_editorial_mode():
    source = p(abstract=(
        "Physical activity predicted lower emotional eating. "
        "The reverse associations were not statistically significant."
    ))
    claim = "体力活动与情绪性进食存在双向纵向关联。"
    safe, warning = q.audit_claim(claim, source, strict_direction=True)
    assert safe == q.HIDDEN_TEXT and warning == q.HIDDEN_NOTE
    # Existing non-editorial behavior remains unchanged until the user opts in.
    safe, warning = q.audit_claim(claim, source)
    assert safe == claim and not warning
    reciprocal = p(abstract=(
        "Physical activity predicted lower emotional eating, and "
        "emotional eating predicted lower physical activity."
    ))
    safe, warning = q.audit_claim(claim, reciprocal, strict_direction=True)
    assert safe == claim and not warning


def test_editorial_daily_ai_validation_hides_asymmetric_result_mislabelled_bidirectional():
    source = p(abstract=(
        "Physical activity predicted lower emotional eating. "
        "The reverse associations were not statistically significant."
    ))
    result = daily_ai._validate(
        day("体力活动与情绪性进食存在双向纵向关联。"),
        [source], strict_direction=True,
    )
    assert result["papers"][0]["summary"] == q.HIDDEN_TEXT
    assert result["papers"][0]["quality_note"] == q.HIDDEN_NOTE


def test_editorial_evidence_audit_sees_results_after_abstract_prefix():
    source = "Background. " + ("x" * 1600) + (
        " Physical activity predicted lower emotional eating. "
        "The reverse associations were not statistically significant."
    )
    safe, warning = q.audit_claim(
        "体力活动与情绪性进食存在双向纵向关联。",
        p(abstract=source), strict_direction=True,
    )
    assert safe == q.HIDDEN_TEXT
    assert warning == q.HIDDEN_NOTE


def test_evidence_audit_checks_late_abstract_statistics_after_1500_chars():
    source = "Background. " + ("x" * 1600) + " Results showed p<0.001."
    safe, warning = q.audit_claim("结果报告p<0.001。", p(abstract=source))
    assert safe == "结果报告p<0.001。"
    assert not warning


@pytest.mark.parametrize(("claim", "paper", "strict_direction", "expected"), [
    (q.HIDDEN_TEXT, p(), True, "already_hidden"),
    ("研究发现存在关联。", p(abstract=""), True, "missing_source"),
    ("研究纳入了3279人。", p(), True, "unsupported_number"),
    ("结果显示相关系数r=-0.42。", p(), True, "unsupported_statistic"),
    ("这是一项随机对照试验。", p(), True, "unsupported_design"),
    ("体力活动与进食行为存在双向关联。",
     p(abstract="The reverse path was not statistically significant."),
     True, "unsupported_reciprocity"),
    ("研究证明外貌比较导致进食障碍。", p(), True, "causal_wording"),
    ("研究发现存在显著差异。", p(abstract="Survey results were reported."),
     True, "unsupported_significance"),
    ("体力活动与进食行为存在双向关联。",
     p(abstract="The reverse path was not statistically significant."), False, None),
])
def test_claim_rejection_reason_preserves_legacy_result(claim, paper, strict_direction, expected):
    safe, reason = q.audit_claim_with_reason(claim, paper, strict_direction=strict_direction)
    legacy = q.audit_claim(claim, paper, strict_direction=strict_direction)
    if expected is None:
        assert reason is None and legacy == (safe, "")
    else:
        assert reason.value == expected
        assert safe == q.HIDDEN_TEXT and legacy == (q.HIDDEN_TEXT, q.HIDDEN_NOTE)

"""Deterministic, best-effort evidence checks for generated academic prose.

This is a guardrail, NOT a scientific fact checker. It only rejects high-risk
claims with obvious missing textual support. Raw publisher text is never
persisted, logged, or returned in validation notes.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from enum import Enum
import re

# Arabic quantities including 3,278 / 3278, .001 / 0.001, percentages,
# sample size, standardized coefficients and statistics. Chinese characters
# are intentionally not treated as token boundaries.
_NUMBER = re.compile(
    r"(?<![A-Za-z0-9])(?:\d{1,3}(?:[,，]\d{3})+(?:\.\d+)?"
    r"|\d+(?:\.\d+)?|\.\d+)(?:\s*[%％])?(?![A-Za-z0-9])"
)

_CAUSAL = re.compile(r"导致|造成|引起|致使|必然|证实了|证明了|决定了|使得")
# Cross-check signs and comparison operators for explicitly named statistics.
# A bare number elsewhere in a paper is insufficient evidence for r/p/OR.
_STAT = re.compile(
    r"(?<![A-Za-z])(?P<name>r|p|beta|β|OR|RR|HR)"
    r"\s*(?P<operator><=|>=|[=<>≤≥])\s*"
    r"(?P<sign>[+\-−]?)\s*"
    r"(?P<number>\d+(?:\.\d+)?|\.\d+)(?![A-Za-z0-9])",
    re.I,
)
_NEGATION = re.compile(r"(?:并不|不能|无法|不可|未能|没有|尚未|不足以|不能够|不宜|不得)")
_BIDIRECTIONAL = re.compile(
    r"双向(?:纵向)?(?:关联|预测|关系|联系|作用|影响)?|互惠(?:关联|关系|预测)?|"
    r"相互(?:预测|影响|作用)|\bbidirectional\b|\breciprocal\b|\btwo[- ]way\b", re.I)
_REVERSE_NOT_SIGNIFICANT = re.compile(
    r"(?:reverse|opposite)\w*.{0,120}(?:not statistically significant|not significant|"
    r"non[- ]significant|did not reach significance|no significant association)"
    r"|(?:not statistically significant|not significant|non[- ]significant|"
    r"did not reach significance|no significant association).{0,120}(?:reverse|opposite)\w*"
    r"|反向.{0,30}(?:未达(?:到)?统计学显著|未达(?:到)?显著|不显著|无统计学意义)"
    r"|(?:未达(?:到)?统计学显著|未达(?:到)?显著|不显著|无统计学意义).{0,30}反向", re.I)
_DESIGNS = (
    (re.compile(r"随机对照|随机分配|随机试验|RCT", re.I),
     re.compile(r"randomi[sz]|randomly assigned|随机对照|随机分配|\bRCT\b", re.I)),
    (re.compile(r"前瞻性|前瞻队列"),
     re.compile(r"prospective|前瞻性|前瞻队列", re.I)),
    (re.compile(r"横断面"),
     re.compile(r"cross[- ]sectional|横断面", re.I)),
    (re.compile(r"纵向(?:研究|调查|设计|数据)|追踪研究"),
     re.compile(r"longitudinal|panel study|cohort|follow[- ]up|three.wave|"
                r"four.wave|多波次|纵向|追踪", re.I)),
    (re.compile(r"胃旁路"),
     re.compile(r"gastric bypass|Roux-en-Y|胃旁路", re.I)),
)
_NO_SOURCE_FINDINGS = re.compile(
    r"研究发现|结果(?:显示|表明|发现)|具有显著|显著(?:提升|降低|相关|差异)"
    r"|验证了假设|证明|揭示出|预测了|增加了|降低了"
)

HIDDEN_NOTE = (
    "自动核验发现该段生成内容中存在未能从当前可得摘要或正文"
    "确认的数字、研究设计或因果措辞，已隐藏原断言；请通过 DOI 核对原文。"
)
HIDDEN_TEXT = "该段 AI 解读未通过自动证据核验，原生成结论已隐藏；请查阅原文。"


class EvidenceRejection(Enum):
    ALREADY_HIDDEN = "already_hidden"
    MISSING_SOURCE = "missing_source"
    UNSUPPORTED_NUMBER = "unsupported_number"
    UNSUPPORTED_STATISTIC = "unsupported_statistic"
    UNSUPPORTED_DESIGN = "unsupported_design"
    UNSUPPORTED_RECIPROCITY = "unsupported_reciprocity"
    CAUSAL_WORDING = "causal_wording"
    UNSUPPORTED_SIGNIFICANCE = "unsupported_significance"


def _value(raw: str) -> tuple[Decimal, bool] | None:
    part = str(raw).strip().replace("，", ",")
    percent = part.endswith(("%", "％"))
    part = part.rstrip("%％").strip().replace(",", "")
    try:
        return Decimal(part), percent
    except InvalidOperation:
        return None


def _numeric_values(text: str) -> list[tuple[Decimal, bool]]:
    values = []
    for match in _NUMBER.finditer(text or ""):
        val = _value(match.group())
        if val is not None:
            values.append(val)
    return values


def _statistics(text: str) -> set[tuple[str, str, Decimal, int]]:
    stats = set()
    for match in _STAT.finditer(text or ""):
        value = _value(match.group("number"))
        if value is None:
            continue
        name = match.group("name").casefold().replace("β", "beta")
        operator = match.group("operator").replace("≤", "<=").replace("≥", ">=")
        sign = -1 if match.group("sign") in {"-", "−"} else 1
        stats.add((name, operator, value[0], sign))
    return stats


def _source(paper: dict) -> str:
    # Read scope: the complete abstract (bounded) plus the OA excerpt supplied
    # to the model. A 1,500-character cut can remove later null-path results.
    abstract = paper.get("_ai_abstract")
    if abstract is None:
        abstract = str(paper.get("abstract") or "")[:4000]
    return (str(abstract or "")[:4000] + "\n"
            + str(paper.get("_ai_fulltext") or ""))


def evidence_cues(paper: dict, *, per_section: int = 360) -> dict[str, str]:
    """A compact first pass over available sectioned source text.

    Output is used in the prompt only and not stored. No inferred facts,
    paraphrases, or unsupported quantities are introduced by this step.
    """
    text = str(paper.get("_ai_fulltext") or "")
    if not text:
        return {}
    heads = {
        "methods": re.compile(
            r"methods?|materials?|participants?|sample|methodology|"
            r"研究方法|研究设计|研究对象|样本|研究背景", re.I),
        "results": re.compile(r"results?|findings?|outcomes?|研究结果|"
                              r"主要发现|结果|发现", re.I),
        "discussion": re.compile(
            r"discussion|conclusions?|limitations?|"
            r"讨论|局限|结论", re.I),
    }
    cues: dict[str, str] = {}
    active = ""
    for line in text.splitlines():
        line = " ".join(line.split())
        if not line:
            continue
        match = re.match(r"^\[([^\]]{1,120})\]\s*(.*)$", line)
        label = match.group(1) if match else (
            line if len(line) < 95 else "")
        body = match.group(2) if match else line
        for kind, pattern in heads.items():
            if label and pattern.search(label):
                active = kind
                break
        if active and body and len(cues.get(active, "")) < per_section:
            cues[active] = (cues.get(active, "") + " " + body).strip()[:per_section]
    return cues


def _clean_chinese(value: str) -> str:
    """Only repair a known mixed-language corruption; do not translate facts."""
    text = str(value).strip()
    text = re.sub(r"身体不\s*dissatisfaction", "身体不满意", text,
                  flags=re.I)
    text = re.sub(r"\s{2,}", " ", text)
    return text


def audit_claim_with_reason(
        text: str, paper: dict, *, strict_direction: bool = False,
) -> tuple[str, EvidenceRejection | None]:
    """Return safe text and the first deterministic rejection reason, if any.

    Numeric presence does not establish a correct interpretation, unit,
    direction, statistical significance, or causal mechanism. The check is
    deliberately described to the user as a *basic* validation only.
    """
    note = _clean_chinese(text)
    if note == HIDDEN_TEXT:
        return HIDDEN_TEXT, EvidenceRejection.ALREADY_HIDDEN
    source = _source(paper)
    has_evidence = bool(source.strip())
    if not has_evidence:
        if _numeric_values(note) or _NO_SOURCE_FINDINGS.search(note):
            return HIDDEN_TEXT, EvidenceRejection.MISSING_SOURCE
        return note, None

    # In editorial mode, do not turn an asymmetric result into a bidirectional
    # finding when the source explicitly reports a non-significant reverse path.
    if (strict_direction and _BIDIRECTIONAL.search(note)
            and _REVERSE_NOT_SIGNIFICANT.search(source)):
        return HIDDEN_TEXT, EvidenceRejection.UNSUPPORTED_RECIPROCITY

    # Treat metadata publication year as supported only as bibliographic year.
    available = set(_numeric_values(source + "\n" + str(paper.get("title") or "")))
    try:
        if paper.get("year"):
            available.add((Decimal(str(paper["year"])), False))
    except (ValueError, InvalidOperation, TypeError):
        pass
    for number, percent in _numeric_values(note):
        # Percentage claims must cite source percentages, not a bare number.
        if not any(found == number and (not percent or is_pct)
                   for found, is_pct in available):
            return HIDDEN_TEXT, EvidenceRejection.UNSUPPORTED_NUMBER
    # Numeric equality alone cannot catch a wrong r/β sign or changing
    # p>0.05 into p<0.05. Named statistics must match the supplied text.
    supported_statistics = _statistics(source)
    for stat in _statistics(note):
        if stat not in supported_statistics:
            return HIDDEN_TEXT, EvidenceRejection.UNSUPPORTED_STATISTIC
    for claim, evidence in _DESIGNS:
        if claim.search(note) and not evidence.search(source + "\n" +
                                                       str(paper.get("title") or "")):
            return HIDDEN_TEXT, EvidenceRejection.UNSUPPORTED_DESIGN
    # Strong causation is not supported by correlational evidence. Even an RCT
    # needs contextual interpretation; do not let the model assert certainty.
    for match in _CAUSAL.finditer(note):
        window = note[max(0, match.start() - 6):match.start()]
        if not _NEGATION.search(window):
            return HIDDEN_TEXT, EvidenceRejection.CAUSAL_WORDING
    if ("显著" in note and not re.search(
            r"significan|p\s*[<=>≤]|统计学|显著|confidence interval|置信区间",
            source, re.I)):
        return HIDDEN_TEXT, EvidenceRejection.UNSUPPORTED_SIGNIFICANCE
    return note, None


def audit_claim(text: str, paper: dict, *, strict_direction: bool = False) -> tuple[str, str]:
    """Return safe text and the existing generic warning for display."""
    safe, reason = audit_claim_with_reason(text, paper, strict_direction=strict_direction)
    return safe, HIDDEN_NOTE if reason is not None else ""


def audit_overview(text: str, papers: list[dict]) -> str:
    """The overview describes themes; it must not introduce unsupported stats."""
    corrected = _clean_chinese(text)
    # Construct a transient composite containing all supplied material;
    # _source() applies a per-paper abstract cap but not a combined cap.
    combined = {
        "abstract": "",
        "_ai_fulltext": "\n".join(_source(p) for p in papers),
        "title": "\n".join(str(p.get("title") or "") for p in papers),
    }
    checked, warning = audit_claim(corrected, combined)
    if warning:
        return ("本批论文涉及所订阅的研究主题。为避免未经核实的"
                "跨论文统计或因果结论，综合概览已简化；请参阅下方逐篇解读。")
    return checked

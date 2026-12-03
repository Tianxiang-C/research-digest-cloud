"""Transparent and configurable *relevance* ranking, not a quality rating.

Rules inspect only published title and abstract. The score indicates similarity
to the subscriber's interests, NOT study validity, certainty, or impact.
"""
from __future__ import annotations

import re
from typing import Sequence

from .metadata import clean_text
from .publication import publication_kind

# (regex, weight, human readable name), mutually exclusive per group.
_TOPIC_GROUPS = [
    [(r"\bbody (?:image|dissatisfaction|appreciation|surveillance|shame|uneasiness|esteem|inflexibility)\b", 6, "身体意象"),
     (r"\bappearance (?:concern|comparison|pressure|ideal|evaluation)\b", 4, "外貌相关心理")],
    [(r"\b(?:eating disorders?|disordered eating|eating pathology|anorexia|bulimia|binge.eating|restrictive eating)\b", 6, "进食障碍／紊乱性进食"),
     (r"\b(?:emotional eating|restrained eating|loss.of.control eating)\b", 4, "进食行为")],
]
_DESIGNS = [
    (r"\b(?:systematic review|meta.analysis|meta analytic)\b", 5, "系统综述／元分析"),
    (r"\b(?:randomi[sz]ed|controlled trial|rct\b)\b", 5, "随机对照或干预试验"),
    (r"\b(?:longitudinal|cohort|prospective|cross.lagged|panel study)\b", 4, "纵向设计"),
    (r"\b(?:psychometric|measurement invariance|validation study|factor analysis|rasch)\b", 4, "心理测量／量表验证"),
    (r"\b(?:qualitative|thematic analysis|interviews|lived experiences)\b", 2, "质性研究"),
    (r"\b(?:cross.sectional|cross.section study)\b", 1, "横断面设计"),
]
_IGNORE = {"the", "and", "for", "with", "in", "of", "to", "a", "an", "or"}


def _match(pattern: str, text: str) -> bool:
    return bool(re.search(pattern, text, flags=re.IGNORECASE))


def _profile(sub: dict, settings: dict) -> dict:
    opts = dict(settings.get("ranking") or {})
    opts.update(sub.get("ranking") or {})
    return opts


def assess(paper: dict, sub: dict, settings: dict) -> tuple[int, list[str]]:
    """Return deterministic rule-based relevance score and grounded reasons."""
    p = paper
    title = clean_text(p.get("title") or "")
    abstract = clean_text(p.get("abstract") or "")
    full = title + "\n" + abstract
    points = 0
    reasons: list[str] = []
    topics = 0
    for group in _TOPIC_GROUPS:
        matches = [(pattern, weight, name) for pattern, weight, name in group if _match(pattern, full)]
        if matches:
            _, weight, name = matches[0]
            points += weight
            topics += 1
            reasons.append(name)
    if topics == 2:
        points += 5
    for pattern, weight, name in _DESIGNS:
        if _match(pattern, full):
            points += weight
            reasons.append(name)
            break

    opts = _profile(sub, settings)
    priority_terms = opts.get("priority_terms", [])
    if not isinstance(priority_terms, list) or any(not isinstance(x, str) for x in priority_terms):
        raise ValueError("ranking.priority_terms 必须是字符串列表")
    for term in priority_terms:
        term = term.strip()
        if term and term.casefold() in full.casefold():
            points += 2 if term.casefold() in title.casefold() else 1
            if len(reasons) < 4:
                reasons.append(f"关注主题：{term}")
            break
    # Title focus is more informative than a tangential abstract mention.
    title_core = sum(bool(_match(group[0][0], title)) for group in _TOPIC_GROUPS)
    points += 3 * title_core
    if not abstract:
        # The absence of an abstract prevents methodological verification.
        points -= 4
    work_kind = publication_kind(p)
    if work_kind == "research_record":
        # Research-data deposits are NOT validated journal articles, even
        # when OpenAlex labels them "article" and the title matches.
        points -= 20
        reasons.append("研究资料存档（非正式论文）")
    elif work_kind == "preprint":
        points -= 3
        reasons.append("预印本（未经核实同行评审）")
    elif work_kind == "other":
        points -= 12
        reasons.append("文献类型待核实")
    if not reasons:
        reasons.append("与检索主题相关；请核对摘要")
    return points, reasons[:4]


def order_records(records: Sequence[dict], sub: dict,
                  settings: dict) -> list[tuple[dict, int | None, list[str]]]:
    """Sort for *reader interest*; never drop or mark articles as sent."""
    opts = _profile(sub, settings)
    if not opts.get("enabled", False):
        return [(r, None, []) for r in records]
    scored = [(r, *assess(r["paper"], sub, settings)) for r in records]
    return sorted(scored, key=lambda item: (
        -item[1],
        # Descending publication date among equal relevance scores.
        -(int(str(item[0]["paper"].get("publication_date") or "").replace("-", ""))
          if str(item[0]["paper"].get("publication_date") or "").replace("-", "").isdigit() else 0),
        str(item[0]["paper"].get("key") or ""),
    ))


def why_read(reasons: list[str]) -> str:
    if not reasons:
        return ""
    return "研究兴趣匹配：" + "、".join(reasons[:3]) + "。仅基于题名／摘要的规则提示，不代表研究质量评价。"


def review_focus(paper: dict, settings: dict, subs: Sequence[dict] = ()) -> int:
    """Title-focused reading priority; not a quality score or exclusion rule."""
    title = clean_text(paper.get("title") or "")
    score = 0
    for group in _TOPIC_GROUPS:
        if any(_match(pattern, title) for pattern, _, _ in group):
            score += 6
    if _match(r"\b(?:eating behavio[u]?rs?|intuitive eating|weight stigma|weight bias|body weight perception)\b", title):
        score += 5
    for profile in [settings, *subs]:
        terms = (profile.get("ranking") or {}).get("priority_terms") or []
        if any(isinstance(t, str) and t.strip() and t.casefold() in title.casefold() for t in terms):
            score += 3
            break
    return score

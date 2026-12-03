"""Transparent, non-filtering topic tags for independently followed scholars.

All authored papers remain in the scholar feed; tags are optional metadata.
No AI classification is claimed. Rules match case-insensitive literal
phrases with word boundaries against article title and abstract. Links to
topic subscriptions are tagged only if the same record was independently
found by that topic. Citation events are labelled against the cited work,
not the unrelated citing-paper title.
"""
from __future__ import annotations

import re


def _text_for_classification(paper: dict) -> str:
    if paper.get("record_type") in {"citation_growth", "citing_work"}:
        return str(paper.get("citation_target_title") or "").casefold()
    return (str(paper.get("title") or "") + "\n" +
            str(paper.get("abstract") or "")).casefold()


def _phrase_found(text: str, phrase: str) -> bool:
    phrase = str(phrase or "").strip().casefold()
    if not phrase:
        return False
    corpus = str(text or "").casefold()
    # Written Chinese/Japanese does not insert whitespace between words, so
    # a Unicode \w boundary incorrectly rejects  身体意象灵活性  for 身体意象.
    # Preserve word boundaries for Latin terms (avoid art matching heart).
    if re.search(r"[\u3400-\u9fff\u3040-\u30ff]", phrase):
        return phrase in corpus
    pattern = r"(?<!\w)" + re.escape(phrase) + r"(?!\w)"
    return bool(re.search(pattern, corpus))


def _tracked_topic_labels(record: dict, followed: dict,
                          subscriptions: list[dict]) -> list[str]:
    """Optional labels for a scholar OR a whole-journal feed; never filter."""
    names = {s["id"]: s["name"] for s in subscriptions
             if s.get("enabled", True) and s.get("mode") in {"query", "both", "multi"}}
    labels: list[str] = []
    for linked_id in followed.get("linked_topics") or []:
        if (linked_id in names and linked_id != followed["id"]
                and linked_id in (record.get("subscriptions") or [])):
            labels.append(names[linked_id])
    corpus = _text_for_classification(record.get("paper") or {})
    for rule in followed.get("topic_tags") or []:
        if any(_phrase_found(corpus, keyword) for keyword in rule.get("keywords") or []):
            labels.append(str(rule["name"]))
    return list(dict.fromkeys(labels))


def scholar_topic_labels(record: dict, scholar: dict,
                         subscriptions: list[dict]) -> list[str]:
    """Backward-compatible scholar classification."""
    return _tracked_topic_labels(record, scholar, subscriptions)


def journal_topic_labels(record: dict, journal: dict,
                         subscriptions: list[dict]) -> list[str]:
    """Complete journal feeds gain labels but retain unrelated articles."""
    return _tracked_topic_labels(record, journal, subscriptions)


def annotate_scholar_topics(state: dict, subscriptions: list[dict]) -> None:
    """Recompute followed topic labels after ALL subscriptions have scanned."""
    tracked = [s for s in subscriptions if s.get("enabled", True)
               and s.get("mode") in {"scholar", "journal"}]
    for record in state.get("papers", {}).values():
        observed = set(record.get("subscriptions") or [])
        for sub in tracked:
            if sub["id"] not in observed:
                continue
            name = ("scholar_topic_tags" if sub["mode"] == "scholar"
                    else "journal_topic_tags")
            tags = record.setdefault(name, {})
            tags[sub["id"]] = _tracked_topic_labels(record, sub, subscriptions)


def labels_for_paper(record: dict, sub: dict,
                     subscriptions: list[dict]) -> list[str] | None:
    """None means unlabelled topic feed; [] means tracked but unclassified."""
    if sub.get("mode") in {"scholar", "journal"}:
        return _tracked_topic_labels(record, sub, subscriptions)
    return None

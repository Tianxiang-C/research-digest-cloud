from datetime import datetime
import json

import pytest

from digest import editorial_priority as priority
from digest import review_digest as review


def record(key, issn="", author="", date="2026-01-01"):
    return {"paper": {"key": key, "issn": issn, "openalex_author_ids": [author],
                      "publication_date": date}, "first_seen": date}


def test_verified_quartile_priority_and_oldest_slot():
    settings = {"editorial_priority": {"enabled": True,
        "quartile_system": "JCR", "quartile_year": 2025,
        "journal_quartiles": {"1234-5678": {"quartile": 1, "system": "JCR",
            "year": 2025, "category": "Psychology", "source": "verified local dataset"}}}}
    oldest = record("old", date="2020-01-01")
    preferred = record("q1", "1234-5678", date="2026-01-01")
    unknown = record("unknown", date="2025-01-01")
    assert priority.reorder([unknown, oldest, preferred], settings, [], {})[:2] == [preferred, oldest]
    assert priority.score(unknown["paper"], settings, set(), {}) == 0


def test_openalex_metrics_and_tracked_author_are_distinct_from_quartiles():
    settings = {"editorial_priority": {"enabled": True}}
    p = {"openalex_author_ids": ["A123"], "openalex_source_id": "S123"}
    assert priority.score(p, settings, {"A123"}, {}) == 5
    assert priority.score(p, settings, set(), {"S123":{"2yr_mean_citedness": 5},
                                               "A123":{"h_index": 40}}) == 3.5


def test_merge_citing_work_with_same_doi_and_preserve_context():
    a = {"key":"a", "doi":"10.1234/test", "title":"Topic", "year":2025,
         "authors":[{"family":"Example"}], "journal":"Example Journal"}
    b = dict(a, key="citing:a:b", record_type="citing_work",
             citation_scholar="Scholar", citation_target_title="Prior work")
    items, events = review.prepare([({}, [a,b], {"papers":[]})])
    assert len(items) == 1 and not events
    assert items[0]["contexts"] == [("Scholar", "Prior work")]
    assert b["record_type"] == "citing_work"


def test_review_rejects_invented_or_omitted_ids():
    items = [{"ref":"R1","note":{"summary":"研究关注身体意象","evidence_level":"摘要级"}},
             {"ref":"R2","note":{"summary":"研究关注进食行为","evidence_level":"摘要级"}}]
    valid = {"sentences":[{"text":"现有研究关注身体意象和进食行为","refs":["R1","R2"]}]}
    assert review.validate(json.dumps(valid), items) == valid
    for refs in [["R1"],["R1","R3"]]:
        with pytest.raises(ValueError):
            review.validate(json.dumps({"sentences":[{"text":"现有研究关注身体意象和进食行为","refs":refs}]}),items)


def test_reference_only_fallback_is_honest_and_one_bibliography():
    p = {"key":"a","title":"Topic","year":2025,"authors":[{"family":"Example"}],
         "apa7":"Example. (2025). Topic.","apa7_html":"Example. (2025). Topic."}
    h,m = review.render_review([({},[p],{"papers":[]})], datetime(2026,1,1),{},
                               title_prefix="日报",use_ai=False)
    assert "综合未生成" in m and "Example，2025" in m
    assert "未据此推断研究结果" in m and m.count("Example. (2025). Topic.") == 1
    assert "参考文献（APA 7）" in h

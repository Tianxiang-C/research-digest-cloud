from datetime import datetime
from copy import deepcopy

import pytest
from digest import brief_editor as ed, science_daily as daily, checkpoint

NOW = datetime(2026, 1, 1)
P = dict(
    key="a",
    title="Trial <test>",
    doi="10.1234/ABC",
    source_type="journal",
    abstract="Two groups took part. The first group scored higher. In contrast, the second group scored lower.",
)


@pytest.fixture
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "dummy")
    monkeypatch.setattr(checkpoint, "CACHE_DIR", tmp_path)
    return {
        "settings": {
            "ai": {"cache_enabled": True},
            "dual_delivery": {"daily_ai_enabled": True},
        }
    }


def fake(prompt, obj, log):
    if prompt == ed.SELECT:
        return dict(
            ids=[2, 3],
            label="Two groups compared",
            headline_zh="组间比较",
            lead="Scores differed.",
            lead_zh="组间得分有差异。",
            context="Two groups",
            zh="第一组得分较高。相比之下，第二组得分较低。",
        )
    if prompt == ed.AUDIT:
        return dict(checks=dict.fromkeys(obj["draft"], "ok"))
    assert prompt == ed.PLAN
    return dict(categories=dict.fromkeys(obj, "learning"))


def test_missing_comparator():
    with pytest.raises(ValueError, match="context_gap"):
        ed.excerpt(P, [1, 3])

    def select(prompt, obj, log):
        if prompt == ed.SELECT:
            return dict(fake(prompt, obj, log), ids=[1, 3])
        if prompt == ed.AUDIT:
            assert obj["draft"]["quotes"] == [P["abstract"]]
            assert "zh" not in obj["draft"]
        return fake(prompt, obj, log)

    result = ed.generate({"S1": P}, lambda _: None, select)
    assert result["approved"]["S1"]["ids"] == [1, 2, 3]
    assert not result["complete"]


def test_cache_doi_and_fallback(config, monkeypatch, tmp_path):
    monkeypatch.setattr(ed, "request", fake)

    def render(p):
        return daily.render(
            [({}, [p, dict(p, key="b", doi="https://doi.org/10.1234/abc")], {})],
            NOW,
            config,
        )

    html, plain = render(P)
    assert (
        html.count("href=") == 1
        and "Trial &lt;test&gt;" in html
        and "参考译文" in plain
    )
    assert config["_science_stats"]["requests"] == 3
    assert render(P) == (html, plain)
    assert (
        config["_science_stats"]["hits"] == 1
        and config["_science_stats"]["requests"] == 0
    )
    next(tmp_path.glob("*.json")).write_text("{")
    render(P)
    assert config["_science_stats"]["requests"] == 3
    render(dict(P, abstract=P["abstract"] + " Later follow-up."))
    assert config["_science_stats"]["requests"] == 3

    def fail(*args):
        raise TimeoutError

    monkeypatch.setattr(ed, "request", fail)
    config["settings"]["ai"]["cache_enabled"] = False
    for p in [P, dict(P, abstract="")]:
        html, plain = render(p)
        assert "Trial &lt;test&gt;" in html and "https://doi.org/10.1234/abc" in plain
        assert "参考译文" not in plain
    assert config["_science_stats"]["requests"] == 0


def test_alias_receipt_and_events():
    state = {
        "papers": {
            "a": dict(paper=P, delivered_to={"x": "2025"}),
            "b": dict(paper=dict(P, key="b", doi="10.1234/abc")),
            "e": dict(paper=dict(P, key="e", record_type="citation_growth")),
        }
    }
    before = deepcopy(state)
    assert list(daily.selection_view(state)["papers"]) == ["e"]
    assert state == before


def test_local_failure_and_routing(config, monkeypatch):
    def partial(prompt, obj, log):
        if prompt == ed.AUDIT:
            return dict(
                checks={
                    f: "ok" if f != "headline_zh" else "causality" for f in obj["draft"]
                }
            )
        if prompt == ed.PLAN:
            raise TimeoutError
        return fake(prompt, obj, log)

    monkeypatch.setattr(ed, "request", partial)
    html, plain = daily.render([({}, [P], {})], NOW, config)
    assert "独立阅读" in html and "组间比较" not in html and "参考译文" in plain
    assert config["_science_stats"]["complete"] == 0
    assert not list(checkpoint.CACHE_DIR.glob("*.json"))


def test_large_message_preserves_plain_and_links():
    stats = {}
    html, plain = daily.format_email(
        {"a": P},
        {"a": dict(category="health", card=dict(quotes=["x" * 100000], lead="Brief"))},
        NOW,
        stats,
    )
    assert stats["compact_html"] and len(html.encode()) < 95000 and "Brief" in html
    assert "x" * 100000 in plain and "https://doi.org/" in html

"""v0.8.8: 60-source-only listings, 8 AI deep reads and fair backlog."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from digest import __main__ as runner
from digest.render import make_section
from digest.state import add_papers, mark_delivered, pending, refresh_backlog

NOW = datetime(2026, 11, 22, 9, 17, tzinfo=ZoneInfo("Asia/Shanghai"))


def make_paper(i, *, abstract=True, source="journal"):
    return {
        "key": f"doi:10.1234/p-{i:03}",
        "doi": f"10.1234/p-{i:03}",
        "title": f"Research paper {i:03}",
        "authors": [{"name": "Researcher A"}],
        "journal": "Body Image",
        "source_type": source,
        "openalex_type": "article",
        "publication_date": "2026-11-21",
        "year": 2026,
        "abstract": ("This public abstract concerns body image research, "
                     "measurement and eating behaviors. " * 3) if abstract else "",
    }


def report_config():
    return {
        "settings": {
            "save_reports": False,
            "max_records_per_digest": 60,
            "max_detailed_papers": 8,
            "max_crossref_lookups_per_digest": 12,
            "brief_excerpt_chars": 200,
            "exclude_non_articles_from_details": True,
            "require_abstract_for_details": True,
            "abstract_enrichment": {"enabled": False},
            "affiliation_enrichment": {"enabled": False},
            "ai": {"synthesis_enabled": False},
        },
        "subscriptions": [
            {"id": "topic", "name": "身体意象与进食行为", "mode": "query",
             "query": '"body image"', "enabled": True},
            {"id": "journal", "name": "Body Image 期刊", "mode": "journal",
             "enabled": True},
        ],
    }


def populate():
    state = {"version": 1, "papers": {}, "last_delivery": {}}
    # 95 + 22 - 4 shared DOIs = 113 genuinely distinct works.
    for i in range(95):
        add_papers(state, "topic", [make_paper(i)], NOW - timedelta(days=1))
    for i in range(91, 113):
        add_papers(state, "journal", [make_paper(i)], NOW - timedelta(days=1))
    return state


def test_sixty_papers_no_more_than_eight_ai_and_twelve_crossref(monkeypatch):
    state = populate()
    cfg = report_config()
    crossref, summarized = [], []
    def enrichment(paper):
        crossref.append(paper["doi"])
        return dict(paper)
    def summarize(sub, papers, *_):
        summarized.extend(p["key"] for p in papers)
        return {
            "overview": "依据可得摘要进行的重点解读。",
            "papers": [
                {"key": p["key"], "summary": "研究概览", "method": "研究方法",
                 "findings": "主要发现", "limitations": "局限"}
                for p in papers
            ],
        }
    monkeypatch.setattr(runner, "enrich_crossref", enrichment)
    monkeypatch.setattr(runner, "apa7", lambda p: "APA Citation of " + p["title"])
    monkeypatch.setattr(runner, "apa7_html", lambda p: "APA Citation of " + p["title"])
    monkeypatch.setattr(runner, "summarize", summarize)
    html, md, batches = runner.create_reports(
        cfg, state, cfg["subscriptions"], NOW)
    flat = [key for _, keys in batches for key in keys]
    assert len(flat) == len(set(flat)) == 60
    assert len(state["papers"]) == 113
    assert len(summarized) == 8 and len(set(summarized)) == 8
    assert len(crossref) <= 12
    assert html.count("class='paper compact'") == 52
    assert md.count("公开摘要原文节选（非 AI 解读）：") == 52
    assert "52 篇简要书目／公开摘要节选" not in md or "8 篇 AI 重点解读" in md
    assert "本订阅另有" in md
    assert all(not r.get("global_delivered_at") for r in state["papers"].values())
    mark_delivered(state, flat, NOW, {"topic", "journal"})
    snapshot = refresh_backlog(state, cfg["subscriptions"], NOW)
    assert snapshot["total_unique_pending"] == 53
    assert snapshot["per_subscription"]["topic"] + snapshot["per_subscription"]["journal"] >= 53
    assert sum(len(pending(state, s["id"])) for s in cfg["subscriptions"]) >= 53


def test_budget_limits_crossref_including_abstract_enrichment(monkeypatch):
    cfg = report_config()
    cfg["settings"]["max_crossref_lookups_per_digest"] = 2
    cfg["settings"]["abstract_enrichment"] = {
        "enabled": True, "max_lookups_per_report": 6,
    }
    cfg["settings"]["max_detailed_papers"] = 2
    cfg["subscriptions"] = cfg["subscriptions"][:1]
    state = {"version": 1, "papers": {}, "last_delivery": {}}
    for i in range(8):
        add_papers(state, "topic", [make_paper(i, abstract=False)], NOW)
    touched = []
    monkeypatch.setattr(runner, "enrich_crossref",
                        lambda p: touched.append(p["doi"]) or p)
    monkeypatch.setattr(runner, "enrich_europe_pmc",
                        lambda p: {**p, "abstract": "Confirmed abstract from exact DOI."})
    monkeypatch.setattr(runner, "apa7", lambda p: "Citation")
    monkeypatch.setattr(runner, "apa7_html", lambda p: "Citation")
    monkeypatch.setattr(runner, "summarize",
                        lambda sub, papers, cfg: {
                            "overview": "Available abstracts",
                            "papers": [{"key": p["key"], "summary": "Overview"}
                                       for p in papers],
                        })
    _, _, batches = runner.create_reports(cfg, state, cfg["subscriptions"], NOW)
    assert len(touched) == 2
    assert len(batches[0][1]) == 8


def test_records_without_ai_use_attributed_excerpt_not_claimed_findings():
    sub = {"id": "topic", "name": "Research", "brief_excerpt_chars": 24}
    paper = make_paper(1)
    paper["apa7"] = "A (2026). Research."
    paper["apa7_html"] = "A (2026). Research."
    html, md = make_section(sub, [paper], {"overview": "", "papers": []})
    assert "公开摘要原文节选（非 AI 解读）" in md
    assert "This public abstract" in md
    assert "…" in md
    assert "**主要发现：**" not in md
    assert "<strong>主要发现：</strong>" not in html
    assert "APA 7" in html
    assert "10.1234/p-001" in md


def test_osf_record_is_citation_only_not_research_abstract():
    sub = {"id": "topic", "name": "Research", "brief_excerpt_chars": 500}
    paper = make_paper(1)
    paper["doi"] = "10.17605/osf.io/project"
    paper["journal"] = "Open Science Framework"
    paper["abstract"] = "This OSF repository contains datasets, not a peer-reviewed paper"
    paper["apa7"] = "Project record"
    paper["apa7_html"] = "Project record"
    html, md = make_section(sub, [paper], {"overview": "", "papers": []})
    assert "This OSF repository contains" not in html
    assert "This OSF repository contains" not in md
    assert "仅列出书目信息" in html


def test_backlog_age_and_duplicate_membership_counts():
    cfg = report_config()
    state = populate()
    result = refresh_backlog(state, cfg["subscriptions"], NOW)
    assert result["total_unique_pending"] == 113
    assert result["per_subscription"] == {"topic": 95, "journal": 22}
    assert result["overlap_memberships"] == 4
    assert result["oldest_pending_days_by_subscription"] == {
        "topic": 1, "journal": 1,
    }

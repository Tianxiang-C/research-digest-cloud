from datetime import datetime
from zoneinfo import ZoneInfo

from digest.citation import apa7
from digest.schedule import anchor_time, is_due
from digest.source import abstract_from_index, normalize_doi, parse_work, query_openalex
from digest.state import add_papers, pending

TZ = ZoneInfo("Asia/Shanghai")


def test_abstract_positions_and_doi():
    assert abstract_from_index({"results": [2], "Research": [0], "new": [1]}) == "Research new results"
    assert normalize_doi("https://doi.org/10.1234/HELLO") == "10.1234/hello"


def test_parse_work():
    raw = {"id": "https://openalex.org/W1", "doi": "https://doi.org/10.20/A", "display_name": "Example",
           "publication_year": 2026, "authorships": [{"author": {"display_name": "Ann Smith"}}],
           "abstract_inverted_index": {"Good": [0], "study": [1]}, "biblio": {"volume": "3"}}
    w = parse_work(raw)
    assert w["key"] == "doi:10.20/a"
    assert w["abstract"] == "Good study"


def test_state_per_subscription():
    state = {"version": 1, "papers": {}, "last_delivery": {}}
    p = {"key": "doi:10.1/example", "publication_date": "2026-11-20", "title": "Example"}
    now = datetime(2026, 11, 20, 9, 15, tzinfo=TZ)
    assert add_papers(state, "a", [p], now) == 1
    assert add_papers(state, "b", [p], now) == 0
    assert len(pending(state, "a")) == 1 and len(pending(state, "b")) == 1
    state["papers"][p["key"]]["delivered_to"]["a"] = now.isoformat()
    # Legacy per-subscription send history is sufficient global proof.
    assert pending(state, "a") == [] and pending(state, "b") == []


def test_weekly_schedule_catchup():
    sub = {"id": "a", "delivery": {"frequency": "weekly", "weekday": "sunday", "time": "09:15"}}
    s = {"last_delivery": {}}
    friday = datetime(2026, 11, 20, 9, 17, tzinfo=TZ)
    sunday = datetime(2026, 11, 22, 9, 17, tzinfo=TZ)
    monday = datetime(2026, 11, 23, 9, 17, tzinfo=TZ)
    assert not is_due(sub, friday, s)
    assert is_due(sub, sunday, s)
    assert anchor_time(sub["delivery"], monday).date().isoformat() == "2026-11-22"
    s["last_delivery"]["a"] = sunday.isoformat()
    assert not is_due(sub, monday, s)


def test_multiple_weekdays_recheck_at_each_selected_day():
    sub = {"id": "a", "delivery": {"frequency": "weekly",
           "weekdays": ["monday", "thursday"], "time": "09:15"}}
    monday = datetime(2026, 11, 23, 9, 17, tzinfo=TZ)
    tuesday = datetime(2026, 11, 24, 9, 17, tzinfo=TZ)
    thursday = datetime(2026, 11, 26, 9, 17, tzinfo=TZ)
    state = {"last_delivery": {}}
    assert is_due(sub, monday, state)
    state["last_delivery"]["a"] = monday.isoformat()
    assert not is_due(sub, tuesday, state)
    assert is_due(sub, thursday, state)
    state["last_delivery"]["a"] = thursday.isoformat()
    assert not is_due(sub, thursday, state)


def test_apa7_has_doi():
    import pytest
    pytest.importorskip("citeproc")
    pytest.importorskip("citeproc_styles")
    paper = {"title": "Research article", "year": 2026,
             "csl_authors": [{"family": "Smith", "given": "Anne"}],
             "journal": "Journal of Studies", "volume": "11", "issue": "2", "pages": "4-9",
             "doi": "10.5555/example"}
    citation = apa7(paper)
    assert "Smith" in citation and "2026" in citation
    assert "https://doi.org/10.5555/example" in citation


def test_openalex_query_constructed():
    class Resp:
        def raise_for_status(self): pass
        def json(self): return {"results": []}
    class Http:
        def __init__(self): self.params = None; self.headers = {}
        def get(self, url, params, timeout):
            self.params = params
            return Resp()
    http = Http()
    results = query_openalex({"mode": "query", "query": '("body image" OR "eating")'},
                             {"lookback_days": 20, "max_scan_pages": 1, "max_papers_per_subscription": 40},
                             now_date := datetime(2026, 11, 20).date(), http)
    assert results == []
    assert http.params["search.title_abstract_keywords"].startswith("(")
    assert "from_publication_date:2026-10-31" in http.params["filter"]


def test_journal_filter_and_intersection():
    class Resp:
        def raise_for_status(self): pass
        def json(self): return {"results": []}
    class Http:
        def __init__(self): self.calls = []; self.headers = {}
        def get(self, url, params, timeout):
            self.calls.append(params)
            return Resp()
    http = Http()
    query_openalex({"mode": "both", "query": '"body image"',
                    "journals": [{"issn": "1740-1445"}, {"issn": "0276-3478"}]},
                   {"lookback_days": 45, "max_scan_pages": 2, "max_papers_per_subscription": 20},
                   datetime(2026, 11, 20).date(), http)
    assert len(http.calls) == 2
    assert all("search.title_abstract_keywords" in x for x in http.calls)
    assert all("primary_location.source.issn" in x["filter"] for x in http.calls)


def test_html_escape_and_summary_sections(monkeypatch):
    import digest.render as render
    monkeypatch.setattr(render, "apa7", lambda p: "Author (2026). Paper. https://doi.org/10.1/abc")
    monkeypatch.setattr(render, "apa7_html", lambda p: "Author (2026). <i>Paper</i>. https://doi.org/10.1/abc")
    sub = {"name": "测试 <SCRIPT>"}
    paper = {"key": "doi:10.1/abc", "title": "<img src=x onerror=alert(1)>",
             "year": 2026, "abstract": "text", "doi": "10.1/abc", "journal": "Paper"}
    ai = {"overview": "本周的研究发现。", "papers": [{"key": "doi:10.1/abc", "summary": "主要研究<相关>问题。",
                                                   "method": "报告了样本。", "findings": "发现显著关联。", "limitations": "摘要未报告。"}]}
    page, md = render.render_digest([(sub, [paper], ai)], datetime(2026, 11, 20, 9, 17, tzinfo=TZ))
    assert "<SCRIPT>" not in page and "&lt;SCRIPT&gt;" in page
    assert "<img src=x onerror" not in page
    assert "本周的研究发现" in page
    assert "10.1/abc" in md


def test_editorial_apa7_formats_dissertations_and_normalizes_volume_prefix():
    import pytest
    pytest.importorskip("citeproc")
    pytest.importorskip("citeproc_styles")
    thesis = {
        "title": "Orthorexia nervosa and related factors",
        "year": 2022,
        "authors": [{"name": "Ilgun Bilekli Bilger"}],
        "journal": "Hacettepe University - AVESIS",
        "openalex_type": "dissertation",
        "source_type": "repository",
        "landing_page": "https://avesis.example.edu.tr/thesis",
        "_editorial_mode": True,
    }
    thesis_ref = apa7(thesis)
    assert "Thesis" in thesis_ref
    assert "Hacettepe University" in thesis_ref
    assert "Hacettepe University - AVESIS" not in thesis_ref

    article = {
        "title": "A longitudinal study",
        "year": 2026,
        "csl_authors": [{"family": "Zhou", "given": "A"}],
        "journal": "Psychology Research and Behavior Management",
        "volume": "Volume 19",
        "doi": "10.5555/volume-test",
        "_editorial_mode": True,
    }
    article_ref = apa7(article)
    assert "Volume 19" not in article_ref
    assert "19" in article_ref


def test_corporate_author_without_given_name_is_not_rendered_with_trailing_comma():
    import pytest
    pytest.importorskip("citeproc")
    pytest.importorskip("citeproc_styles")
    paper = {
        "title": "Translation and evidence synthesis",
        "year": 2026,
        "csl_authors": [{"family": "Cadenza Academic Translations", "given": ""}],
        "journal": "Example Journal",
        "volume": "1",
        "doi": "10.5555/corporate-author",
    }
    citation = apa7(paper)
    assert "Cadenza Academic Translations" in citation
    assert "Cadenza Academic Translations, ." not in citation

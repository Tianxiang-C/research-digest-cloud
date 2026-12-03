"""Publication provenance, exact-DOI abstract metadata, and report safeguards."""
from __future__ import annotations

import json
from datetime import datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from digest import __main__ as runner
from digest.citation import apa7
from digest.metadata import clean_text
from digest.publication import eligible_for_details, publication_kind
from digest.source import parse_work, enrich_crossref, enrich_europe_pmc


def _paper(doi, title="Body image and disordered eating", journal="Body Image",
           abstract="", date="2026-11-20"):
    return {"key": "doi:" + doi, "doi": doi, "title": title,
            "journal": journal, "year": 2026,
            "publication_date": date, "abstract": abstract,
            "authors": [{"name": "Example Researcher"}]}


def _record(paper):
    return {"paper": paper, "subscriptions": ["test"], "delivered_to": {},
            "first_seen": "2026-11-20T00:00:00+08:00"}


def test_classifies_repository_osf_and_researchgate_not_formal_journal():
    osf = _paper("10.17605/osf.io/35wnv", journal="Open Science Framework",
                 abstract="This repository contains scripts and data.")
    osf["openalex_type"] = "article"
    assert publication_kind(osf) == "research_record"
    assert not eligible_for_details(osf, {})
    rg = _paper("10.13140/rg.2.2.34482.57283", journal="")
    assert publication_kind(rg) == "research_record"
    assert not eligible_for_details(rg, {})
    journal = _paper("10.1016/j.bodyim.2026.102214")
    assert publication_kind(journal) == "journal_article"
    assert eligible_for_details(journal, {})
    preprint = _paper("10.31219/osf.io/abcd", journal="PsyArXiv")
    preprint["openalex_type"] = "preprint"
    assert publication_kind(preprint) == "preprint"
    assert not eligible_for_details(preprint, {})
    assert eligible_for_details(preprint, {"allow_preprints_for_details": True})
    editorial = _paper("10.1000/editorial", journal="Example Journal")
    editorial["openalex_type"] = "editorial"
    assert publication_kind(editorial) == "other"
    conference = _paper("10.1000/proceedings", journal="Example Proceedings")
    conference["crossref_type"] = "proceedings-article"
    assert publication_kind(conference) == "other"


def test_parse_openalex_retains_type_and_primary_source_provenance():
    paper = parse_work({
        "id": "https://openalex.org/W123",
        "doi": "https://doi.org/10.1234/abc",
        "type": "preprint", "raw_type": "posted-content",
        "title": "Body image <sup>2</sup>",
        "primary_location": {
            "source": {"display_name": "PsyArXiv", "type": "repository"}},
        "abstract_inverted_index": {"Body": [0], "image": [1]},
    })
    assert paper["openalex_type"] == "preprint"
    assert paper["raw_type"] == "posted-content"
    assert paper["source_type"] == "repository"
    assert paper["abstract_source"] == "OpenAlex"


def test_crossref_jats_abstract_fills_only_when_source_missing():
    msg = {
        "DOI": "10.1016/j.bodyim.2026.102214",
        "type": "journal-article",
        "abstract": '<jats:abstract><jats:p>The study involved a randomized '
                    'trial of body image and eating behaviors in adult women.'
                    '</jats:p><jats:p>Groups differed in treatment setting.'
                    '</jats:p></jats:abstract>',
        "title": ["Body image <scp>ACT</scp> intervention"],
    }
    class HTTP:
        def get(self, *a, **kw):
            return SimpleNamespace(
                status_code=200, raise_for_status=lambda: None,
                json=lambda: {"message": msg})
    original = _paper(msg["DOI"])
    out = enrich_crossref(original, http=HTTP())
    assert original["abstract"] == ""
    assert "Groups differed" in out["abstract"]
    assert "women. Groups" in out["abstract"]
    assert out["abstract_source"] == "Crossref"
    assert out["crossref_type"] == "journal-article"
    assert out["title"] == "Body image ACT intervention"
    existing = _paper(msg["DOI"], abstract="An existing OpenAlex abstract.")
    assert enrich_crossref(existing, http=HTTP())["abstract"] == existing["abstract"]


def test_crossref_author_affiliations_are_retained():
    msg = {"DOI": "10.1234/paper", "author": [
        {"given": "Alice", "family": "Wang",
         "affiliation": [{"name": "University of Test"}, {"name": "Institute B"}]},
        {"given": "Bo", "family": "Li", "affiliation": [{"name": "Institute B"}]}]}
    class HTTP:
        def get(self, *args, **kwargs):
            return SimpleNamespace(status_code=200, raise_for_status=lambda: None,
                                   json=lambda: {"message": msg})
    p = _paper("10.1234/paper")
    out = enrich_crossref(p, http=HTTP())
    assert out["affiliations"] == ["University of Test", "Institute B"]
    assert out["authors"] == p["authors"]


def test_europe_pmc_affiliation_with_existing_abstract():
    doi = "10.1234/testaffil"
    class HTTP:
        def get(self, *args, **kwargs):
            return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {
                "resultList": {"result": [{"doi": doi, "authorList": {"author": [
                    {"fullName": "A B", "affiliation": "Affiliation X"}]}}]}})
    p = _paper(doi, abstract="An already verified abstract")
    out = enrich_europe_pmc(p, http=HTTP())
    assert out["abstract"] == p["abstract"]
    assert out["affiliations"] == ["Affiliation X"]


def test_crossref_rejects_doi_mismatch_before_overwriting():
    class HTTP:
        def get(self, *a, **kw):
            return SimpleNamespace(status_code=200, raise_for_status=lambda: None,
                json=lambda: {"message": {
                    "DOI": "10.9999/not-the-paper",
                    "title": ["Incorrect metadata"],
                    "abstract": "This abstract belongs to an unrelated record."}})
    original = _paper("10.1234/correct", title="Original title")
    assert enrich_crossref(original, http=HTTP())["title"] == "Original title"


def test_europe_pmc_exact_doi_only_and_source_provenance():
    doi = "10.1016/j.bodyim.2026.102214"
    seen = []
    class HTTP:
        def get(self, url, *, params, timeout):
            seen.append((url, params))
            return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {
                "resultList": {"result": [
                    {"doi": "10.9999/unrelated", "abstractText": "Wrong " * 100},
                    {"doi": doi.upper(), "abstractText":
                     "<h4>Methods</h4> Participants were randomly assigned "
                     "to several intervention groups. Outcomes were assessed "
                     "at multiple time points, without making causal claims."},
                ]}})
    out = enrich_europe_pmc(_paper(doi), http=HTTP())
    assert out["abstract_source"] == "Europe PMC"
    assert "Participants were randomly assigned" in out["abstract"]
    assert seen[0][1]["query"] == 'DOI:"' + doi + '"'
    assert seen[0][1]["resultType"] == "core"


def test_europe_pmc_never_accepts_fuzzy_title_only_match():
    class HTTP:
        def get(self, url, *, params, timeout):
            return SimpleNamespace(raise_for_status=lambda: None,
                                   json=lambda: {"resultList": {"result": [{
                                       "doi": "10.1234/other",
                                       "title": "Body image and disordered eating",
                                       "abstractText": "Made up " * 100}]}})
    assert enrich_europe_pmc(_paper("10.1016/j.bodyim.2026.102214"),
                             http=HTTP()).get("abstract") == ""


def test_metadata_cleaner_merges_superscript_and_jats_paragraphs():
    assert clean_text("BMI > 27 kg/m <sup>2</sup>") == "BMI > 27 kg/m²"
    assert clean_text("<jats:p>First.</jats:p><jats:p>Second.</jats:p>") == "First. Second."


def test_article_number_not_repeated_as_duplicate_page_range():
    p = _paper("10.3390/jcm15228902", title="Body image and disordered eating")
    p["pages"] = "8902"
    p["last_page"] = "8902"
    p["article_number"] = "8902"
    cite = apa7(p)
    assert "8902-8902" not in cite
    assert "8902–8902" not in cite
    assert "8902" in cite


def test_crossref_literal_creator_preserved_in_citation():
    p = _paper("10.1234/literal")
    p["csl_authors"] = [{"literal": "Study Consortium"}]
    cite = apa7(p)
    assert "Study Consortium" in cite
    assert "Unknown author" not in cite


def test_report_bounded_recovery_reranks_and_preserves_osf_in_appendix(tmp_path, monkeypatch):
    target = _paper("10.1016/j.bodyim.2026.102214",
                    "Three-arm randomized trial of body image and eating pathology",
                    abstract="", date="2026-11-21")
    normal = _paper("10.1234/normal",
                    "Body image and disordered eating in adults",
                    abstract="This peer-reviewed journal article reports "
                             "a cross-sectional study and measured symptoms.",
                    date="2026-11-20")
    osf = _paper("10.17605/osf.io/35wnv",
                 "Body image inflexibility and disordered eating - a cross-sectional study",
                 journal="Open Science Framework",
                 abstract="This OSF repository contains analysis syntax, data dictionary, "
                          "and documentation, not an article.",
                 date="2026-11-19")
    state = {"version": 1, "last_scan_date": "2026-11-20",
             "last_delivery": {}, "papers": {p["key"]: _record(p)
                                           for p in [osf, normal, target]}}
    cfg = {"settings": {"max_detailed_papers": 2, "save_reports": False,
                        "email_empty_digests": False,
                        "exclude_non_articles_from_details": True,
                        "require_abstract_for_details": True,
                        "abstract_enrichment": {"enabled": True,
                                                "max_lookups_per_report": 1},
                        "ai": {"synthesis_enabled": False}},
           "subscriptions": []}
    sub = {"id": "test", "name": "身体意象与进食行为",
           "ranking": {"enabled": True}}

    calls = {"crossref": [], "europe": []}
    def crossref(p):
        calls["crossref"].append(p["doi"])
        return p
    def europe(p):
        calls["europe"].append(p["doi"])
        return {**p, "abstract": "This study randomly assigned participants "
                "to three groups and compared body image-related outcomes.",
                "abstract_source": "Europe PMC"}

    monkeypatch.setattr(runner, "enrich_crossref", crossref)
    monkeypatch.setattr(runner, "enrich_europe_pmc", europe)
    monkeypatch.setattr(runner, "apa7", lambda p: "Citation")
    monkeypatch.setattr(runner, "apa7_html", lambda p: "Citation")
    seen = []
    def summarize(s, ps, c):
        seen.extend(p["key"] for p in ps)
        return {"overview": "两项研究具有不同研究设计。",
                "papers": [{"key": p["key"], "summary": "概览", "method": "设计",
                            "findings": "发现", "limitations": "局限"}
                           for p in ps]}
    monkeypatch.setattr(runner, "summarize", summarize)
    dest = tmp_path / "state.json"
    html, md, sent = runner.create_reports(cfg, state, [sub],
        datetime(2026, 11, 21, 12, tzinfo=ZoneInfo("Asia/Shanghai")),
        state_path=dest)

    assert len(calls["europe"]) == 1
    assert calls["europe"] == ["10.1016/j.bodyim.2026.102214"]
    assert target["key"] in seen
    assert normal["key"] in seen
    assert osf["key"] not in seen
    assert "研究资料或仓库记录（非正式论文）" in md
    assert "摘要来源：Europe PMC" in md
    assert "OSF repository" not in html  # no raw abstract displayed
    assert len(sent[0][1]) == 3
    saved = json.loads(dest.read_text())
    assert saved["last_delivery"] == {}
    assert saved["papers"][target["key"]]["paper"]["abstract_source"] == "Europe PMC"

    # The next same-day preview must not make the same Europe PMC request.
    calls["europe"].clear()
    runner.create_reports(cfg, state, [sub],
        datetime(2026, 11, 21, 12, 30, tzinfo=ZoneInfo("Asia/Shanghai")),
        state_path=dest)
    assert calls["europe"] == []



def test_only_osf_records_show_appendix_without_fake_research_summary(monkeypatch):
    osf = _paper("10.17605/osf.io/archive",
                 "Repository of body image analysis syntax",
                 journal="Open Science Framework",
                 abstract="This archive contains scripts and a code book.")
    state = {"version": 1, "last_scan_date": None,
             "last_delivery": {}, "papers": {osf["key"]: _record(osf)}}
    cfg = {"settings": {"max_detailed_papers": 8,
                        "save_reports": False,
                        "require_abstract_for_details": True,
                        "exclude_non_articles_from_details": True}}
    sub = {"id": "test", "name": "身体意象"}
    monkeypatch.setattr(runner, "enrich_crossref", lambda p: p)
    monkeypatch.setattr(runner, "apa7", lambda p: "Repository metadata.")
    monkeypatch.setattr(runner, "apa7_html", lambda p: "Repository metadata.")
    monkeypatch.setattr(runner, "summarize",
                        lambda *a: (_ for _ in ()).throw(
                            AssertionError("No research claims from archive-only items")))
    html, md, deliveries = runner.create_reports(
        cfg, state, [sub],
        datetime(2026, 11, 21, tzinfo=ZoneInfo("Asia/Shanghai")))
    assert "没有满足来源类型与可核对摘要条件" in md
    assert "资料说明级" in md
    assert "摘要级 · 重点解读" not in md
    assert deliveries == [("test", [osf["key"]])]
    assert state["last_delivery"] == {}


def test_preview_small_prefers_journal_with_abstract_to_archive(monkeypatch):
    osf = _paper("10.17605/osf.io/archive",
                 "A repository for body image and disordered eating",
                 journal="Open Science Framework",
                 abstract="This repository contains research scripts.")
    journal = _paper("10.1234/study",
                     "Body image and disordered eating in adults",
                     abstract="This article used a cross-sectional survey of adult participants.")
    records = [_record(osf), _record(journal)]
    state = {"version": 1, "last_scan_date": None,
             "last_delivery": {}, "papers": {}}
    cfg = {"settings": {
        "max_detailed_papers": 1, "save_reports": False,
        "require_abstract_for_details": True,
        "exclude_non_articles_from_details": True,
        "ranking": {"enabled": False},
    }}
    sub = {"id": "test", "name": "Test topic"}
    monkeypatch.setattr(runner, "pending", lambda *a: records)
    monkeypatch.setattr(runner, "enrich_crossref", lambda p: p)
    monkeypatch.setattr(runner, "apa7", lambda p: "APA")
    monkeypatch.setattr(runner, "apa7_html", lambda p: "APA")
    seen = []
    monkeypatch.setattr(runner, "summarize",
                        lambda sub, papers, cfg: (
                            seen.extend([p["key"] for p in papers]) or
                            {"overview": "One study", "papers": []}))
    runner.create_reports(cfg, state, [sub],
        datetime(2026, 11, 21, tzinfo=ZoneInfo("Asia/Shanghai")),
        preview_sample_size=1)
    assert seen == [journal["key"]]

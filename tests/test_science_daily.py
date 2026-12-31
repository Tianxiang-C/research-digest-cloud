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


@pytest.mark.parametrize(
    "repair,status,accepted",
    [
        ("第一组得分较高，第二组较低。", "ok", True),
        ("增加了999人。", "ok", False),
        ("第一组得分较高。", "scope", False),
    ],
)
def test_scoped_repair(config, monkeypatch, repair, status, accepted):
    def send(prompt, obj, log):
        result = fake(prompt, obj, log)
        if prompt == ed.AUDIT:
            result["checks"].update(zh="scope", repair_zh=status)
            result["repair_zh"] = repair
        return result

    monkeypatch.setattr(ed, "request", send)
    body, _ = daily.render([({}, [P], {})], NOW, config)
    assert ("参考译文" in body) == accepted
    assert "摘要原句" in body and "999" not in body
    stats = config["_science_stats"]
    assert stats["requests"] == 3 and stats["translation_checks"]["audit_scope"] == 1
    assert stats["complete"] == int(accepted)


def test_missing_translation_repaired_only_after_quote_approval():
    def send(prompt, obj, log):
        result = fake(prompt, obj, log)
        if prompt == ed.SELECT:
            result.pop("zh")
        if prompt == ed.AUDIT:
            result["checks"].update(repair_zh="ok", quotes=decision)
            result["repair_zh"] = "第一组得分较高，第二组较低。"
        return result

    for decision in ("ok", "omission"):
        card = ed.generate({"S1": P}, lambda _: None, send)["approved"]["S1"]
        assert ("zh" in card) == (decision == "ok")


def test_recover_exact_sources_limit_cache(config, monkeypatch):
    from digest import abstract_recovery as ar
    from types import SimpleNamespace

    config["settings"]["abstract_enrichment"] = dict(
        enabled=True, max_lookups_per_report=3
    )
    papers = {
        str(i): dict(P, key=str(i), doi=f"10.1234/{i}", abstract="") for i in range(4)
    }
    original = deepcopy(papers)
    calls = []

    def get(self, url, **kw):
        calls.append(url)
        if "params" not in kw:
            if url.endswith("2"):
                raise TimeoutError
            return SimpleNamespace(
                status_code=200,
                json=lambda: dict(
                    message={"DOI": "10.1234/0", "abstract": P["abstract"]}
                ),
            )
        return SimpleNamespace(
            status_code=200,
            json=lambda: dict(
                resultList=dict(
                    result=[dict(doi="10.1234/1", abstractText=P["abstract"])]
                )
            ),
        )

    monkeypatch.setattr(ar.requests.Session, "get", get)

    def pubmed(dois, http):
        assert dois == ["10.1234/2"]
        return {dois[0]: dict(doi=dois[0], abstract=P["abstract"])}

    monkeypatch.setattr(ar, "fetch_pubmed_metadata", pubmed)
    ar.recover(papers, config["settings"], {})
    assert [p.get("abstract_source") for p in papers.values()] == [*ar.PROVIDERS, None]
    assert len(calls) == 5
    ar.recover(dict(list(original.items())[:3]), config["settings"], {})
    assert len(calls) == 5
    stats = {}
    config["settings"]["abstract_enrichment"]["enabled"] = False
    ar.recover(original, config["settings"], stats)
    assert not stats and not any(p["abstract"] for p in original.values())


def test_english_catalog_cap_evidence_and_cache(config, monkeypatch):
    config["settings"]["_catalog"] = dict(journals=[], terms=[])

    def provider(prompt, obj, log):
        if prompt == ed.EN_SELECT:
            return dict(
                label="Group differences",
                lead="Scores differed.",
                ids=[1, 3],
                terms=[
                    dict(en="first group", zh="第一组"),
                    dict(en="second group", zh="错误"),
                    dict(en="absent", zh="幻觉"),
                ],
            )
        if prompt == ed.EN_AUDIT:
            assert obj["draft"]["quotes"] == [P["abstract"]]
            assert len(obj["draft"]["terms"]) == 2
            return dict(
                checks=dict(label="ok", lead="ok", quotes="ok", terms=["ok", "term"])
            )
        assert prompt == ed.PLAN
        return dict(categories=dict.fromkeys(obj, "learning"))

    monkeypatch.setattr(ed, "request", provider)
    rows = [dict(P, key=str(i), doi=f"10.1234/{i}") for i in range(15)]
    result = daily.render([({}, rows, {})], NOW, config)
    for body in result:
        assert body.count("Original excerpt") == 6 and body.count("Key terms ·") == 6
        assert "第一组" in body and "错误" not in body and "幻觉" not in body
    assert result[0].count("href=") == 15
    assert config["_science_stats"]["requests"] == 13
    assert daily.render([({}, rows, {})], NOW, config) == result
    assert (
        config["_science_stats"]["hits"] == 6
        and config["_science_stats"]["requests"] == 0
    )
    assert daily.fingerprint(P, True) != daily.fingerprint(P)


def test_english_missing_terms_not_auto_approved():
    def provider(prompt, obj, log):
        if prompt == ed.EN_SELECT:
            return dict(
                label="Comparison",
                lead="Scores differed.",
                ids=[2, 3],
                terms=[dict(en="first group", zh="第一组")],
            )
        if prompt == ed.EN_AUDIT:
            return dict(checks=dict(label="ok", lead="ok", quotes="ok", terms="ok"))
        return {}

    state = ed.generate({"S1": P}, lambda _: None, provider, english_first=True)
    assert state["approved"]["S1"]["quotes"] and "terms" not in state["approved"]["S1"]
    assert not state["complete"]


def test_chinese_keywords_require_source_and_independent_audit(config, monkeypatch):
    config["settings"]["_catalog"] = dict(journals=[], terms=[])
    paper = dict(
        P, abstract="Chinese adolescents took part. The first group scored higher."
    )

    def provider(prompt, obj, log):
        if prompt == ed.EN_SELECT:
            return dict(
                label="Group differences",
                lead="The first group scored higher.",
                ids=[2],
                terms=[dict(en="first group", zh="第一组")],
                keywords=[
                    dict(group="sample", id=1, zh="中国青少年"),
                    dict(group="sample", id=1, zh="男性"),
                    dict(group="sample", id=1, zh="999人"),
                    dict(group="finding", id=2, zh="第一组得分更高"),
                ],
            )
        if prompt == ed.EN_AUDIT:
            assert len(obj["draft"]["keywords"]) == 3
            assert (
                obj["draft"]["keywords"][0]["evidence"]
                == "Chinese adolescents took part."
            )
            checks = dict.fromkeys(obj["draft"], "ok")
            return dict(
                checks=dict(checks, terms=["ok"], keywords=["ok", "scope", "ok"])
            )
        return dict(categories={"S1": "learning"})

    monkeypatch.setattr(ed, "request", provider)
    result = daily.render([({}, [paper], {})], NOW, config)
    for body in result:
        assert "样本 · 中国青少年" in body and "发现 · 第一组得分更高" in body
        assert "男性" not in body and "999人" not in body
    assert config["_science_stats"]["requests"] == 3
    assert daily.render([({}, [paper], {})], NOW, config) == result
    assert config["_science_stats"]["hits"] == 1


def test_finding_keyword_preserves_explicit_person_levels():
    evidence = "Symptoms were associated with scores at both within-person and between-person levels."
    record = dict(group="finding", id=1, zh="症状与得分相关")
    for text in (record["zh"], "个体内症状与得分相关", "个体间症状与得分相关"):
        with pytest.raises(ValueError, match="level"):
            ed.keyword(dict(record, zh=text), [evidence], evidence)
    qualified = dict(record, zh="个体内及个体间症状均与得分相关")
    assert ed.keyword(qualified, [evidence], evidence) == qualified
    assert (
        ed.keyword(dict(record, group="variables"), [evidence], evidence)["group"]
        == "variables"
    )


def test_audit_can_keep_evidence_when_ranking_language_is_rejected():
    def send(prompt, obj, log):
        if prompt == ed.EN_SELECT:
            assert ed.EN_RANK_QUALIFIERS in prompt
            return dict(
                label="Group differences",
                ids=[2, 3],
                lead="One group was clearly superior.",
                terms=[dict(en="first group", zh="第一组")],
            )
        if prompt == ed.EN_AUDIT:
            assert ed.EN_RANK_QUALIFIERS in prompt
            return dict(
                checks=dict(label="ok", quotes="ok", lead="scope", terms=["ok"])
            )
        return dict(categories={"S1": "learning"})

    result = ed.generate({"S1": P}, lambda _: None, send, english_first=True)
    card = result["approved"]["S1"]
    assert "lead" not in card and card["quotes"] and card["terms"]
    assert dict(stage="audit", field="lead", reason="scope") in result["history"]["S1"]


@pytest.mark.parametrize("valid", [True, False])
def test_english_audit_repairs_remain_local(monkeypatch, valid):
    paper = dict(
        P,
        abstract=(
            "The first group scored higher at within-person and between-person levels. "
            "The two estimates were imprecise."
        ),
    )
    calls = []

    def send(prompt, obj, log):
        calls.append(prompt)
        if prompt == ed.EN_SELECT:
            return dict(
                label="Group differences",
                lead="The first group was clearly superior.",
                ids=[1, 2],
                terms=[dict(en="first group", zh="第一组")],
                keywords=[
                    dict(group="variables", id=1, zh="组间得分"),
                    dict(group="finding", id=1, zh="第一组得分较高"),
                ],
            )
        if prompt == ed.EN_AUDIT:
            assert obj["draft"]["keywords"][1]["needs_level_repair"] is True
            return dict(
                checks=dict(
                    label="ok",
                    quotes="ok",
                    lead="scope",
                    terms=["ok"],
                    keywords=["ok", "level"],
                ),
                repairs=dict(
                    lead=dict(
                        text=(
                            "The first group scored higher, with uncertainty."
                            if valid
                            else "The first group included 999 people."
                        ),
                        check="ok",
                    ),
                    keywords={
                        "1": dict(text="不应覆盖变量", check="ok"),
                        "2": dict(
                            text=(
                                "第一组在个体内及个体间得分较高"
                                if valid
                                else "第一组个体内得分较高"
                            ),
                            check="ok",
                            id=2,
                        ),
                    },
                    quotes=dict(text="Do not replace evidence.", check="ok"),
                ),
            )
        return dict(categories={"S1": "learning"})

    result = ed.generate({"S1": paper}, lambda _: None, send, english_first=True)
    card = result["approved"]["S1"]
    assert calls == [ed.EN_SELECT, ed.EN_AUDIT, ed.PLAN]
    assert card["quotes"] == [paper["abstract"]]
    assert card["keywords"][0] == dict(group="variables", id=1, zh="组间得分")
    if valid:
        assert card["lead"].endswith("with uncertainty.")
        assert card["keywords"][1] == dict(
            group="finding", id=1, zh="第一组在个体内及个体间得分较高"
        )
        assert {
            e["field"]
            for e in result["history"]["S1"]
            if e["stage"] == "repair" and e["reason"] == "accepted"
        } == {"lead", "keywords"}
    else:
        assert "lead" not in card and len(card["keywords"]) == 1
        assert result["accepted"] == ["S1"] and not result["complete"]


def test_malformed_keyword_verdicts_cannot_authorize_repairs():
    paragraph = "An association was observed at the within-person level."
    tags = [dict(group="finding", id=1, zh="观察到关联", needs_level_repair=True)]
    repairs = {"1": dict(text="观察到个体内关联", check="ok")}
    notes = []
    assert (
        ed.reviewed_keywords(
            tags, [], repairs, [paragraph], paragraph, lambda *x: notes.append(x)
        )
        == []
    )
    assert notes == [("audit", "keywords", "unverified")]


def test_repaired_lead_accepts_equivalent_hyphenated_count_only():
    repair = dict(check="ok", text="The review included 29 trials.")
    assert (
        ed.repair_lead(repair, dict(abstract="Twenty-nine trials were included."))
        == repair["text"]
    )
    assert ed.repair_lead(
        dict(repair, text="Twenty-nine trials were included."),
        dict(abstract="The review included 29 trials."),
    ).startswith("Twenty-nine")
    for source in (
        "Twenty-eight trials were included.",
        "One hundred and twenty-nine trials were included.",
    ):
        with pytest.raises(ValueError, match="number"):
            ed.repair_lead(repair, dict(abstract=source))


def test_citation_email_has_citing_and_cited_links_without_an_ai_request(
    config, monkeypatch
):
    p = dict(
        P,
        key="citing:W12:W34",
        record_type="citing_work",
        title="A citing <article>",
        citation_work_id="W12",
        citation_target_title="Earlier <study>",
        publication_date="2026-01-01",
        citing_paper_publication_date="2025-12-30",
    )

    def unexpected(*args):
        pytest.fail("citation details should not require generation")

    monkeypatch.setattr(ed, "request", unexpected)
    html, plain = daily.render([({}, [p], {})], NOW, config)
    assert "https://openalex.org/W12" in html and "https://doi.org/10.1234/abc" in html
    assert "Earlier &lt;study&gt;" in html and "A citing &lt;article&gt;" in html
    assert "发表 2025-12-30" in plain and "引用了 Earlier <study>" in plain
    assert config["_science_stats"]["works"] == 0
    assert config["_science_stats"]["requests"] == 0

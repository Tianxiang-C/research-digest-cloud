import json
from datetime import date
import pytest
from digest import catalog
from digest.dual_delivery import select_daily

J = dict(
    name="Example",
    issn="1234-5679",
    aliases=["1234-5679", "0000-0000"],
    tier=1,
    europe=True,
)
SPEC = dict(target="j", journals=[J], terms=["test concept"])
SUB = [dict(id="j", mode="journal"), dict(id="k", mode="query")]


def test_attach(tmp_path):
    cfg = dict(subscriptions=SUB, settings={})
    p = tmp_path / "catalog.json"
    catalog.attach(cfg, p)
    assert not cfg["settings"]
    p.write_text(json.dumps(SPEC))
    catalog.attach(cfg, p)
    assert cfg["settings"]["_catalog"] == SPEC
    assert catalog.match(dict(issn="0000-0000"), SPEC) == J
    assert not catalog.match(dict(issn="4444-4444", journal="Example"), SPEC)
    p.write_text(json.dumps(SPEC).replace("1234-5679", "1234-5671"))
    with pytest.raises(ValueError):
        catalog.attach(cfg, p)


def test_cap_aliases_and_events():
    papers = {}

    def add(k, doi, **kw):
        p = dict(key=k, doi=doi, title="Test", source_type="journal", **kw)
        papers[k] = dict(paper=p, first_seen="2026-01-01", subscriptions=["j", "k"])

    add("a", "10.1234/a", issn=J["issn"])
    add("b", "https://doi.org/10.1234/A", issn=J["issn"], abstract="Text")
    add("c", "10.1234/c")
    add("x", "10.1234/x", issn=J["issn"], is_retracted=True)
    add("d", "10.1234/a", record_type="citation_growth")
    settings = dict(_catalog=SPEC, dual_delivery=dict(review_daily_max_papers=2))
    out = select_daily(dict(papers=papers), SUB, 3, settings)
    assert [r["paper"]["key"] for q in out.values() for r in q] == ["b", "c", "d"]


def test_online(monkeypatch):
    raw = {
        "type": "journal-article",
        "DOI": "10.1234/abc",
        "title": ["Test"],
        "ISSN": ["0000-0000"],
        "published-online": {"date-parts": [[2026, 1, 5]]},
    }

    def get(http, url, params, timeout):
        if "query" in params:
            raise TimeoutError
        assert "from-online-pub-date:" in params["filter"]
        items = [
            raw,
            raw,
            dict(raw, ISSN=["5555-5555"]),
            dict(
                raw,
                DOI="10.1234/z",
                **{"published-online": {"date-parts": [[2026, 1]]}}
            ),
        ]
        return dict(message=dict(items=items))

    monkeypatch.setattr(catalog, "_get", get)
    assert [
        p["first_online_date"] for p in catalog.online(SPEC, date(2026, 1, 6), None)
    ] == ["2026-01-05"]


def test_electronic_date(monkeypatch):
    raw = dict(
        doi="10.1234/test",
        source="MED",
        title="Test",
        journalInfo=dict(journal=dict(issn=J["issn"], title="Example")),
        firstPublicationDate="2026-02-01",
        electronicPublicationDate="2026-01-03",
    )
    monkeypatch.setattr(
        catalog,
        "_get",
        lambda *a, **kw: dict(
            resultList=dict(
                result=[raw, dict(raw, doi="10.1234/m", electronicPublicationDate="")]
            )
        ),
    )
    assert [
        p["publication_date"] for p in catalog.europe(SPEC, date(2026, 1, 6), None)
    ] == ["2026-01-03"]

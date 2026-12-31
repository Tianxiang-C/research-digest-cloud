"""v0.9.0: dual receipts, opt-in, dedupe, failure safety and AI caps."""
from copy import deepcopy
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from digest import __main__ as runner
from digest import dual_delivery as dual
from digest.settings import load_config
from digest.state import add_papers, pending, global_delivery_at, save_state

TZ = ZoneInfo("Asia/Shanghai")
SUNDAY = datetime(2026, 11, 22, 10, 17, tzinfo=TZ)
MONDAY = datetime(2026, 11, 23, 9, 17, tzinfo=TZ)


def paper(i, *, abstract=True):
    return {
        "key": f"doi:10.1234/dual-{i}",
        "doi": f"10.1234/dual-{i}",
        "title": f"Body image paper {i}",
        "authors": [{"name": "Researcher A"}],
        "journal": "Body Image",
        "year": 2026,
        "publication_date": "2026-11-20",
        "openalex_type": "article",
        "source_type": "journal",
        "abstract": "The study examines body image and eating pathology." if abstract else "",
    }


def setup(n=20):
    subs = [
        {"id": "topic", "name": "Body image", "enabled": True,
         "mode": "query", "query": "\"body image\"",
         "delivery": {"frequency": "weekly", "weekday": "sunday",
                      "time": "09:15"},
         "ranking": {"enabled": False}},
        {"id": "journal", "name": "Body Image journal", "enabled": True,
         "mode": "journal",
         "journals": [{"name": "Body Image", "issn": "1740-1445"}],
         "delivery": {"frequency": "weekly", "weekday": "sunday",
                      "time": "09:15"},
         "ranking": {"enabled": False}},
    ]
    state = {"version": 1, "papers": {}, "last_delivery": {}}
    for i in range(n):
        add_papers(state, "topic", [paper(i)], SUNDAY - timedelta(days=1))
        if i % 3 == 0:
            add_papers(state, "journal", [paper(i)], SUNDAY - timedelta(days=1))
    cfg = {"settings": {
        "delivery_strategy": "dual",
        "save_reports": False,
        "require_abstract_for_details": True,
        "exclude_non_articles_from_details": True,
        "affiliation_enrichment": {"enabled": False},
        "abstract_enrichment": {"enabled": False},
        "max_crossref_lookups_per_digest": 0,
        "ai": {"synthesis_enabled": False},
        "dual_delivery": {
            "daily_time": "09:15",
            "daily_max_records": 10,
            "weekly_weekday": "sunday",
            "weekly_time": "10:15",
            "weekly_max_detailed_papers": 8,
            "weekly_lookback_days": 7,
            "brief_excerpt_chars": 80,
        },
    }, "subscriptions": subs}
    return cfg, state, subs


def test_legacy_config_defaults_off_and_validates_bad_dual_config(tmp_path):
    cfg, state, subs = setup()
    cfg["settings"]["delivery_strategy"] = "legacy"
    file = tmp_path / "cfg.yaml"
    import yaml
    file.write_text(yaml.safe_dump(cfg, allow_unicode=True))
    assert load_config(file)["settings"]["delivery_strategy"] == "legacy"
    for broken in (
        {"delivery_strategy": "surprise"},
        {"dual_delivery": {"daily_time": "25:00"}},
        {"dual_delivery": {"weekly_max_detailed_papers": 9}},
    ):
        altered = deepcopy(cfg)
        altered["settings"].update(broken)
        file.write_text(yaml.safe_dump(altered, allow_unicode=True))
        with pytest.raises(ValueError):
            load_config(file)


def test_daily_selection_respects_old_global_receipts_and_cross_feed_dedupe():
    _, state, subs = setup(30)
    state["papers"][paper(0)["key"]]["global_delivered_at"] = SUNDAY.isoformat()
    selected = dual.select_daily(state, subs, 10)
    keys = [r["paper"]["key"] for group in selected.values() for r in group]
    assert len(keys) == len(set(keys)) == 10
    assert paper(0)["key"] not in keys
    assert len(pending(state, "topic")) == 29


def test_daily_and_weekly_receipts_do_not_cancel_each_other(tmp_path, monkeypatch):
    cfg, state, subs = setup(12)
    opts = dual.options(cfg["settings"])
    start = SUNDAY - timedelta(days=2)
    state["dual_delivery"] = {"activated_at": start.isoformat()}
    delivered, ai_called = [], []
    monkeypatch.setattr("digest.mail.deliver",
                        lambda subject, html, md: delivered.append((subject, html, md)))
    monkeypatch.setattr(dual, "apa7", lambda p: "APA " + p["title"])
    monkeypatch.setattr(dual, "apa7_html", lambda p: "APA " + p["title"])
    monkeypatch.setattr(runner, "apa7", lambda p: "APA " + p["title"])
    monkeypatch.setattr(runner, "apa7_html", lambda p: "APA " + p["title"])
    monkeypatch.setattr(runner, "enrich_crossref", lambda p: p)
    def summarize(sub, papers, _cfg):
        ai_called.extend(p["key"] for p in papers)
        return {
            "overview": "基于可得摘要进行方法对比。",
            "papers": [{"key": p["key"], "summary": "文献研究目的",
                        "method": "研究设计", "findings": "结果",
                        "limitations": "局限"} for p in papers],
        }
    monkeypatch.setattr(runner, "summarize", summarize)
    dest = tmp_path / "data" / "state.json"
    dual.run_dual(cfg, state, SUNDAY, subs, dest, tmp_path / "reports")
    assert len(delivered) == 2, "Sunday 10:17 sends daily and weekly separately"
    assert "Research Digest｜学术速递｜" in delivered[0][0]
    assert "每周学术深度综述" in delivered[1][0]
    assert "公开摘要原文节选" in delivered[0][2]
    assert "研究设计" not in delivered[0][2]
    assert len(ai_called) == len(set(ai_called)) == 8
    notified = {k for k, r in state["papers"].items() if r.get("daily_notified_at")}
    reviewed = {k for k, r in state["papers"].items() if r.get("weekly_reviewed_at")}
    assert len(notified) == 10 and len(reviewed) == 8
    assert reviewed.issubset(notified)
    assert all(global_delivery_at(state["papers"][key]) for key in notified)
    assert len(pending(state, "topic")) == 2
    # Rechecking the same Sunday cannot send duplicates, even manually.
    dual.run_dual(cfg, state, SUNDAY + timedelta(minutes=30),
                  subs, dest, tmp_path / "reports")
    assert len(delivered) == 2
    # Next day can announce remaining legacy backlog, without re-reviewing
    # articles already in the previous week's Sunday review.
    dual.run_dual(cfg, state, MONDAY, subs, dest, tmp_path / "reports")
    assert len(delivered) == 3 and "Research Digest｜学术速递｜" in delivered[2][0]
    assert len(pending(state, "topic")) == 0
    assert not set(k for k,r in state["papers"].items()
                   if r.get("weekly_reviewed_at")) - notified


def test_email_failure_never_marks_daily_or_weekly_receipts(tmp_path, monkeypatch):
    cfg, state, subs = setup(10)
    state["dual_delivery"] = {
        "activated_at": (SUNDAY - timedelta(days=1)).isoformat(),
    }
    monkeypatch.setattr(dual, "apa7", lambda p: "Citation")
    monkeypatch.setattr(dual, "apa7_html", lambda p: "Citation")
    def fail(*args):
        raise OSError("SMTP not available")
    monkeypatch.setattr("digest.mail.deliver", fail)
    with pytest.raises(OSError, match="SMTP"):
        dual.run_dual(cfg, state, SUNDAY, subs, tmp_path / "state.json",
                      tmp_path / "reports")
    assert not any(r.get("global_delivered_at") or r.get("daily_notified_at")
                   or r.get("weekly_reviewed_at") for r in state["papers"].values())
    assert not state["dual_delivery"].get("last_daily_at")
    assert not state["dual_delivery"].get("last_weekly_at")


def test_preview_has_no_ai_no_smtp_and_no_state_mutation(tmp_path, monkeypatch):
    cfg, state, subs = setup(6)
    baseline = deepcopy(state)
    monkeypatch.setattr("digest.mail.deliver",
                        lambda *_: pytest.fail("preview must not email"))
    monkeypatch.setattr(runner, "summarize",
                        lambda *_: pytest.fail("preview must not AI"))
    monkeypatch.setattr(dual, "apa7", lambda p: "Citation")
    monkeypatch.setattr(dual, "apa7_html", lambda p: "Citation")
    dest = tmp_path / "data" / "state.json"
    dual.run_dual(cfg, state, SUNDAY, subs, dest, tmp_path / "reports",
                  mode="preview-daily")
    dual.run_dual(cfg, state, SUNDAY, subs, dest, tmp_path / "reports",
                  mode="preview-weekly")
    assert state == baseline
    assert not dest.exists()
    assert not any(r.get("global_delivered_at") for r in state["papers"].values())



def test_first_weekly_not_retroactive_and_missed_sunday_can_catch_up():
    cfg, state, _subs = setup(1)
    opts = dual.options(cfg["settings"])
    state["dual_delivery"] = {
        "activated_at": (SUNDAY + timedelta(hours=2)).isoformat(),
    }
    assert not dual.due("weekly", state, SUNDAY + timedelta(hours=2), opts)
    state["dual_delivery"]["activated_at"] = (SUNDAY - timedelta(days=2)).isoformat()
    assert dual.due("weekly", state, SUNDAY + timedelta(days=1), opts)
    dual.complete_weekly(state, [], SUNDAY + timedelta(days=1))
    assert not dual.due("weekly", state, SUNDAY + timedelta(days=1, minutes=2), opts)
    assert not dual.due("daily", {"dual_delivery": {
        "last_daily_at": SUNDAY.isoformat()}}, SUNDAY + timedelta(hours=1), opts)


def test_weekly_candidates_exclude_legacy_and_keep_daily_reviewed_separate():
    cfg, state, subs = setup(5)
    for idx, record in enumerate(state["papers"].values()):
        if idx == 0:
            record["global_delivered_at"] = (SUNDAY - timedelta(days=1)).isoformat()
        elif idx <= 3:
            record["daily_notified_at"] = (SUNDAY - timedelta(hours=1)).isoformat()
            record["global_delivered_at"] = record["daily_notified_at"]
        else:
            record["daily_notified_at"] = (SUNDAY - timedelta(hours=1)).isoformat()
            record["weekly_reviewed_at"] = (SUNDAY - timedelta(minutes=20)).isoformat()
    picks = dual.select_weekly(state, subs, SUNDAY, cfg["settings"],
                               dual.options(cfg["settings"]))
    keys = {r["paper"]["key"] for records in picks.values() for r in records}
    assert len(keys) == 3
    assert paper(0)["key"] not in keys and paper(4)["key"] not in keys



def test_weekly_smtp_failure_keeps_daily_receipts_and_retries_safely(
        tmp_path, monkeypatch):
    cfg, state, subs = setup(6)
    state["dual_delivery"] = {
        "activated_at": (SUNDAY - timedelta(days=1)).isoformat(),
    }
    counts = {"daily": 0, "weekly": 0}

    def flaky(subject, html, md):
        if subject.startswith("Research Digest｜学术速递｜"):
            counts["daily"] += 1
            return
        counts["weekly"] += 1
        if counts["weekly"] == 1:
            raise OSError("weekly SMTP failed")
    monkeypatch.setattr("digest.mail.deliver", flaky)
    monkeypatch.setattr(dual, "apa7", lambda p: "Citation")
    monkeypatch.setattr(dual, "apa7_html", lambda p: "Citation")
    monkeypatch.setattr(runner, "apa7", lambda p: "Citation")
    monkeypatch.setattr(runner, "apa7_html", lambda p: "Citation")
    monkeypatch.setattr(runner, "summarize", lambda s, papers, cfg: {
        "overview": "Methods compared",
        "papers": [{"key": p["key"], "summary": "Summary"} for p in papers],
    })
    path = tmp_path / "data" / "state.json"
    with pytest.raises(OSError, match="weekly SMTP failed"):
        dual.run_dual(cfg, state, SUNDAY, subs, path, tmp_path / "reports")
    assert counts == {"daily": 1, "weekly": 1}
    assert state["dual_delivery"].get("last_daily_at")
    assert not state["dual_delivery"].get("last_weekly_at")
    assert len([r for r in state["papers"].values()
                if r.get("daily_notified_at")]) == 6
    assert not any(r.get("weekly_reviewed_at") for r in state["papers"].values())
    # Because daily was already delivered, a retry must only send the weekly.
    dual.run_dual(cfg, state, SUNDAY + timedelta(minutes=2),
                  subs, path, tmp_path / "reports")
    assert counts == {"daily": 1, "weekly": 2}
    assert state["dual_delivery"].get("last_weekly_at")
    assert len([r for r in state["papers"].values()
                if r.get("weekly_reviewed_at")]) == 6

@pytest.mark.parametrize("mode,preview_cap", [
    ("preview-daily-ai", 0),
    ("preview-editorial", 0),
    ("preview-editorial", 2),
])
def test_ai_previews_use_separate_openalex_content_cap(
        mode, preview_cap, monkeypatch, tmp_path):
    cfg, state, subs = setup(1)
    cfg["settings"]["fulltext"] = {
        "enabled": True,
        "openalex_max_content_files": 12,
        "preview_openalex_max_content_files": preview_cap,
    }
    captured = {}

    def choose(_state, _subs, _cap, _settings=None, **kwargs):
        record = {"paper": paper(999), "subscriptions": ["topic"]}
        return {s["id"]: ([record] if s["id"] == "topic" else [])
                for s in _subs}

    def render(_selected, _subs, _now, _settings, _opts, *, cfg=None,
               use_ai=False, history_preview=False, include_evidence_diagnostics=False):
        captured["evidence_diagnostics"] = include_evidence_diagnostics
        captured["cap"] = cfg["settings"]["fulltext"]["openalex_max_content_files"]
        captured["runtime"] = cfg.get("_oa_runtime")
        return "<html/>", "# preview"

    monkeypatch.setattr(dual, "select_daily", choose)
    monkeypatch.setattr(dual, "render_daily", render)
    monkeypatch.setattr(dual, "persist_report", lambda *args: None)
    runtime = {"quota_before": {"key_status": "verified",
                                "daily_remaining_usd": 0.8}}
    cfg["_oa_runtime"] = runtime
    dual.run_dual(cfg, state, MONDAY, subs, tmp_path / "state.json",
                  tmp_path / "reports", mode=mode)
    assert captured["cap"] == min(12, preview_cap)
    assert captured["evidence_diagnostics"] is (mode == "preview-editorial")
    assert captured["runtime"] is runtime
    assert cfg["settings"]["fulltext"]["openalex_max_content_files"] == 12

def test_weekly_ai_reuses_openalex_runtime_for_budget_and_usage(monkeypatch):
    cfg, state, subs = setup(1)
    http = object()
    runtime = {
        "http": http,
        "content_budget": {"remaining": 5, "attempted": 0},
    }
    cfg["_oa_runtime"] = runtime
    key = paper(1)["key"]
    chosen = {
        "topic": [{"paper": paper(1), "subscriptions": ["topic"]}],
        "journal": [],
    }
    captured = {}

    def create_reports(config, synthetic, configured, now, **kwargs):
        captured["runtime"] = config["_oa_runtime"]
        captured["http"] = config["_oa_runtime"]["http"]
        config["_oa_runtime"]["content_budget"]["attempted"] += 1
        return "<html/>", "# weekly", [("topic", [key])]

    monkeypatch.setattr(runner, "create_reports", create_reports)
    html, md, reviewed = dual.render_weekly(chosen, subs, cfg, SUNDAY)

    assert html == "<html/>" and md == "# weekly"
    assert reviewed == [key]
    assert captured["runtime"] is runtime
    assert captured["http"] is http
    assert runtime["content_budget"]["attempted"] == 1


def test_daily_rehearsal_no_mail_or_receipts(tmp_path,monkeypatch):
    cfg,state,subs=setup(2)
    cfg['settings']['dual_delivery']['daily_ai_enabled']=True
    cfg['settings']['save_reports']=True
    monkeypatch.delenv('DEEPSEEK_API_KEY',raising=False)
    original=deepcopy(state)
    dest=tmp_path/'state.json'
    monkeypatch.setattr('digest.mail.deliver',lambda *a:pytest.fail('no mail'))
    dual.run_dual(cfg,state,MONDAY,subs,dest,tmp_path,'rehearse-daily')
    html=next(tmp_path.glob('*.html')).read_text()
    assert '双语科学速递' in html and html.count('href=')==2
    assert state==original and not dest.exists()
    def fail(subject,body,plain):
        assert subject.startswith("Research Digest｜学术速递｜")
        assert body==html
        raise RuntimeError('SMTP failure')
    monkeypatch.setattr('digest.mail.deliver',fail)
    with pytest.raises(RuntimeError,match='SMTP failure'):
        dual.run_dual(cfg,state,MONDAY,subs,dest,tmp_path,'daily-brief')
    assert all(not global_delivery_at(r) for r in state['papers'].values())


def test_selected_daily_weekdays_preserve_manual_and_receipt():
    cfg, state, subs = setup(1)
    cfg["settings"]["dual_delivery"].update(
        daily_time="08:00", daily_weekdays=["monday", "wednesday", "friday"])
    opts = dual.options(cfg["settings"])
    monday = MONDAY.replace(hour=8, minute=0)
    tuesday = monday + timedelta(days=1)
    assert not dual.due("daily", state, monday - timedelta(minutes=1), opts)
    assert dual.due("daily", state, monday, opts)
    assert not dual.due("daily", state, tuesday, opts)
    assert dual.due("daily", state, tuesday, opts, manual=True)
    state["dual_delivery"] = {"last_daily_at": tuesday.isoformat()}
    assert not dual.due("daily", state, tuesday, opts, manual=True)


def test_weekly_pause_keeps_automatic_mode_out_of_weekly_review(tmp_path, monkeypatch):
    cfg, state, subs = setup(1)
    cfg["settings"]["dual_delivery"].update(weekly_enabled=False, daily_weekdays=["monday"])
    state["dual_delivery"] = {"activated_at": MONDAY.isoformat()}
    now = MONDAY + timedelta(days=6, hours=2)
    def unexpected(*args):
        pytest.fail("scheduled weekly mode should be disabled")
    monkeypatch.setattr(dual, "select_weekly", unexpected)
    dual.run_dual(cfg, state, now, subs, tmp_path / "state.json", tmp_path, mode="auto")


def test_science_selects_citation_links_in_separate_slots():
    cfg, state, subs = setup(2)
    cfg["settings"]["_catalog"] = {"journals": [], "terms": []}
    citation_rows = []
    for i in range(7):
        p = paper(i + 10)
        p.update(key=f"citing:W1:W{i + 20}", record_type="citing_work",
                 citation_detected_on=f"2026-11-{i + 1:02d}")
        citation_rows.append(p)
    numeric = dict(paper(99), record_type="citation_growth")
    retracted = dict(paper(100), record_type="citing_work", is_retracted=True,
                     citation_detected_on="2026-11-25")
    add_papers(state, subs[0]["id"], [numeric, retracted, *citation_rows], MONDAY)
    before = deepcopy(state)
    result = dual.select_daily(state, subs, 15, cfg["settings"], source_citations=True)
    rows = [r["paper"] for records in result.values() for r in records]
    assert sum(not p.get("record_type") for p in rows) == 2
    assert [p["key"] for p in rows if p.get("record_type")] == [
        p["key"] for p in reversed(citation_rows[-5:])
    ]
    assert state == before

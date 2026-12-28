from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path

from .ai import answer, summarize
from .citation import apa7, apa7_html
from .mail import deliver
from .metadata import clean_paper
from .publication import eligible_for_details
from .ranking import order_records, why_read
from .synthesis import synthesize
from .render import render_digest
from .schedule import is_due, should_scan
from .settings import REPORTS, STATE, load_config, local_now
from .source import enrich_crossref, enrich_europe_pmc, query_openalex, session
from .journal import query_journal
from .scholar import query_scholars
from .multi import search_topic_sources, source_label
from .topic_tags import annotate_scholar_topics, labels_for_paper
from .pubmed import fetch_pubmed_metadata, apply_pubmed
from .openalex_quota import check_openalex_quota, persist_openalex_usage
from .source import OpenAlexQuotaExhausted, OpenAlexRetryLater, OpenAlexKeyRejected
from .state import (
    add_papers, load_state, pending, save_state, mark_delivered,
    balanced_pending, refresh_backlog,
)

LOG = logging.getLogger("research-digest")


def scan(cfg: dict, state: dict, now: datetime, state_path: Path = STATE) -> int:
    """Do not advance the scan date or deliver partially discovered results."""
    import copy
    original = copy.deepcopy(state)
    try:
        return _scan_complete(cfg, state, now, state_path)
    except (OpenAlexQuotaExhausted, OpenAlexRetryLater, OpenAlexKeyRejected) as exc:
        # Scholar baseline and per-source matches can be mutated during a scan.
        # Revert them before saving a diagnostics-only failure snapshot.
        state.clear()
        state.update(original)
        state["openalex_scan_health"] = {
            "status": "deferred", "at": now.isoformat(),
            "reason": type(exc).__name__,
        }
        state["openalex_quota"] = check_openalex_quota()
        save_state(state, state_path)
        LOG.error("OpenAlex 检索未完成；未将本次部分记录标为已完成：%s", str(exc))
        raise


def _scan_complete(cfg: dict, state: dict, now: datetime, state_path: Path) -> int:
    runtime = cfg.setdefault("_oa_runtime", {})
    budget = runtime.get("quota_before") or check_openalex_quota()
    runtime["quota_current"] = budget
    state["openalex_quota"] = budget
    if budget["key_status"] == "missing":
        LOG.warning("OPENALEX_API_KEY 未配置，使用匿名 API 预算（约 $0.10/天）")
    elif budget["key_status"] == "invalid":
        raise OpenAlexKeyRejected("OpenAlex API Key 被拒绝，请检查是否已激活")
    elif budget["key_status"] == "verified":
        remaining = budget["daily_remaining_usd"]
        if remaining is not None and remaining < 0.001:
            raise OpenAlexQuotaExhausted("OpenAlex 剩余免费额度不足 $0.001，本次暂停检索")
        if budget["warning_level"] in {"warning", "critical"}:
            LOG.warning("OpenAlex 今日额度已用 %.1f%%，请关注剩余额度",
                        budget["usage_percent"])
    total = 0
    http = runtime.get("http")
    if http is None:
        http = session()
        runtime["http"] = http
    for sub in cfg["subscriptions"]:
        if not sub.get("enabled", True):
            continue
        if sub.get("mode") == "multi":
            counts = 0
            new = 0
            for source, papers in search_topic_sources(
                    sub, cfg["settings"], state, now, http):
                added = add_papers(state, sub["id"], papers, now,
                                   source_id=source["id"])
                counts += len(papers)
                new += added
                LOG.info("%s / %s: 检索 %d 条，新增 %d 条",
                         sub["name"], source_label(source), len(papers), added)
            total += new
            LOG.info("%s: 多来源合计命中 %d 条，新增 %d 条（同文自动合并）",
                     sub["name"], counts, new)
            continue
        # Legacy one-source subscriptions remain identical to previous builds.
        if sub.get("mode") == "scholar":
            # A standalone scholar subscription always follows ALL new
            # authored papers; topic links/tags only classify after retrieval.
            papers = query_scholars(
                {**sub, "query": ""}, cfg["settings"], state, now, http)
        elif sub.get("mode") in {"journal", "both"}:
            papers = query_journal(sub, cfg["settings"], now.date(), http)
            spec = cfg["settings"].get("_catalog")
            if spec and sub["id"] == spec["target"]:
                from .catalog import online
                extra = online(spec, now.date(), http)
                by_key = {p["key"]: p for p in papers}
                for item in extra:
                    current = by_key.setdefault(item["key"], item)
                    if not current.get("abstract") and item.get("abstract"):
                        current.update(abstract=item["abstract"], abstract_source=item["abstract_source"])
                    current.setdefault("first_online_date", item["first_online_date"])
                papers = list(by_key.values())
        else:
            papers = query_openalex(sub, cfg["settings"], now.date(), http)
        added = add_papers(state, sub["id"], papers, now)
        total += added
        LOG.info("%s: 检索 %d 条，新增 %d 条", sub["name"], len(papers), added)
    # All sources must finish before linked-topic matches can be tagged:
    # the result must not depend on subscription order.
    annotate_scholar_topics(state, cfg["subscriptions"])
    metrics = refresh_backlog(state, cfg["subscriptions"], now)
    usage = dict(getattr(http, "api_counts", {}))
    state["scan_api_usage"] = {
        "at": now.isoformat(), "total": sum(usage.values()),
        "by_provider": usage,
        "note": "仅统计共享 HTTP 会话的逻辑请求，不是计费或精确重试次数",
    }
    LOG.info("本次检索共享会话 API 请求 %d 次：%s",
             state["scan_api_usage"]["total"], usage)
    LOG.info("检索完成，当前唯一待推送记录 %d 条；最久等待 %d 天",
             metrics["total_unique_pending"], metrics["oldest_pending_days"])
    state["last_scan_date"] = now.date().isoformat()
    state["last_scan_at"] = now.isoformat()
    state["openalex_quota"] = check_openalex_quota()
    runtime["quota_current"] = state["openalex_quota"]
    state["openalex_scan_health"] = {
        "status": "complete", "at": now.isoformat(), "reason": None,
    }
    save_state(state, state_path)
    return total


def create_reports(cfg: dict, state: dict, subs: list[dict], now: datetime,
                   no_ai: bool = False,
                   preview_sample_size: int | None = None,
                   state_path: Path | None = None,
                   title_prefix: str = "个人学术文摘") -> tuple[str, str, list[tuple[str, list[str]]]]:
    sections = []
    deliveries = []
    settings = cfg["settings"]
    enabled_names = {s["id"]: s["name"] for s in cfg.get("subscriptions", subs)
                     if s.get("enabled", True)}
    # Bound each email without losing older papers: unselected papers remain pending.
    # Round-robin provides a fair share to a journal even if a broad topic has a backlog.
    queues = {}
    for sub in subs:
        records = pending(state, sub["id"])
        if preview_sample_size is not None:
            ranked = order_records(records, sub, settings)
            eligible = [item for item in ranked
                        if eligible_for_details(item[0]["paper"], settings)]
            if settings.get("require_abstract_for_details", False):
                abstracted = [item for item in eligible if item[0]["paper"].get("abstract")]
                eligible = abstracted or eligible
            queues[sub["id"]] = [item[0] for item in (eligible or ranked)]
        else:
            queues[sub["id"]] = balanced_pending(records)
    selected = {sub["id"]: [] for sub in subs}
    seen: set[str] = set()
    max_records = int(settings.get("max_records_per_digest") or
                      sum(len(q) for q in queues.values()) or 1)
    if preview_sample_size is not None:
        max_records = min(max_records, max(1, preview_sample_size) * len(subs))
    while len(seen) < max_records:
        advanced = False
        for sub in subs:
            sid = sub["id"]
            if preview_sample_size is not None and len(selected[sid]) >= preview_sample_size:
                continue
            queue = queues[sid]
            while queue and queue[0]["paper"]["key"] in seen:
                queue.pop(0)
            if queue and len(seen) < max_records:
                record = queue.pop(0)
                selected[sid].append(record)
                seen.add(record["paper"]["key"])
                advanced = True
        if not advanced:
            break
    # True GLOBAL AI budget, shared fairly across all due subscriptions.
    detail_quotas = {sub["id"]: 0 for sub in subs}
    available = {sub["id"]: sum(
        eligible_for_details(r["paper"], settings) for r in selected[sub["id"]])
        for sub in subs}
    budget = int(settings.get("max_detailed_papers", 8))
    while budget > 0:
        advanced = False
        for sub in subs:
            sid = sub["id"]
            per_cap = int(sub.get("max_detailed_papers", 20))
            if budget and detail_quotas[sid] < min(available[sid], per_cap):
                detail_quotas[sid] += 1
                budget -= 1
                advanced = True
        if not advanced:
            break
    # Crossref DOI lookups belong to one global report budget, not one
    # budget for every subscription. Journal discovery uses its own
    # bounded source searches and is not charged against this enrichment cap.
    crossref_budget = max(0, min(100, int(
        settings.get("max_crossref_lookups_per_digest", 12))))
    affiliation_opts = settings.get("affiliation_enrichment") or {}
    affiliation_budget = max(0, min(24, int(affiliation_opts.get("max_lookups_per_report", 8))))
    affiliation_enabled = affiliation_opts.get("enabled", False) is True
    for sub in subs:
        sid = sub["id"]
        # Interest ranking within the fair per-subscription record allocation.
        ranked = order_records(selected[sid], sub, settings)
        if not ranked and not settings.get("email_empty_digests", False):
            LOG.info("%s: 无新增，跳过", sub["name"])
            continue
        limit = detail_quotas[sid]
        today = now.date().isoformat()

        # Try authoritative abstract metadata for *at most N* relevant,
        # eligible journal records. This is a bounded operation, not a
        # title-based web scrape; never fabricate missing abstracts.
        opts = settings.get("abstract_enrichment") or {}
        enriched = {}
        if opts.get("enabled", False) and not no_ai:
            allowance = max(0, min(20, int(opts.get("max_lookups_per_report", 6))))
            for record, _, _ in ranked:
                if allowance <= 0 or crossref_budget <= 0:
                    break
                source = record["paper"]
                if (source.get("record_type") in {"citation_growth", "citing_work"}
                        or source.get("abstract") or not source.get("doi")
                        or source.get("abstract_checked_on") == today
                        or not eligible_for_details(source, settings)):
                    continue
                crossref_budget -= 1
                paper = clean_paper(enrich_crossref(clean_paper(source)))
                paper["crossref_checked_on"] = today
                if not paper.get("abstract") and eligible_for_details(paper, settings):
                    paper = clean_paper(enrich_europe_pmc(paper))
                paper["abstract_checked_on"] = today
                source.update({k: v for k, v in paper.items()
                               if k not in {"relevance_reasons", "why_read"}})
                enriched[source["key"]] = paper
                allowance -= 1
            # A newly found publisher abstract can change the interest score.
            ranked = order_records([x[0] for x in ranked], sub, settings)
        papers = []
        pubmed_candidates = []
        for record, score, reasons in ranked:
            paper = clean_paper(enriched.get(record["paper"]["key"], record["paper"]))
            if score is not None:
                paper["relevance_reasons"] = reasons
                paper["why_read"] = why_read(reasons)
            # Crossref metadata for all listed papers (bounded to once/day).
            if (crossref_budget > 0
                    and paper.get("record_type") not in {"citation_growth", "citing_work"}
                    and paper.get("doi") and paper.get("crossref_checked_on") != today):
                crossref_budget -= 1
                paper = clean_paper(enrich_crossref(paper))
                paper["crossref_checked_on"] = today
            if (affiliation_enabled and affiliation_budget > 0
                    and paper.get("doi") and not paper.get("affiliations")
                    and paper.get("affiliations_checked_on") != today
                    and eligible_for_details(paper, settings)):
                paper = clean_paper(enrich_europe_pmc(paper))
                affiliation_budget -= 1
                if not paper.get("affiliations"):
                    pubmed_candidates.append(paper["doi"])
                paper["affiliations_checked_on"] = today
            # Persist authenticated source metadata and abstracts, but never
            # persist transient recommendation labels or formatted citations.
            record["paper"].update({k: v for k, v in paper.items()
                                    if k not in {"relevance_reasons", "why_read",
                                                 "priority_rank", "apa7", "apa7_html"}})
            paper["matched_subscriptions"] = list(dict.fromkeys(
                enabled_names[sid] for sid in record.get("subscriptions", [])
                if sid in enabled_names)) or [sub["name"]]
            # Source provenance is topic-local: a paper may hit query, journal
            # and scholar in the same topic, yet only one APA/AI card is shown.
            if sub.get("mode") == "multi":
                source_ids = set((record.get("source_matches") or {}).get(sid, []))
                paper["matched_sources"] = [
                    source_label(source) for source in sub.get("sources", [])
                    if source["id"] in source_ids
                ]
            topic_labels = labels_for_paper(
                record, sub, cfg.get("subscriptions", subs))
            if topic_labels is not None:
                paper["topic_labels"] = topic_labels
                paper["scholar_classification" if sub.get("mode") == "scholar"
                      else "topic_classification"] = (
                    "matched" if topic_labels else "unclassified")
            if paper.get("record_type") == "citation_growth":
                # Citation count growth is an event, not a new citing article.
                papers.append(paper)
                continue
            try:
                paper["apa7"] = apa7(paper)
                paper["apa7_html"] = apa7_html(paper)
            except Exception as exc:
                LOG.exception("无法生成 APA 引用: %s", paper.get("key"))
                raise RuntimeError("APA 引用生成失败：" + str(exc)) from exc
            papers.append(paper)
        # Batch PubMed once for the few DOIs still missing author affiliations.
        if pubmed_candidates:
            verified = fetch_pubmed_metadata(pubmed_candidates)
            for paper in papers:
                item = verified.get(paper.get("doi", ""))
                if item and not paper.get("affiliations"):
                    updated = apply_pubmed(paper, item, verified_date=False)
                    paper.update(updated)
                    if paper["key"] in state.get("papers", {}):
                        state["papers"][paper["key"]]["paper"].update({
                            k: v for k, v in updated.items()
                            if k not in {"relevance_reasons", "why_read",
                                         "priority_rank", "apa7", "apa7_html",
                                         "matched_subscriptions"}})
        # Metadata is now safe to persist even if a later AI batch fails.
        # Preview must never mark any paper as sent.
        if state_path is not None:
            save_state(state, state_path)
        detail_papers = papers
        if settings.get("exclude_non_articles_from_details", False):
            detail_papers = [p for p in detail_papers
                             if eligible_for_details(p, settings)]
        if settings.get("require_abstract_for_details", False):
            detail_papers = [p for p in detail_papers
                             if p.get("abstract") or
                             ((settings.get("fulltext") or {}).get("enabled", False)
                              and (p.get("is_oa") is True or p.get("pmcid")))]
        detail_papers = detail_papers[:limit]
        for idx, p in enumerate(detail_papers, 1):
            p["priority_rank"] = idx
        if no_ai:
            analysis = {"overview": "【预览模式：没有调用 AI，这不是论文摘要。】",
                        "papers": []}
        elif not detail_papers:
            if papers and all(p.get("record_type") in
                              {"citation_growth", "citing_work"} for p in papers):
                overview = ("本期仅有学者引用动态。施引论文是 OpenAlex 引用关系中相较"
                            "上一轮首次发现的记录，其发表时间可能更早；被引计数变化"
                            "也不等于已经完整确认所有施引论文。")
            else:
                overview = ("本期有待推送的学术记录，但没有满足来源类型与可核对摘要条件的重点论文；"
                            "仅列出文献清单，不推断研究结论。")
            analysis = {"overview": overview, "papers": []}
        else:
            analysis = summarize(sub, detail_papers, cfg)
            if (len(detail_papers) >= 2 and cfg["settings"].get("ai", {}).get("synthesis_enabled", False)
                    and not (title_prefix == "个人学术每周深度综述"
                             and (settings.get("dual_delivery") or {}).get("review_style") is True)):
                analysis = synthesize(sub, detail_papers, analysis, cfg)
        # Unselected DOI records are *not* marked as delivered.
        waiting = [r for r in pending(state, sid)
                   if r["paper"]["key"] not in seen]
        remaining = len(waiting)
        oldest_days = 0
        for item in waiting:
            try:
                seen_at = datetime.fromisoformat(item["first_seen"])
                oldest_days = max(oldest_days, max(0, (now - seen_at).days))
            except (KeyError, TypeError, ValueError):
                continue
        limit_warning = int(settings.get("backlog_alert_threshold", 100))
        if remaining >= limit_warning or oldest_days >= 14:
            LOG.warning("%s 积压预警：剩余 %d 条，最久等待 %d 天",
                        sub["name"], remaining, oldest_days)
        sections.append(({**sub, "backlog_remaining": (
                              0 if title_prefix == "个人学术每周深度综述" else remaining),
                          "backlog_oldest_days": oldest_days,
                          "brief_excerpt_chars": settings.get(
                              "brief_excerpt_chars", 200)}, papers, analysis))
        deliveries.append((sid, [p["key"] for p in papers]))
    if not sections:
        return "", "", []
    if (settings.get("dual_delivery") or {}).get("review_style") is True and title_prefix == "个人学术每周深度综述":
        from .review_digest import render_review
        html, md = render_review(sections, now, cfg, title_prefix=title_prefix, use_ai=not no_ai)
    else:
        html, md = (render_digest(sections, now) if title_prefix == "个人学术文摘"
                    else render_digest(sections, now, title_prefix=title_prefix))
    if cfg["settings"].get("save_reports", True):
        REPORTS.mkdir(parents=True, exist_ok=True)
        stamp = now.strftime("%Y-%m-%d_%H%M")
        (REPORTS / f"digest-{stamp}.html").write_text(html, encoding="utf-8")
        (REPORTS / f"digest-{stamp}.md").write_text(md, encoding="utf-8")
        LOG.info("报告已保存: reports/digest-%s.{html,md}", stamp)
    return html, md, deliveries


def run(args: argparse.Namespace) -> None:
    # python-dotenv is strictly for local use. GitHub injects Secrets as env vars.
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass
    cfg = load_config(Path(args.config) if args.config else None) if args.config else load_config()
    if args.mode == "mail-test":
        # Deliberately before loading state, scanning or invoking any AI.
        from .mail import send_test
        send_test()
        LOG.info("SMTP 测试邮件已提交到邮件服务器；未修改论文状态。请确认收件箱实际送达。")
        return
    state_path = Path(args.state) if args.state else STATE
    state = load_state(state_path)
    now = local_now(cfg)
    subs = [s for s in cfg["subscriptions"] if s.get("enabled", True)]
    if args.mode in {"auto", "scan", "scan-scheduled", "preview-daily",
                     "preview-daily-ai", "preview-weekly", "preview-editorial"}:
        cfg.setdefault("_oa_runtime", {})["quota_before"] = check_openalex_quota()

    if args.mode == "preview-citing":
        from .citing_preview import run_preview
        run_preview(cfg, state, now, REPORTS)
        return

    if args.mode == "probe":
        # Cheap pre-flight check: a tiny prompt, no Crossref, no state change,
        # no report generation and no email. A successful probe does not
        # guarantee that a longer, JSON-constrained digest will succeed.
        from .llm import generate
        result = generate(
            "你是 API 连通性测试助手。请只回答 OK。",
            "请回答 OK。",
            cfg,
            json_mode=False,
            max_tokens=1024,
        )
        print(f"AI 连通性检测通过：模型返回 {len(result)} 个字符。"
              "这只验证简短请求；正式文摘仍需通过 preview 测试。")
        return

    if args.mode == "ask":
        if not args.paper or not args.question:
            raise ValueError("ask 需要 --paper 和 --question")
        record = state["papers"].get(args.paper)
        if not record:
            raise ValueError("找不到论文。可通过 data/state.json 查看 key，或先运行 scan。")
        print(answer(record["paper"], args.question, cfg=cfg))
        return

    if args.mode in {"scan", "auto", "scan-scheduled"}:
        if args.mode == "scan" or should_scan(now, state, cfg["settings"]):
            scan(cfg, state, now, state_path)
        else:
            LOG.info("距离上次检索未到设定间隔，跳过本次 API 请求")
        if args.mode in {"scan", "scan-scheduled"}:
            persist_openalex_usage(cfg, REPORTS, now, args.mode)
            return

    strategy = cfg["settings"].get("delivery_strategy", "legacy")
    dual_modes = {"daily-brief", "weekly-review", "preview-daily", "preview-daily-ai", "preview-weekly", "preview-editorial"}
    if strategy != "dual" and args.mode in {"daily-brief", "weekly-review"}:
        raise ValueError("请先在控制台启用双层推送模式，避免误触发正式邮件")
    if strategy == "dual" or args.mode in dual_modes:
        if args.mode in {"auto"} | dual_modes:
            from .dual_delivery import run_dual
            run_dual(cfg, state, now, subs, state_path, REPORTS, args.mode)
            persist_openalex_usage(cfg, REPORTS, now, args.mode)
            return
        if args.mode in {"send", "preview", "preview-small"}:
            raise ValueError(
                "双层模式已启用；请使用 daily-brief／weekly-review，"
                "或 preview-daily／preview-daily-ai／preview-weekly，避免旧周报意外改写通知状态。")

    # The optional legacy global calendar controls *when* every enabled
    # subscription is due; individual calendars remain untouched so changing
    # modes never destroys historical preferences or IDs.
    legacy_global = cfg["settings"].get("legacy_schedule_mode") == "global"
    shared_calendar = cfg["settings"].get("legacy_global_delivery") or {
        "frequency": "weekly", "weekday": "sunday", "time": "09:15"}
    def effective_schedule(sub):
        return ({**sub, "delivery": shared_calendar}
                if legacy_global else sub)

    delivery = cfg["settings"].get("email_delivery") or {}
    daily_bundle = (args.mode == "auto" and
                    delivery.get("mode", "per_subscription") == "daily_bundle")
    cutoff = now.replace(hour=23, minute=59, second=59, microsecond=0)
    if args.mode == "auto":
        if daily_bundle:
            send_time = delivery.get("time", "09:15")
            if legacy_global:
                # When a single global calendar controls all feeds, do not
                # let legacy daily bundling send earlier than that calendar.
                send_time = max(send_time, shared_calendar.get("time", "09:15"))
            if (now.strftime("%H:%M") < send_time or
                    state.get("last_bundle_delivery_date") == now.date().isoformat()):
                due = []
            else:
                # Treat today's scheduled subscription times as due at the
                # bundle cutoff. Persist this cutoff to prevent tomorrow
                # accidentally replaying today's later per-subscription time.
                due = [s for s in subs if is_due(effective_schedule(s), cutoff, state)]
        else:
            due = [s for s in subs if is_due(effective_schedule(s), now, state)]
    else:
        due = [s for s in subs if not args.subscription or s["id"] == args.subscription]
        if args.subscription and not due:
            raise ValueError("找不到该订阅（或尚未 enabled）: " + args.subscription)
    if not due:
        LOG.info("未到推送时间；无需发送")
        return

    if args.mode in {"preview", "preview-small"}:
        html, md, _ = create_reports(
            cfg, state, due, now, no_ai=args.no_ai,
            preview_sample_size=1 if args.mode == "preview-small" else None,
            state_path=state_path,
        )
        print(("单篇 AI 预览已生成；不会发邮件。" if args.mode == "preview-small"
               else "预览已生成；不会发邮件。") if html else "无待推送论文。请先运行 scan。")
        return

    html, md, sent = create_reports(cfg, state, due, now, no_ai=False,
                                    state_path=state_path)
    if not sent:
        for sub in due:
            state["last_delivery"][sub["id"]] = (
                cutoff.isoformat() if daily_bundle else now.isoformat())
        refresh_backlog(state, cfg["subscriptions"], now)
        save_state(state, state_path)
        return
    any_citation = any(
        state["papers"][key]["paper"].get("record_type") in {"citation_growth", "citing_work"}
        for _, keys in sent for key in keys)
    unit = "条研究动态" if any_citation else "篇文献"
    subject = f"个人学术文摘｜{now:%Y-%m-%d}｜{sum(len(p) for _, p in sent)} {unit}"
    # Sent state is only marked after SMTP accepts the email. If the git push later fails,
    # a duplicate email is possible; never silently lose an email to achieve exactly-once.
    deliver(subject, html, md)
    # The SMTP call above succeeded. Mark each unique paper globally, and
    # preserve which currently active subscriptions were covered in the mail.
    mark_delivered(state, [key for _, keys in sent for key in keys], now,
                   {sub["id"] for sub in subs})
    for sub in due:
        state["last_delivery"][sub["id"]] = (
            cutoff.isoformat() if daily_bundle else now.isoformat())
    if daily_bundle:
        state["last_bundle_delivery_date"] = now.date().isoformat()
    refresh_backlog(state, cfg["subscriptions"], now)
    save_state(state, state_path)
    LOG.info("邮件已提交到 SMTP 服务器，%d 个订阅", len(sent))


def main():
    parser = argparse.ArgumentParser(description="Personal research digest")
    parser.add_argument("--mode", choices=["auto", "scan", "scan-scheduled", "send", "mail-test", "preview", "preview-small", "ask", "probe", "daily-brief", "weekly-review", "preview-daily", "preview-daily-ai", "preview-weekly", "preview-editorial", "preview-citing"], default="auto")
    parser.add_argument("--subscription", help="只发送/预览指定订阅 ID")
    parser.add_argument("--paper", help="用 ask 模式追问的论文 ID")
    parser.add_argument("--question", help="用 ask 模式追问的内容")
    parser.add_argument("--config", help="替代 YAML 配置文件")
    parser.add_argument("--state", help="替代状态 JSON 文件")
    parser.add_argument("--no-ai", action="store_true", help="只允许用于 preview，不生成假摘要")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.no_ai and args.mode != "preview":
        parser.error("--no-ai 只允许与 --mode preview 一起使用")
    try:
        run(args)
    except Exception as exc:
        LOG.exception("任务失败: %s", exc)
        sys.exit(1)


if __name__ == "__main__":
    main()

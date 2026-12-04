"""Bounded OpenAlex scholar monitoring: new papers and citation-count increases.

A citation-count increase is NOT proof of the publication date or identity
of an individual citing article. We do not invent citing-paper records.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta

from .source import BASE, env, normalize_doi, parse_work, session
from .state import global_delivery_at

LOG = logging.getLogger(__name__)
AUTHOR_ID = re.compile(r"^A\d{4,}$", re.I)
WORK_ID = re.compile(r"^W\d+$", re.I)


def normalize_author_id(value: str) -> str:
    value = str(value or "").strip().rstrip("/").rsplit("/", 1)[-1].upper()
    if not AUTHOR_ID.fullmatch(value):
        raise ValueError("学者需要有效的 OpenAlex Author ID（例如 A5023888391）")
    return value


def _request(http, params: dict) -> dict:
    params = dict(params)
    key = env("OPENALEX_API_KEY")
    if key:
        params["api_key"] = key
    response = http.get(BASE + "/works", params=params, timeout=30)
    response.raise_for_status()
    body = response.json()
    if not isinstance(body, dict) or not isinstance(body.get("results"), list):
        raise ValueError("OpenAlex 学者检索返回格式错误")
    return body


def _recent_works(http, author_id: str, settings: dict, now: datetime,
                  query: str = "") -> list[dict]:
    """Retrieve only articles with recent publication dates, not arbitrary older deposits."""
    since = now.date() - timedelta(days=int(settings.get("lookback_days", 45)))
    limit = max(1, min(200, int(settings.get("scholar_max_recent_papers", 100))))
    found = {}
    for page in range(1, (limit + 99) // 100 + 1):
        per_page = min(100, limit - len(found))
        params = {
            "filter": (f"author.id:{author_id},type:article,"
                       f"from_publication_date:{since.isoformat()},"
                       f"to_publication_date:{now.date().isoformat()}"),
            "sort": "publication_date:desc",
            "per_page": per_page, "page": page,
        }
        if query:
            params["search.title_abstract_keywords"] = query
        data = _request(http, params)
        count = (data.get("meta") or {}).get("count")
        if isinstance(count, int) and count > limit:
            raise ValueError(
                f"学者 {author_id} 近期论文 {count} 条超过安全上限 {limit}，请缩小回溯窗口")
        batch = data["results"]
        for raw in batch:
            if not isinstance(raw, dict):
                continue
            paper = parse_work(raw)
            if not paper.get("is_retracted"):
                found[paper["key"]] = paper
        if len(batch) < per_page:
            break
        if len(found) >= limit and (not isinstance(count, int) or count > len(found)):
            raise ValueError(f"学者 {author_id} 的近期检索疑似被上限截断")
    return list(found.values())


def _citation_alert(raw: dict, *, scholar_name: str, author_id: str,
                    previous_count: int, latest_count: int, now: datetime) -> dict:
    cited = parse_work(raw)
    wid = (raw.get("id") or "").rsplit("/", 1)[-1].upper()
    return {
        "key": f"citation:{wid}:{latest_count}",
        "record_type": "citation_growth",
        "source_type": "citation_growth",
        "openalex_id": raw.get("id") or "",
        "doi": normalize_doi(raw.get("doi")),
        "title": cited["title"],
        "citation_target_title": cited["title"],
        "citation_target_year": cited.get("year"),
        "citation_scholar": scholar_name,
        "citation_author_id": author_id,
        "citation_work_id": wid,
        "citation_from_count": previous_count,
        "citation_to_count": latest_count,
        "citation_delta": latest_count - previous_count,
        "citation_detected_on": now.date().isoformat(),
        "publication_date": now.date().isoformat(),
        "year": now.year,
        "journal": cited.get("journal") or "",
        "authors": cited.get("authors") or [],
        "abstract": "",
        "metadata_sources": ["OpenAlex"],
        "landing_page": raw.get("id") or "",
    }


def _citation_updates(http, author_id: str, name: str, settings: dict,
                      state: dict, sub_id: str, now: datetime,
                      delivery_subscription_id: str | None = None) -> list[dict]:
    """On first scan save a baseline; subsequent count increases generate alerts.

    Monitoring is bounded to the author's top N cited OpenAlex works, not
    guaranteed coverage of their entire oeuvre. Pending same-work alerts
    coalesce before delivery instead of making one email card per daily scan.
    """
    limit = max(1, min(200, int(settings.get("scholar_max_cited_works", 100))))
    tracking = state.setdefault("scholar_tracking", {}).setdefault(sub_id, {})
    baseline = tracking.setdefault(author_id, {})
    titles = state.setdefault("scholar_work_titles", {}).setdefault(
        sub_id, {}).setdefault(author_id, {})
    events = []
    for page in range(1, (limit + 99) // 100 + 1):
        take = min(100, limit - (page - 1) * 100)
        data = _request(http, {
            "filter": f"author.id:{author_id}",
            "sort": "cited_by_count:desc",
            "per_page": take, "page": page,
        })
        total = (data.get("meta") or {}).get("count")
        if isinstance(total, int) and total > limit and page == 1:
            LOG.warning("学者 %s 有 %d 项 OpenAlex 作品；引用动态只监测被引最多的 %d 项",
                        author_id, total, limit)
        batch = data["results"]
        for raw in batch:
            if not isinstance(raw, dict):
                continue
            wid = str(raw.get("id") or "").rsplit("/", 1)[-1].upper()
            if not WORK_ID.fullmatch(wid):
                continue
            current = max(0, int(raw.get("cited_by_count") or 0))
            titles[wid] = (str(raw.get("title") or raw.get("display_name") or wid))
            previous = baseline.get(wid)
            if previous is not None and current > previous:
                start = previous
                obsolete = []
                for key, record in state.get("papers", {}).items():
                    p = record.get("paper") or {}
                    if (p.get("record_type") == "citation_growth"
                            and p.get("citation_work_id") == wid
                            and (delivery_subscription_id or sub_id)
                                in record.get("subscriptions", [])
                            and not global_delivery_at(record)):
                        start = min(start, int(p.get("citation_from_count", start)))
                        obsolete.append(key)
                for key in obsolete:
                    state["papers"].pop(key)
                events.append(_citation_alert(
                    raw, scholar_name=name, author_id=author_id,
                    previous_count=start, latest_count=current, now=now))
            baseline[wid] = current
        if len(batch) < take:
            break
    return events


def query_scholars(sub: dict, settings: dict, state: dict,
                   now: datetime, http=None) -> list[dict]:
    http = http or session()
    found = {}
    for scholar in sub.get("scholars") or []:
        author_id = normalize_author_id(scholar.get("openalex_id"))
        name = str(scholar.get("name") or author_id).strip()
        for paper in _recent_works(
                http, author_id, settings, now, str(sub.get("query") or "").strip()):
            paper["monitored_scholar"] = name
            found[paper["key"]] = paper
        if sub.get("track_citations", True) or sub.get("track_citing_papers", False):
            count_events = _citation_updates(
                http, author_id, name, settings, state, sub["id"], now,
                delivery_subscription_id=sub.get("delivery_subscription_id"))
            if sub.get("track_citations", True):
                for alert in count_events:
                    found[alert["key"]] = alert
            if sub.get("track_citing_papers", False):
                finder = (_recent_citing_updates if settings.get("scholar_citing_strategy") == "recent_window"
                          else _citing_updates)
                for alert in finder(http, author_id, name, settings, state, sub["id"], now):
                    found[alert["key"]] = alert
    return sorted(found.values(),
                  key=lambda p: (p.get("publication_date") or "", p["key"]),
                  reverse=True)



def _citing_updates(http, author_id: str, scholar_name: str, settings: dict,
                    state: dict, sub_id: str, now: datetime) -> list[dict]:
    """Compare exact citing-work IDs of selected cited works against a snapshot.

    Free OpenAlex 'cites:W...' relation; not the paid from_created_date sync.
    On the first check, existing citing works become a baseline, not alerts.
    Only track fully enumerable citation sets: no partial page may be reported
    as complete. 'New' means newly observed in OpenAlex, NOT newly published.
    """
    targets_limit = max(0, min(10, int(settings.get("scholar_max_citing_targets", 3))))
    per_work_cap = max(1, min(100, int(settings.get("scholar_max_citing_per_work", 100))))
    author_counts = (state.get("scholar_tracking", {}).get(sub_id, {})
                     .get(author_id, {}))
    registry = state.setdefault("scholar_citing_seen", {}).setdefault(
        sub_id, {}).setdefault(author_id, {})
    candidate_works = sorted(
        ((wid, int(value)) for wid, value in author_counts.items()
         if WORK_ID.fullmatch(wid) and 0 < int(value) <= per_work_cap),
        key=lambda pair: (-pair[1], pair[0]),
    )[:targets_limit]
    if not candidate_works and author_counts and targets_limit:
        LOG.info("学者 %s 暂无符合施引关系精查上限的作品；保留被引计数追踪", author_id)
    events = []
    for target_id, _ in candidate_works:
        # OpenAlex's official filter identifies incoming citation links.
        # Check referenced_works again before materializing an alert.
        data = _request(http, {
            "filter": f"cites:{target_id}",
            "per_page": min(100, per_work_cap), "page": 1,
            "sort": "publication_date:desc",
        })
        count = (data.get("meta") or {}).get("count")
        if not isinstance(count, int) or count > per_work_cap or count > 100:
            LOG.warning("学者 %s 的作品 %s 施引记录超过可核验上限；本次跳过而非取不完整样本",
                        author_id, target_id)
            continue
        entries = {}
        for raw in data["results"]:
            if not isinstance(raw, dict):
                continue
            citing_id = str(raw.get("id") or "").rsplit("/", 1)[-1].upper()
            cited_ids = {str(ref).rsplit("/", 1)[-1].upper()
                         for ref in raw.get("referenced_works") or []}
            if (not WORK_ID.fullmatch(citing_id) or citing_id == target_id
                    or target_id not in cited_ids or raw.get("is_retracted")):
                continue
            entries[citing_id] = raw
        if len(data["results"]) < count:
            LOG.warning("作品 %s 本次施引查询未返回完整列表，跳过更新基线", target_id)
            continue
        previous = registry.get(target_id)
        if previous is not None:
            old = set(previous)
            for citing_id in sorted(entries.keys() - old):
                article = _citing_event(entries[citing_id], target_id, citing_id,
                                        author_id, scholar_name, state, sub_id, now)
                events.append(article)
        # Accumulate IDs: a temporarily missing entry must not trigger
        # the same alert again when OpenAlex later restores the citation.
        registry[target_id] = sorted(set(previous or []) | set(entries))
    return events


def _citing_event(raw: dict, target_id: str, citing_id: str, author_id: str,
                  scholar_name: str, state: dict, sub_id: str, now: datetime) -> dict:
    article = parse_work(raw)
    article.update({
        "key": f"citing:{target_id}:{citing_id}",
        "record_type": "citing_work",
        "citing_source_type": article.get("source_type") or "",
        "source_type": "citing_work",
        "citation_scholar": scholar_name,
        "citation_author_id": author_id,
        "citation_work_id": target_id,
        "citation_target_title": (
            state.get("scholar_work_titles", {}).get(sub_id, {})
            .get(author_id, {}).get(target_id, target_id)),
        "citing_work_id": citing_id,
        "citation_detected_on": now.date().isoformat(),
        "citing_paper_publication_date": article.get("publication_date") or "",
        # Sorting a notification by detection time rather than its
        # publication date does not assert that it was published today.
        "publication_date": now.date().isoformat(),
        "metadata_sources": ["OpenAlex: cites filter"],
    })
    return article


def _recent_citing_updates(http, author_id: str, scholar_name: str, settings: dict,
                           state: dict, sub_id: str, now: datetime, *,
                           sample_only: bool = False, diagnostics: dict | None = None) -> list[dict]:
    """Monitor recent publications citing top monitored works, regardless of lifetime counts.

    A bounded publication-date window is not an OpenAlex ingestion/update
    feed. First complete observation of each target is silent. A partial
    response cannot advance its baseline. Keep the exact-snapshot registry
    separate, including when switching strategies.
    """
    days = int(settings.get("scholar_citing_lookback_days", 90))
    limit = int(settings.get("scholar_recent_citing_targets", 10))
    cap = max(1, min(100, int(settings.get("scholar_max_citing_per_work", 100))))
    since = (now.date() - timedelta(days=days)).isoformat()
    until = now.date().isoformat()
    counts = state.get("scholar_tracking", {}).get(sub_id, {}).get(author_id, {})
    targets = sorted(((wid, int(n)) for wid,n in counts.items() if WORK_ID.fullmatch(wid)),
                     key=lambda pair: (-pair[1], pair[0]))[:limit]
    registry = state.setdefault("scholar_recent_citing_seen", {}).setdefault(
        sub_id, {}).setdefault(author_id, {})
    legacy = state.get("scholar_citing_seen", {}).get(sub_id, {}).get(author_id, {})
    events = []
    for target_id, _ in targets:
        if diagnostics is not None:
            diagnostics["targets_checked"] += 1
        data = _request(http, {
            "filter": f"cites:{target_id},type:article,from_publication_date:{since},to_publication_date:{until}",
            "per_page": cap, "page": 1, "sort": "publication_date:desc",
        })
        count = (data.get("meta") or {}).get("count")
        if type(count) is not int or not 0 <= count <= cap or len(data["results"]) != count:
            LOG.warning("近期施引查询不完整，本目标基线不更新")
            continue
        entries, all_ids = {}, set()
        complete = True
        for raw in data["results"]:
            if not isinstance(raw, dict):
                complete = False
                break
            citing_id = str(raw.get("id") or "").rsplit("/",1)[-1].upper()
            refs = {str(ref).rsplit("/",1)[-1].upper() for ref in raw.get("referenced_works") or []}
            date = str(raw.get("publication_date") or "")
            if (not WORK_ID.fullmatch(citing_id) or citing_id in all_ids or citing_id == target_id
                    or target_id not in refs or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",date)
                    or not since <= date <= until):
                complete = False
                break
            all_ids.add(citing_id)
            if not raw.get("is_retracted"):
                entries[citing_id] = raw
        if not complete:
            LOG.warning("近期施引关系或日期核验未通过，本目标基线不更新")
            continue
        if diagnostics is not None:
            diagnostics["targets_complete"] += 1
        if sample_only:
            events.extend(_citing_event(raw, target_id, citing_id, author_id,
                                       scholar_name, state, sub_id, now)
                          for citing_id, raw in entries.items())
            continue
        previous = registry.get(target_id)
        seen = set(previous or []) | set(legacy.get(target_id) or [])
        if previous is not None:
            for citing_id in sorted(entries.keys() - seen):
                event = _citing_event(entries[citing_id], target_id, citing_id,
                                      author_id, scholar_name, state, sub_id, now)
                # Existing receipts may predate this strategy.
                if event["key"] not in state.get("papers", {}):
                    events.append(event)
        registry[target_id] = sorted(seen | set(entries))
    return events

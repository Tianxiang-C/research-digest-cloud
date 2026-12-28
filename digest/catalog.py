"""Optional private journal catalog. No network during queue selection."""

import json
import logging
import requests
import re
from datetime import date, timedelta
from .publication import publication_kind
from .brief_editor import doi_key
from .journal import (
    CROSSREF,
    _get,
    _crossref_date,
    parse_crossref_journal_work,
    IncompleteJournalScan,
)


def norm(x):
    return re.sub(r"[^\w]+", " ", (x or "").casefold().replace("&", " and ")).strip()


def attach(cfg, path):
    if not path.is_file():
        return
    spec = json.loads(path.read_text(encoding="utf-8"))
    seen = set()
    for row in spec["journals"]:
        if (
            row["tier"] not in range(1, 6)
            or row["issn"] not in row["aliases"]
            or not norm(row["name"])
        ):
            raise ValueError("Invalid catalog entry")
        for code in row["aliases"]:
            if (
                not re.fullmatch(r"\d{4}-\d{3}[0-9X]", code)
                or code in seen
                or sum(
                    (10 if c == "X" else int(c)) * i
                    for i, c in zip(range(8, 0, -1), code.replace("-", ""))
                )
                % 11
            ):
                raise ValueError("Invalid or repeated ISSN")
            seen.add(code)
    if not 1 <= len(spec["journals"]) <= 50:
        raise ValueError("Invalid catalog size")
    if any(
        s["id"] == spec["target"] and s["mode"] == "journal" and s.get("enabled", True)
        for s in cfg["subscriptions"]
    ):
        cfg["settings"]["_catalog"] = spec


def match(p, spec):
    codes = {str(c).upper() for c in [p.get("issn"), *(p.get("issns") or [])] if c}
    for row in spec["journals"]:
        if codes.intersection(row["aliases"]):
            return row
    if not codes:
        for row in spec["journals"]:
            if norm(p.get("journal")) == norm(row["name"]):
                return row
    return {}


def relevant(p, spec):
    text = " " + norm((p.get("title") or "") + " " + (p.get("abstract") or "")) + " "
    return any(" " + norm(w) + " " in text for w in spec["terms"])


def eligible(p, spec):
    row = match(p, spec)
    return bool(
        row
        and doi_key(p)
        and p.get("issns")
        and p["title"] != "(Untitled)"
        and (row["tier"] in (1, 3, 4) or relevant(p, spec))
        and not re.search(
            r"^(correction|erratum|retraction|corrigendum|editorial|withdrawn)\b|\bannual award$",
            p["title"],
            re.I,
        )
    )


def europe(spec, today, http):
    from .source import EUROPE_PMC
    from .europe_journal import parse_europe_pmc_journal_work

    codes = [code for j in spec["journals"] if j.get("europe") for code in j["aliases"]]
    if not codes:
        return []
    start = today - timedelta(days=13)
    query = (
        "("
        + " OR ".join("ISSN:" + c for c in codes)
        + f") AND FIRST_PDATE:[{start} TO {today}] AND (SRC:MED OR SRC:PMC)"
    )
    cursor = "*"
    found = {}
    for page in range(6):
        msg = _get(
            http,
            EUROPE_PMC,
            dict(
                query=query,
                format="json",
                resultType="core",
                pageSize=100,
                cursorMark=cursor,
            ),
            timeout=18,
        )
        items = msg["resultList"]["result"]
        for raw in items:
            j = raw["journalInfo"]["journal"]
            ids = [c for c in (j.get("issn"), j.get("essn")) if c in codes]
            if not ids:
                continue
            stamp = raw.get("electronicPublicationDate") or ""
            try:
                day = date.fromisoformat(stamp)
            except ValueError:
                continue
            if not start <= day <= today:
                continue
            p = parse_europe_pmc_journal_work(raw, ids[0])
            if p:
                p.update(
                    issns=ids,
                    first_online_date=stamp,
                    publication_date=stamp,
                    year=day.year,
                    journal=j.get("title") or p["journal"],
                    recency_status="recent_publication",
                )
                if eligible(p, spec):
                    found[p["key"]] = p
        if len(items) < 100 or (page + 1) * 100 >= msg["hitCount"]:
            break
        nxt = msg.get("nextCursorMark")
        if not nxt or nxt == cursor:
            raise IncompleteJournalScan("Catalog pagination failed")
        cursor = nxt
    else:
        raise IncompleteJournalScan("Catalog page limit")
    return list(found.values())


def online(spec, today, http):
    found = {}
    journals = spec["journals"]
    jobs = [(europe, spec)] + [
        (crossref, dict(spec, journals=journals[i : i + 5]))
        for i in range(0, len(journals), 5)
    ]
    for provider, part in jobs:
        try:
            papers = provider(part, today, http)
        except (
            requests.RequestException,
            TimeoutError,
            IncompleteJournalScan,
            KeyError,
            TypeError,
            AttributeError,
            ValueError,
        ):
            logging.getLogger(__name__).warning(
                "Supplementary journal batch unavailable"
            )
            continue
        for p in papers:
            old = found.get(p["key"])
            if not old or (not old.get("abstract") and p.get("abstract")):
                found[p["key"]] = p
    return list(found.values())


def crossref(spec, today, http):
    # Query both print and electronic identifiers. Recheck identity and dates locally.
    codes = sorted({c for row in spec["journals"] for c in row["aliases"]})
    start = today - timedelta(days=13)
    found = {}
    for offset in range(0, len(codes), 10):
        filters = [f"issn:{c}" for c in codes[offset : offset + 10]] + [
            "type:journal-article",
            f"from-online-pub-date:{start}",
            f"until-online-pub-date:{today}",
        ]
        cursor = "*"
        for page in range(6):
            params = {
                "cursor": cursor,
                "rows": 100,
                "filter": ",".join(filters),
                "select": "DOI,type,title,container-title,author,ISSN,published-online,abstract,URL",
            }
            msg = _get(http, CROSSREF + "/works", params, timeout=12)["message"]
            rows = msg["items"]
            for raw in rows:
                stamp = _crossref_date(raw.get("published-online"))
                try:
                    day = date.fromisoformat(stamp)
                except ValueError:
                    continue
                if not start <= day <= today:
                    continue
                p = parse_crossref_journal_work(raw)
                if not p or not doi_key(p) or p["title"] == "(Untitled)":
                    continue
                p["issns"] = raw.get("ISSN") or []
                if not eligible(p, spec):
                    continue
                p.update(first_online_date=stamp, recency_status="recent_publication")
                found[p["key"]] = p
            if len(rows) < 100 or (page + 1) * 100 >= msg["total-results"]:
                break
            nxt = msg.get("next-cursor")
            if not nxt or nxt == cursor:
                raise IncompleteJournalScan("Catalog pagination failed")
            cursor = nxt
        else:
            raise IncompleteJournalScan("Catalog page limit")
    return list(found.values())


def choose(queues, spec, limit):
    # Round-robin within equal priorities. Deduplicate before spending slots.
    candidates = {}
    for sid, queue in queues.items():
        for i, record in enumerate(queue):
            p = record["paper"]
            if p.get("is_retracted") or re.search(
                r"^(correction|erratum|retraction|corrigendum|editorial|withdrawn)\b|\bannual award$",
                p.get("title", ""),
                re.I,
            ):
                continue
            doi = doi_key(p)
            key = (
                ("doi", doi) if doi and not p.get("record_type") else ("key", p["key"])
            )
            tier = match(p, spec).get("tier", 6)
            topic = relevant(p, spec)
            supplement = any(
                doi.startswith(prefix) for prefix in spec.get("secondary_prefixes", [])
            ) or norm(p.get("journal")).startswith("frontiers in ")
            article = publication_kind(p) == "journal_article" and not re.search(
                "university archive|institutional repository",
                p.get("journal") or "",
                re.I,
            )
            rank = (
                0
                if tier == 1
                else (
                    1
                    if tier == 2 and topic
                    else (
                        2
                        if tier in (3, 4) or (tier == 5 and topic)
                        else 3 if topic else 4 if tier < 6 else 5
                    )
                )
            )
            if supplement:
                rank = 4 if topic else 6
            if not article:
                rank = 7
            review = bool(
                re.search(
                    r"\b(systematic review|meta.analysis|scoping review|umbrella review)\b",
                    p.get("title", ""),
                    re.I,
                )
            )
            score = (rank, not topic, not bool(p.get("abstract")), not review, i)
            if key not in candidates or score < candidates[key][0]:
                candidates[key] = (score, sid, record, tier)
    ordered = sorted(candidates.values(), key=lambda v: v[0])
    selected = []
    later = []
    counts = {}
    core = 0
    for item in ordered:
        score, sid, r, tier = item
        journal = norm(match(r["paper"], spec).get("name") or r["paper"].get("journal"))
        if (tier == 1 and core >= 7) or (journal and counts.get(journal, 0) >= 3):
            later.append(item)
            continue
        selected.append(item)
        counts[journal] = counts.get(journal, 0) + 1
        core += int(tier == 1)
    # Extra core papers precede unrelated items and repository records.
    result = (
        [x for x in selected if x[0][0] <= 4]
        + later
        + [x for x in selected if x[0][0] > 4]
    )
    return [(sid, r) for _, sid, r, _ in result[:limit]]

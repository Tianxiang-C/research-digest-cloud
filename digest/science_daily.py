"""Static, multipart-friendly daily science brief. Does not send or mark delivery."""

import hashlib
import json
import re
import time
from html import escape
from . import brief_editor as ed, checkpoint
from .publication import eligible_for_details, publication_label
from .settings import env
from .state import global_delivery_at


def identity(p):
    if p.get("record_type"):
        return ("event", p["key"])
    return ("work", ed._link(p) or p["key"])


def selection_view(state):
    # Suppress alternate IDs of a work already acknowledged by SMTP.
    seen = {
        identity(r["paper"])
        for r in state["papers"].values()
        if global_delivery_at(r) or r.get("daily_notified_at")
    }
    return dict(
        state,
        papers={
            k: r for k, r in state["papers"].items() if identity(r["paper"]) not in seen
        },
    )


def fingerprint(p, english_first=False):
    parts = [
        "science-v1",
        "deepseek-flash",
        "deepseek-v4-pro",
        ed.EN_SELECT if english_first else ed.SELECT,
        ed.EN_AUDIT if english_first else ed.AUDIT,
        ed.PLAN,
        ed._link(p),
        p.get("title"),
        p["abstract"],
    ]
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()


def validate(p, raw, english_first=False):
    value = json.loads(raw)
    card = value["card"]
    if value["category"] not in ed.CATEGORIES:
        raise ValueError("category")
    if card["quotes"] != ed.excerpt(p, card["ids"]):
        raise ValueError("quote")
    for f in (ed.EN_FIELDS if english_first else ed.FIELDS):
        if f == "terms":
            if ed.glossary(card[f], p) != card[f]:
                raise ValueError("terms")
        elif f != "quotes":
            basis = {"abstract": " ".join(card["quotes"])} if f == "zh" else p
            if ed.field(f, card[f], basis) != card[f]:
                raise ValueError("changed")
    if english_first and "keywords" in card:
        tags = card["keywords"]
        lines = ed.split_sentences(p["abstract"])
        if not isinstance(tags, list) or not 1 <= len(tags) <= 8:
            raise ValueError("keywords")
        if any(ed.keyword(tag, lines, p["abstract"]) != tag for tag in tags):
            raise ValueError("keywords")
    return value


def edit(papers, cfg, stats):
    settings = cfg["settings"]
    en = bool(settings.get("_catalog"))
    cache = (settings.get("ai") or {}).get("cache_enabled") is True
    budget = min(30, int(settings["dual_delivery"].get("daily_ai_max_records", 30)))
    done = {}
    pending = {}
    items = papers.items()
    if en:
        from .catalog import choose

        budget = min(6, budget)
        ranked = choose(
            {
                "pool": [
                    dict(paper=p, key=k) for k, p in items if not p.get("record_type")
                ]
            },
            settings["_catalog"],
            len(papers),
        )
        items = [(r["key"], r["paper"]) for _, r in ranked]
    for k, p in items:
        if en and len(done) + len(pending) >= budget:
            break
        if (
            p.get("record_type") in {"citation_growth", "citing_work"}
            or not ed._link(p)
            or not eligible_for_details(p, settings)
        ):
            continue
        abstract = p.get("abstract")
        if (
            not isinstance(abstract, str)
            or not abstract.strip()
            or len(abstract) > 16000
        ):
            continue
        if ed.privacy_reason(ed._PROB.sub(ed.readable, abstract)) not in (
            None,
            "latin_run",
        ):
            continue
        if cache:
            hit = checkpoint.read_batch(
                fingerprint(p, en), lambda raw: validate(p, raw, en)
            )
            if hit:
                done[k] = hit
                stats["hits"] += 1
                continue
        if len(pending) < budget:
            pending[k] = p
    if not env("DEEPSEEK_API_KEY"):
        return done
    deadline = time.monotonic() + 480

    def send(prompt, obj, log):
        if time.monotonic() >= deadline:
            raise TimeoutError
        stats["requests"] += 1
        return ed.request(prompt, obj, log)

    for start in range(0, len(pending), 15):
        batch = {k: pending[k] for k in list(pending)[start : start + 15]}
        state = ed.generate(batch, lambda _: None, send, english_first=en)
        if en:
            stats.setdefault("calls", []).extend(
                {
                    k: v
                    for k, v in call.items()
                    if k
                    in (
                        "key",
                        "stage",
                        "model",
                        "returned_model",
                        "utc",
                        "usage",
                        "status",
                        "failure",
                    )
                }
                for call in state["calls"]
            )
            stats.setdefault("checks", {}).update(state["history"])
        counts = stats.setdefault("translation_checks", {})
        for k, events in state["history"].items():
            for event in events:
                if event["field"] == "zh":
                    code = event["stage"] + "_" + event["reason"]
                    counts[code] = counts.get(code, 0) + 1
                    stats.setdefault("translation_events", {}).setdefault(k, []).append(
                        code
                    )
        for group in state["sections"]:
            category = next(
                (x for x, v in ed.CATEGORIES.items() if v[0] == group["topic_zh"]),
                "other",
            )
            for i in group["items"]:
                k = i["key"]
                item = done[k] = dict(category=category, card=state["approved"][k])
                if cache and k in state["complete"] and category != "other":
                    try:
                        checkpoint.write_batch(
                            fingerprint(batch[k], en),
                            validate(batch[k], json.dumps(item), en),
                        )
                    except (OSError, TypeError, KeyError, ValueError):
                        stats["cache_errors"] += 1
    return done


def render(sections, now, cfg):
    papers = {}
    seen = set()
    for _, rows, _ in sections:
        for p in rows:
            uid = identity(p)
            if uid in seen:
                continue
            seen.add(uid)
            papers[f"S{len(papers)+1}"] = p
    stats = cfg["_science_stats"] = dict(
        selected=len(papers), requests=0, hits=0, cache_errors=0
    )
    works = [
        p
        for p in papers.values()
        if p.get("record_type") not in {"citation_growth", "citing_work"}
    ]
    stats.update(
        works=len(works),
        events=len(papers) - len(works),
        abstracts=sum(bool((p.get("abstract") or "").strip()) for p in works),
        links=sum(bool(ed._link(p)) for p in papers.values()),
    )
    from .abstract_recovery import recover

    recover(papers, cfg["settings"], stats)
    stats["available_after"] = sum(
        bool((p.get("abstract") or "").strip())
        for p in papers.values()
        if p.get("record_type") not in {"citation_growth", "citing_work"}
    )
    stats["english_first"] = bool(cfg["settings"].get("_catalog"))
    fields = ed.EN_FIELDS if stats["english_first"] else ed.FIELDS
    edited = edit(papers, cfg, stats)
    stats["complete"] = sum(
        all(item["card"].get(f) for f in fields) for item in edited.values()
    )
    stats["edited"] = len(edited)
    return format_email(papers, edited, now, stats)


def format_email(papers, edited, now, stats):
    groups = {
        **ed.CATEGORIES,
        "other": ("独立阅读", "Independent reading"),
        "index": ("更多文献", "Further reading"),
        "citations": ("新发现的施引论文", "Newly discovered citing papers"),
        "events": ("被引计数变化", "Citation count changes"),
    }
    english = stats.get("english_first")
    header = f"双语科学速递 · {now:%Y-%m-%d}"
    plain = [header, "导读根据公开摘要编写。[…] 表示省略。"]
    if english:
        header = f"Research Digest · {now:%d %b %Y}"
        plain = [
            header,
            "Abstract-based briefs · Key terms in Chinese · […] indicates a gap.",
        ]
    html = [
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head><body style="margin:0"><div style="margin:auto;max-width:650px;padding:16px;font:16px/1.65 Arial,sans-serif;color:#18393c;overflow-wrap:anywhere;word-break:break-word">',
        f'<h1 style="font-size:23px">{header}</h1><p>{plain[1]}</p>',
    ]
    if english:
        html[0] = html[0].replace('lang="zh-CN"', 'lang="en"')
    for cat, (zh, en) in groups.items():
        keys = [
            k
            for k in papers
            if {
                "citation_growth": "events",
                "citing_work": "citations",
            }.get(
                papers[k].get("record_type"), edited.get(k, {}).get("category", "index")
            )
            == cat
        ]
        if not keys:
            continue
        if english:
            zh, en = en, zh
        html.append(
            f'<h2 style="border-top:2px solid #116457;padding-top:10px;font-size:19px;color:#116457">{escape(zh)} · {escape(en)}</h2>'
        )
        plain.append(f"\n{zh} · {en}")
        if cat == "citations":
            note = "以下引用关系为近期检索发现。论文发表日期可能更早。"
            plain.append(note)
            html.append("<p>" + escape(note) + "</p>")
        for k in keys:
            p = papers[k]
            c = edited.get(k, {}).get("card", {})
            link = ed._link(p)
            title = p.get("title") or "文献记录"
            extra = ""
            if p.get("record_type") == "citation_growth":
                title = p.get("citation_target_title") or title
                extra = f"被引次数 {p.get('citation_from_count')} → {p.get('citation_to_count')}"
            citing = p.get("record_type") == "citing_work"
            date_label = (
                "发表 " + p["citing_paper_publication_date"]
                if citing and p.get("citing_paper_publication_date")
                else p.get("year")
            )
            info = " · ".join(
                str(x)
                for x in [publication_label(p), p.get("journal"), date_label, extra]
                if x
            )
            label = c.get("label", title)
            source = title if label != title else "论文原文"
            html.append(
                f'<h3 style="font-size:18px;margin-bottom:4px">{escape(label)}</h3>'
            )
            plain.extend(["", label])
            lines = [
                c.get("headline_zh"),
                info,
                c.get("lead"),
                c.get("lead_zh"),
                c.get("context"),
            ]
            for group, name in ed.KEYWORD_GROUPS.items():
                tags = [t["zh"] for t in c.get("keywords", []) if t["group"] == group]
                if tags:
                    lines.append(f"{name} · " + " / ".join(tags))
            if c.get("terms"):
                lines.append(
                    "Key terms · "
                    + "   /   ".join(t["en"] + " — " + t["zh"] for t in c["terms"])
                )
            if c.get("quotes"):
                lines += [
                    ("Original excerpt · " if english else "摘要原句 · ")
                    + " […] ".join(c["quotes"])
                ]
                if c.get("zh"):
                    lines.append("参考译文 · " + c["zh"])
            for line in filter(None, lines):
                plain.append(line)
                style = "margin:7px 0"
                if line.startswith("Key terms · "):
                    style += ";background:#e6f1eb;padding:10px;font-size:14px"
                if line.startswith("Original excerpt · "):
                    style += ";border-left:3px solid #b68953;padding-left:12px;font:16px/1.55 Georgia,serif"
                html.append(f'<p style="{style}">' + escape(line) + "</p>")
            if link:
                plain.extend([source, link])
                html.append(
                    f'<a style="color:#006455" href="{escape(link)}">{escape(source)} ↗</a>'
                )
            if citing:
                target_id = str(p.get("citation_work_id") or "")
                target = str(p.get("citation_target_title") or target_id)
                plain.append("引用了 " + target)
                if re.fullmatch(r"W[0-9]+", target_id):
                    target_url = "https://openalex.org/" + target_id
                    plain.append(target_url)
                    html.append(
                        f'<p>引用了 <a href="{target_url}">{escape(target)}</a></p>'
                    )
                else:
                    html.append("<p>引用了 " + escape(target) + "</p>")
            plain.append(p.get("apa7", ""))
    html.append("</div></body></html>")
    body = "".join(html)
    # Keep the complete plain version. Avoid clipping long HTML in inboxes.
    if len(body.encode()) > 95000 and edited:
        lean = {
            k: dict(
                item,
                card={
                    f: x
                    for f, x in item["card"].items()
                    if f not in ("context", "quotes", "zh")
                },
            )
            for k, item in edited.items()
        }
        if any(
            "quotes" in i["card"] or "context" in i["card"] for i in edited.values()
        ):
            stats["compact_html"] = True
            body = format_email(papers, lean, now, stats)[0].replace(
                "[…] 表示省略。", "完整摘录见纯文本版和论文原文。"
            )
    return body, "\n".join(plain)

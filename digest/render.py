from __future__ import annotations

import html
from datetime import datetime

from .citation import apa7, apa7_html
from .publication import publication_kind, publication_label

STYLE = """
body{margin:0;background:#f6f7f9;color:#202b38;font:15px/1.75 -apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans SC',sans-serif}
.wrap{max-width:760px;margin:25px auto;padding:30px;background:#fff;border:1px solid #e8eaed;border-radius:12px}
h1{font-size:24px;line-height:1.3;margin:0}h2{font-size:19px;margin-top:30px;border-top:1px solid #e5e9ed;padding-top:20px}
h3{font-size:16px;margin:18px 0 8px}.tag{font-size:12px;color:#486477}.muted{color:#6b7280}.paper{margin-top:18px;padding:18px;background:#fafbfc;border:1px solid #e8ecf0;border-radius:9px}
.citation{color:#334155;font-size:13px;overflow-wrap:anywhere}a{color:#0b6470;text-decoration:none}.intro{white-space:pre-line}.f{margin:5px 0}
.why{background:#edf7f5;border-left:3px solid #0b6470;padding:9px 12px;border-radius:5px;margin:9px 0;font-size:13px}
.priority{color:#0b6470;font-size:12px;font-weight:600}.source-refs{font-size:12px;color:#64748b}
.match{margin:7px 0;font-size:12px;color:#486477}.match-item{display:inline-block;background:#edf3f6;border:1px solid #dee8ef;padding:1px 7px;margin:2px 4px 2px 0;border-radius:10px}
.paper.compact{padding:11px 14px;margin-top:9px;background:#fff}
.paper.compact h3{font-size:14px;margin:4px 0}.paper.compact .citation{font-size:12px}
.brief-excerpt{border-left:2px solid #d7e5e8;padding-left:10px;margin:9px 0;color:#475569;font-size:13px}
.brief-ai{border-left:3px solid #0b6470;padding:8px 11px;margin:9px 0;background:#f0f8f7;font-size:13px}
.section-summary{font-size:13px;color:#475569;margin:8px 0 14px}
"""


def esc(value) -> str:
    return html.escape(str(value or ""), quote=True)


def paragraphs(value: str) -> str:
    return "".join(f"<p>{esc(p)}</p>" for p in str(value or "").split("\n\n") if p.strip())


def source_badges(paper: dict) -> tuple[str, str]:
    """Authoritative source provenance recorded in state, not model-generated."""
    sources = list(dict.fromkeys(paper.get("matched_sources") or []))
    if not sources:
        return "", ""
    tags = "".join(f"<span class='match-item'>{esc(name)}</span>" for name in sources)
    return ("<div class='match'><strong>命中来源：</strong>" + tags + "</div>",
            "命中来源：" + "、".join(str(name) for name in sources))


def topic_badges(paper: dict) -> tuple[str, str]:
    if ("scholar_classification" not in paper
            and "topic_classification" not in paper):
        return "", ""
    labels = list(dict.fromkeys(paper.get("topic_labels") or []))
    labels = labels or ["其他研究／未分类"]
    tags = "".join(f"<span class='match-item'>{esc(name)}</span>" for name in labels)
    return ("<div class='match'><strong>研究标签：</strong>" + tags + "</div>",
            "研究标签：" + "、".join(str(name) for name in labels))


def make_section(sub: dict, papers: list[dict], analysis: dict) -> tuple[str, str]:
    by_key = {x["key"]: x for x in analysis.get("papers", [])}
    unit = ("条研究动态" if any(p.get("record_type") in
             {"citation_growth", "citing_work"} for p in papers)
            else "篇")
    html_parts = [f"<h2>{esc(sub['name'])} · {len(papers)} {unit}{esc(sub.get('section_label', '待推送'))}</h2>",
                  f"<div class='intro'>{paragraphs(analysis.get('overview',''))}</div>"]
    md = [f"## {sub['name']} · {len(papers)} {unit}\n", analysis.get("overview", ""), ""]
    ordinary = [p for p in papers if p.get("record_type") not in
                {"citation_growth", "citing_work"}]
    detailed = sum(p["key"] in by_key for p in ordinary)
    brief = len(ordinary) - detailed
    if ordinary:
        summary = (f"每日简报：{detailed} 篇 AI 快读，{brief} 篇书目／公开摘要节选；深度分析留给周报。"
                   if sub.get("brief_only") and detailed else
                   "每日简报：AI 快读未启用或暂不可用；仅显示书目信息与公开摘要节选。"
                   if sub.get("brief_only") else
                   f"阅读层级：{detailed} 篇 AI 重点解读，"
                   f"{brief} 篇简要书目／公开摘要节选；非重点论文不调用 AI 生成结论。")
        html_parts.append(f"<p class='section-summary'>{esc(summary)}</p>")
        md.extend([summary, ""])
    if sub.get("backlog_remaining", 0):
        days = int(sub.get("backlog_oldest_days") or 0)
        age = f"；其中最久已等待 {days} 天" if days else ""
        reminder = (f"本订阅另有 {sub['backlog_remaining']} 条学术记录仍保留待推送"
                    f"{age}。后续文摘将交替选取较新与较旧记录；"
                    "未将它们标记为已发送。")
        html_parts.append(f"<p class='tag'>{esc(reminder)}</p>")
        md.extend([reminder, ""])
    if sub.get("mode") in {"scholar", "journal"}:
        new_papers = [p for p in papers
                      if p.get("record_type") not in {"citation_growth", "citing_work"}]
        counts = {}
        for p in new_papers:
            for label in p.get("topic_labels") or ["其他研究／未分类"]:
                counts[label] = counts.get(label, 0) + 1
        if counts:
            intro = ("学者新论文分类：" if sub.get("mode") == "scholar"
                     else "期刊新论文分类：")
            summary = intro + "；".join(
                f"{label} {count} 篇" for label, count in counts.items())
            html_parts.append(f"<p class='tag'>{esc(summary)}</p>")
            md.extend([summary, ""])
    if analysis.get("synthesis_refs"):
        numbered = {p["key"]: i for i, p in enumerate(papers, 1)}
        nums = [str(numbered[k]) for k in analysis["synthesis_refs"] if k in numbered]
        if nums:
            refs = "、".join(nums)
            html_parts.append(f"<p class='source-refs'>跨研究综合参考：本期第 {esc(refs)} 篇重点论文（以实际阅读范围为准）</p>")
            md.extend([f"跨研究综合依据：本期第 {refs} 篇重点论文（以各篇实际可得正文或摘要为准）", ""])
    for index, paper in enumerate(papers, 1):
        if paper.get("record_type") == "citing_work":
            title = esc(paper.get("title"))
            target = esc(paper.get("citation_target_title") or paper.get("citation_work_id"))
            scholar = esc(paper.get("citation_scholar"))
            original_date = paper.get("citing_paper_publication_date") or "日期未知"
            discovered = paper.get("citation_detected_on") or ""
            doi = str(paper.get("doi") or "")
            href = ("https://doi.org/" + doi if doi else
                    "https://openalex.org/works/" + str(paper.get("citing_work_id") or ""))
            cite = paper.get("apa7") or ""
            matches = list(dict.fromkeys(paper.get("matched_subscriptions") or [sub["name"]]))
            tags = "".join(f"<span class='match-item'>{esc(name)}</span>" for name in matches)
            source_html, source_md = source_badges(paper)
            topic_html, topic_md = topic_badges(paper)
            html_parts.append(
                f"<div class='paper'><h3>{index}. 首次发现的施引论文：{title}</h3>"
                f"<p class='tag'>该论文引用了：{target}（学者：{scholar}）</p>"
                f"<p class='tag'>施引论文发表日期：{esc(original_date)} · "
                f"本系统首次发现引用关系：{esc(discovered)}</p>"
                f"<div class='match'><strong>命中订阅：</strong>{tags}</div>"
                + source_html + topic_html +
                "<p class='tag'>首次发现不等于施引论文首次发表；"
                "引用关系来自 OpenAlex，不代表已覆盖所有引用。</p>"
                f"<p class='citation'>{esc(cite)}</p>"
                f"<p><a href='{esc(href)}' rel='noopener noreferrer'>查看施引论文</a></p></div>")
            md.extend([
                f"### {index}. 首次发现的施引论文：{paper.get('title')}",
                f"该论文引用了：{paper.get('citation_target_title')}（学者：{paper.get('citation_scholar')}）",
                f"施引论文发表日期：{original_date}",
                f"首次发现引用关系：{discovered}",
                "说明：首次发现不等于本周新发表；引用关系来自 OpenAlex。",
                "命中订阅：" + "、".join(str(name) for name in matches),
                "APA 7：" + cite, "施引论文：" + href, "",
            ])
            if source_md:
                md.append(source_md)
            if topic_md:
                md.append(topic_md)
            continue
        if paper.get("record_type") == "citation_growth":
            title = esc(paper.get("citation_target_title") or paper.get("title"))
            scholar = esc(paper.get("citation_scholar"))
            delta = int(paper.get("citation_delta") or 0)
            before = int(paper.get("citation_from_count") or 0)
            after = int(paper.get("citation_to_count") or 0)
            doi = str(paper.get("doi") or "")
            href = ("https://doi.org/" + doi if doi else
                    "https://openalex.org/works/" + str(paper.get("citation_work_id") or ""))
            url = esc(href)
            matches = list(dict.fromkeys(paper.get("matched_subscriptions") or [sub["name"]]))
            tags = "".join(f"<span class='match-item'>{esc(name)}</span>" for name in matches)
            source_html, source_md = source_badges(paper)
            topic_html, topic_md = topic_badges(paper)
            html_parts.append(
                f"<div class='paper'><h3>{index}. 被引动态：{title}</h3>"
                f"<p class='tag'>监测学者：{scholar} · OpenAlex 被引计数 {before} → {after}（+{delta}）</p>"
                f"<div class='match'><strong>命中订阅：</strong>{tags}</div>"
                + source_html + topic_html +
                "<p class='tag'>这是数据库计数变化，不代表已核实具体施引论文及其发表日期。</p>"
                f"<p><a href='{url}' rel='noopener noreferrer'>查看被引作品</a></p></div>")
            md.extend([
                f"### {index}. 被引动态：{paper.get('citation_target_title') or paper.get('title')}",
                f"监测学者：{paper.get('citation_scholar')}",
                f"OpenAlex 被引计数：{before} → {after}（+{delta}）",
                "说明：这是数据库引用计数变化，不代表已核实具体新增施引论文。",
                "命中订阅：" + "、".join(str(name) for name in matches),
                "被引作品：" + href, "",
            ])
            if source_md:
                md.append(source_md)
            if topic_md:
                md.append(topic_md)
            continue
        item = by_key.get(paper["key"])
        cite = paper.get("apa7") or apa7(paper)
        rich_cite = paper.get("apa7_html") or apa7_html(paper)
        url = "https://doi.org/" + paper["doi"] if paper.get("doi") else paper.get("landing_page", "")
        a = f"<a href='{esc(url)}' rel='noopener noreferrer'>查看论文 / DOI</a>" if url.startswith("https://") else ""
        title = esc(paper["title"])
        star = bool(item and paper.get("priority_rank"))
        label = " · 重点解读" if star else ""
        kind = publication_kind(paper)
        # For AI-analyzed items show the actual verified read scope; do
        # not contradict "AI 快读（全文节选级）" with "来源：...摘要级".
        evidence = ("资料说明级" if kind == "research_record"
                    else ((item or {}).get("evidence_level") or
                          ("摘要级" if paper.get("abstract") else "标题级")))
        kind_label = publication_label(paper)
        origin = str(paper.get("abstract_source") or "").strip()
        origin_label = (f" · 摘要来源：{origin}" if origin in {"Crossref", "Europe PMC", "PubMed"}
                        else "")
        sources = [x for x in (paper.get("metadata_sources") or [])
                   if x in {"OpenAlex", "Crossref", "Europe PMC", "PubMed"}]
        source_label = (" · 书目来源：" + " + ".join(sources)) if sources else ""
        detail_label = f"{kind_label} · {evidence}{origin_label}{source_label}{label}"
        css = "paper compact" if sub.get("brief_only") or not item else "paper"
        html_parts.append(f"<div class='{css}'><h3>{index}. {title}</h3><div class='tag'>{esc(paper.get('journal'))} · {esc(paper.get('year'))} · {esc(detail_label)}</div>")
        md.extend([f"### {index}. {paper['title']}", f"来源：{paper.get('journal','')} · {paper.get('year','')} · {detail_label}"])
        matches = list(dict.fromkeys(paper.get("matched_subscriptions") or [sub["name"]]))
        if matches:
            tags = "".join(f"<span class='match-item'>{esc(name)}</span>" for name in matches)
            html_parts.append("<div class='match'><strong>命中订阅：</strong>" + tags + "</div>")
            md.append("命中订阅：" + "、".join(str(name) for name in matches))
        source_html, source_md = source_badges(paper)
        if source_html:
            html_parts.append(source_html)
            md.append(source_md)
        topic_html, topic_md = topic_badges(paper)
        if topic_html:
            html_parts.append(topic_html)
            md.append(topic_md)
        if item and sub.get("brief_only"):
            # Compact AI notes never impersonate the weekly detailed analysis.
            level = item.get("evidence_level") or (
                "摘要级" if paper.get("abstract") else "标题级")
            scope = ("，非全文" if level in {"摘要级", "标题级"} else
                     "，仅节选" if level == "全文节选级" else "")
            note = item.get("summary", "")
            html_parts.append(
                "<div class='brief-ai'><strong>AI 快读（" + esc(level + scope)
                + "）：</strong>" + esc(note) + "</div>")
            md.append("**AI 快读（" + level + scope + "）：** " + note)
            if item.get("quality_note"):
                warning = str(item["quality_note"])
                html_parts.append("<p class='tag'><strong>自动核验：</strong>"
                                  + esc(warning) + "</p>")
                md.append("自动核验：" + warning)
            if str(item.get("source_url") or "").startswith("https://"):
                full_url = str(item["source_url"])
                html_parts.append("<p class='tag'><a href='" + esc(full_url) +
                                  "' rel='noopener noreferrer'>查看 AI 阅读的 OA 来源</a></p>")
                md.append("AI 阅读的开放获取来源：" + full_url)
            html_parts.append(
                f"<p class='citation'><strong>APA 7：</strong>{rich_cite}</p><p>{a}</p></div>")
            md.extend([f"APA 7：{cite}", f"原文：{url}", ""])
            continue
        if not item:
            # Unprocessed rows retain only an attributed original excerpt.
            # Only show an attributed, bounded excerpt of the source abstract.
            # OSF/data repositories are not journal articles: do not
            # reproduce their archive descriptions as if research abstracts.
            raw_abstract = (" ".join(str(paper.get("abstract") or "").split())
                            if kind == "journal_article" else "")
            snippet_limit = max(0, min(500, int(sub.get("brief_excerpt_chars", 220))))
            excerpt = raw_abstract[:snippet_limit].rstrip() if snippet_limit else ""
            if raw_abstract and snippet_limit and len(raw_abstract) > snippet_limit:
                excerpt += "…"
            if excerpt:
                html_parts.append(
                    "<p class='brief-excerpt'><strong>公开摘要原文节选（非 AI 解读）：</strong>"
                    + esc(excerpt) + "</p>")
                md.append("公开摘要原文节选（非 AI 解读）：" + excerpt)
            else:
                html_parts.append(
                    "<p class='tag'>未提供可用摘要或已关闭节选；"
                    "仅列出书目信息，不推断研究发现。</p>")
                md.append("未提供可用摘要节选；不推断研究发现。")
            html_parts.append(
                f"<p class='citation'><strong>APA 7：</strong>{rich_cite}</p>"
                f"<p>{a}</p></div>")
            md.extend([f"APA 7：{cite}", f"原文：{url}", ""])
            continue
        names = [str(x.get("name") or "") for x in paper.get("authors") or []
                 if isinstance(x, dict) and x.get("name")]
        affiliations = [str(x) for x in paper.get("affiliations") or [] if x]
        if names:
            html_parts.append(f"<p class='tag'><strong>作者：</strong>{esc('、'.join(names))}</p>")
            md.append("作者：" + "、".join(names))
        if affiliations:
            limited = affiliations[:6]
            label_inst = "；".join(limited) + ("；等" if len(affiliations) > 6 else "")
            html_parts.append(f"<p class='tag'><strong>作者机构：</strong>{esc(label_inst)}</p>")
            md.append("作者机构：" + label_inst)
        if paper.get("first_online_date"):
            html_parts.append(f"<p class='tag'>已核验首次在线发表：{esc(paper['first_online_date'])}（PubMed）</p>")
            md.append("已核验首次在线发表：" + paper["first_online_date"] + "（PubMed）")
        if item:
            evidence_level = item.get("evidence_level") or (
                "摘要级" if paper.get("abstract") else "标题级")
            html_parts.append("<p class='tag'>AI 阅读范围：" + esc(evidence_level) + "</p>")
            md.append("AI 阅读范围：" + evidence_level)
            if item.get("quality_note"):
                warning = str(item["quality_note"])
                html_parts.append("<p class='tag'><strong>自动核验：</strong>"
                                  + esc(warning) + "</p>")
                md.append("自动核验：" + warning)
            if str(item.get("source_url") or "").startswith("https://"):
                html_parts.append("<p class='tag'><a href='" + esc(item["source_url"]) +
                                  "' rel='noopener noreferrer'>查看 AI 阅读的 OA 来源</a></p>")
                md.append("AI 阅读的开放获取来源：" + item["source_url"])
            why = paper.get("why_read")
            if why:
                html_parts.append(f"<div class='why'><strong>为什么值得读：</strong>{esc(why)}</div>")
                md.append(f"**为什么值得读：** {why}\n")
            for key, label in [("summary", "研究概览"), ("method", "研究方法"), ("findings", "主要发现"), ("limitations", "局限与注意")]:
                if item.get(key):
                    html_parts.append(f"<div class='f'><strong>{label}：</strong>{paragraphs(item[key])}</div>")
                    md.append(f"**{label}：** {item[key]}\n")
        html_parts.append(f"<p class='citation'><strong>APA 7：</strong>{rich_cite}</p><p>{a}</p></div>")
        md.extend([f"APA 7：{cite}", f"原文：{url}", ""])
    return "".join(html_parts), "\n".join(md)


def render_digest(sections: list[tuple[dict, list[dict], dict]], now: datetime,
                  title_prefix: str = "个人学术文摘") -> tuple[str, str]:
    date = now.strftime("%Y-%m-%d")
    title = f"{title_prefix} · {date}"
    blocks, mdparts = [], [f"# {title}", "", "数据来源：OpenAlex、Crossref、Europe PMC；PubMed 对部分 DOI 补充首次在线日期核验。AI 解读依据每篇实际获取的正文、正文节选或摘要，并标记阅读范围；引用由 CSL APA 样式格式化。", ""]
    for sub, papers, analysis in sections:
        h, m = make_section(sub, papers, analysis)
        blocks.append(h)
        mdparts.append(m)
    daily_has_ai = any(bool(analysis.get("papers")) for _, _, analysis in sections)
    ending = (
        "说明：日报 AI 快读优先使用可取得的开放获取全文，"
        "部分全文仅提取重点章节；其他文章依据摘要或标题。逐篇标注阅读范围，未完成 AI 的条目保留原文节选；请核对原文。"
        if title_prefix == "个人学术简报" and daily_has_ai else
        "说明：本期日报仅依据数据库书目信息和可得公开摘要；"
        "未生成 AI 结论。请点击 DOI 核实原文。"
        if title_prefix == "个人学术简报" else
        "免责声明：仅逐篇标明“全文级”的文章使用了可解析的全部正文文本；"
        "“全文节选级”只使用部分章节，其他只依据摘要或标题。"
        "自动数字核验只能排除部分明显无据的表述，不能证明统计解释正确。"
        "重要统计结果和引文请核对原文."
    )
    body = (f"<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{esc(title)}</title><style>{STYLE}</style></head><body><main class='wrap'><h1>{esc(title)}</h1>"
            f"<p class='muted'>按订阅主题汇总；可点击 DOI 查看原文。</p>{''.join(blocks)}<p class='muted'>{esc(ending)}</p></main></body></html>")
    mdparts.append("---\n" + ending)
    return body, "\n".join(mdparts)

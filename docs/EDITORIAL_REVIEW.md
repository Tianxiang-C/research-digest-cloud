# Editorial digest vNext (staged)
 
Opt-in only, until synthetic CI and a no-mail preview are validated. No change to production configuration or schedule.

In the PRIVATE runtime configuration, settings.dual_delivery.review_style enables one issue-wide Chinese narrative, deterministic author/year citations and a single APA bibliography for daily and weekly dual delivery. Citations use structured surnames where available; literal names otherwise. Same-author/year ambiguity has a numbered disambiguator. Citation-count events are not papers; actual citing articles enter the normal evidence workflow and retain citation relationship provenance. Duplicate DOI/openalex works are deduplicated in presentation; delivery receipts remain untouched.

settings.editorial_priority.enabled activates prioritization before the daily cap and weekly shortlist; oldest slots are reserved in the daily queue. OpenAlex source 2-year mean citedness and author h-index are bounded proxies, not JCR or CAS quartiles. Verified quartiles can be provided by ISSN in the private settings: quartile_system, quartile_year, journal_quartiles (each entry with quartile 1–4, system, year, category, source). No licensed dataset is bundled or inferred. Explicit priority_author_ids and tracked OpenAlex IDs add a bounded bonus. Missing indicators are neutral. No change to eligibility, and no paper is permanently discarded by priority. At most six bounded OpenAlex batch requests per selection, with soft fallback; metrics are not yet cached across runs.

The original layout and ordering remain the default until explicitly enabled. Weekly candidate-only preview remains a list; weekly formal review and daily review use the narrative when enabled. Existing legacy mode remains unchanged. Live AI factual accuracy, exact quartile data import, console controls, source/author metadata coverage, and SMTP delivery still require acceptance.

## No-mail live preview

After merge and CI, dispatch `digest.yml` from main with `mode=preview-editorial`. This temporarily enables editorial priority and review style in memory only; it never sends or changes delivery receipts or YAML. It writes preview-editorial HTML/Markdown to the private report directory, or samples previously notified journal papers if there are no pending records. No production flag changes. Verify the resulting private report before activation.

## Second editorial quality pass

The review uses one to four thematic paragraphs and at most four references per generated sentence. A conservative method guard checks within-/between-person claims and rejects the known CLPM/RI-CLPM conflation. Flagged notes are labeled explicitly. In review mode actual articles have their own daily cap; count-only events are separately capped (default 20) and summarized by scholar, not expanded as a title list. Actual citing articles retain a small priority bonus. Exact DOI Crossref author-only enrichment is bounded to 25 lookups/40 seconds; literal names remain when verified structure is unavailable. Old OpenAlex work IDs are backfilled transiently in at most two batches; selected candidate metric coverage is shown only in the private report, not public logs. Ranking combines bounded impact and existing configured relevance with oldest-record fairness. No formal quartile dataset is bundled; the live coverage and writing quality require another no-mail preview.

## Third pass: bounded partial success

Editorial mode limits initial daily note batches to four papers, uses compact number-free instructions, skips title-only model calls, and allows at most four additional split-batch calls within a soft time budget. Legacy daily processing is unchanged. For more than eight supported notes the review requests an exact-ID topic partition (up to eight per group); if unavailable it uses best-effort title similarity grouping. Each group is synthesized and validated independently; failed groups can split within a bounded call/time budget. Successful groups survive failures elsewhere; unsupported/failed references are explicitly cited without invented findings. No final all-or-nothing rewrite is required. The private report records finite aggregate diagnostic categories and coverage, not raw errors or model payloads. Actual API request counts may exceed the logical call budget because of existing provider fallback/retries. Preview with only count events may use historical papers without writing receipts. Real quality remains subject to another no-mail test.

## Fourth pass: compact editorial issue

Review mode defaults to at most 15 paper records per daily issue (`dual_delivery.review_daily_max_papers`, 1–30; also respects the existing daily cap). Count-only events remain separate. The full discovery/pending queue is retained; unselected records are not marked delivered. Review priority increases the bounded weight of existing topic/method/priority-term scores and reserves three ranked slots for each oldest slot within each subscription; round-robin across subscriptions remains. No new hard filter or licensed quartile dataset. For up to fifteen papers, the theme partition is capped at four groups; group drafting minimizes repetition. A single optional final polish uses only successfully integrated IDs, validates all references and evidence rules, and rejects longer output. It stays within the existing call/time budget; any failure retains the verified group drafts. The target is a few natural paragraphs, not a guarantee when partial failures occur. The legacy layout and weekly selection caps are unchanged; the actual topic relevance and quality require live preview.

## Fifth pass: preserve important findings

In review mode prioritize selected papers with core topic title matches, configured priority terms and real citing-work context for daily AI processing and topic group ordering. Flagged daily notes may receive up to three individual conservative source-only recovery attempts inside the existing daily soft deadline; all results must pass original validation plus additional brevity/method safeguards, and failed retries never restore rejected text. Cross-paper synthesis failures retain source-audited individual findings only if the extra method and basic evidence guards pass; mark them as individual findings, not integrated synthesis, and distinguish counts. Unverified results remain hidden. Legacy daily layout and official configuration remain unchanged. No change to citation tracking scope or quartile datasets.

## Recent citing-paper monitoring (opt-in)

`settings.scholar_citing_strategy: recent_window` uses OpenAlex `cites` plus a bounded publication-date window (default 90 days, 7–180). It checks up to 10 top monitored cited works per author regardless of lifetime citation count (configurable 1–10), at most one page of 100 recent citing records per target. It verifies each reference and date, rejects incomplete/duplicate results without advancing that target's baseline, and uses a separate cumulative seen registry. First complete observation is silent; older receipts are not replayed. `track_citing_papers` must still be enabled on each source. Default `snapshot` behavior is unchanged. Publication-date monitoring misses older works newly indexed outside the window; it is not a complete citation update feed. No production configuration is changed by this feature. See https://help.openalex.org/api/filtering/ and https://github.com/ourresearch/openalex-docs/blob/main/api-entities/works/filter-works.md.

## Sixth pass: independent source audit

Editorial mode now passes the complete abstract (up to 4,000 characters) and a larger bounded results cue to the single-paper reader. The issue-wide stage receives an ephemeral per-paper hand-off containing the abstract and any legally retrieved OA excerpt (up to 8,000 characters).

Before grouping or synthesizing, a separate verifier checks every usable draft note against that paper's own source. It must return one or more verbatim source sentences covering the supported findings or showing the contradiction; the application checks each quotation against that paper's supplied source. Contradicted, uncertain, unquotable, or verifier-unavailable notes are withheld from synthesis. The audit is fail-closed in editorial mode only.

Source excerpts and verifier quotations remain in memory for the current run. They are not written to public logs, reports, persistent state, or AI checkpoints. Per-paper checkpoints continue to contain only the validated summary output. Synthesis receives the source excerpt as well as the draft note and treats the source as authoritative. Every multi-reference synthesis sentence then receives a separate cross-reference audit: each cited paper must individually support the shared claim, and shared method alone is not a valid basis for grouping. Unsupported sentences cause the group to split or fall back to independent summaries.

## Seventh pass: comparative themes around a shared core construct

The group planner should not default to one singleton per paper when multiple studies share a substantive central construct but examine different predictor/outcome pathways. For example, adolescent studies may all examine depressive symptoms while separately testing body image, sleep/loneliness, or emotion regulation/eating behavior. These may form a comparative theme if the shared construct is central to each study's aims or findings.

The synthesis must explicitly compare the distinct relationships and their directions; it must not imply that the studies tested the same path or found identical effects. The sentence-level source audit remains mandatory: each cited paper must provide its own verbatim evidence for the clause attributed to it. Mentioning a construct only in background text is insufficient. Shared methods, broad discipline, or sample descriptors alone still cannot justify grouping.

This adjustment aims to reduce over-segmentation without weakening source verification. A failed comparison still falls back to independent summaries.


## Eighth pass: require specific variable-path comparisons

The live preview after the comparative-grouping change formed a two-paper group, but its only multi-reference sentence still foregrounded the shared RI-CLPM method and summarized findings vaguely as selective or non-significant paths. Although the sentence-level source audit found literal support in both papers, this is not sufficiently informative synthesis.

Every multi-reference sentence must now identify the concrete constructs or variable paths contributed by each cited paper and explicitly compare their directions, significance, or differences. A true but generic statement about a shared model or broad pattern is not enough. The independent source audit must also reject such statements as uncertain rather than treating factual method agreement as a successful synthesis.

A deterministic editorial guard uses the existing curated construct aliases: when papers contain distinct recognized constructs, the sentence must mention at least one paper-specific construct from each source; when the papers share the same recognized constructs, the sentence must still name at least two constructs. This guard is deliberately conservative and depends on alias coverage; papers outside the alias list continue to rely on the model's source-level audit. It must never relax the per-paper verbatim evidence requirement.


## Ninth pass: resilient JSON envelopes and safe validation diagnostics

Some model endpoints may wrap a valid JSON object in a Markdown code fence or brief explanatory text. Editorial validators now extract the first complete JSON value from those wrappers, then apply the same strict task-specific schema, citation coverage, evidence, method, and cross-reference checks. This is envelope normalization only: the application does not repair missing fields, invent references, rewrite findings, or relax scientific validation.

The private editorial report also records bounded validation-rejection codes by stage (group planning, synthesis, source verification, cross-reference verification, and final polish). It does not persist raw model responses, provider error messages, prompts, source excerpts, or credentials. These diagnostics are intended to distinguish malformed JSON from specific schema/coverage/evidence rejections during the next controlled preview.

A no-mail live preview is still required: passing unit tests does not establish that the real model can produce a source-supported cross-paper synthesis. If schema rejections persist, use the new finite stage/code breakdown to target the exact validator rather than weakening the evidence rules.


## Tenth pass: derive source attribution during independent verification

The primary synthesis model keeps the compact text/refs JSON schema. Source attribution is generated by the separate cross-reference verifier, which receives each candidate sentence and its cited papers, extracts one exact source-specific clause per ref, and supplies verbatim quotations from the same source.

The verifier's claims_by_ref map is accepted only when every key matches a cited ref, each claim is a continuous substring of the sentence, the claim's constructs overlap the corresponding source, and direction/evidence/method checks pass against that source. The quote for a ref must also be found verbatim in that ref's own source material. A supported sentence is retained with the internal map; otherwise it is downgraded to uncertain and the synthesis group is split or retained as separate summaries.

The map is internal editorial metadata and is not rendered in the report or bibliography. Final issue-wide polishing is re-audited using the same per-source mapping step before it can replace verified group drafts. This keeps the main generation format simple while preserving strict source attribution.


## Eleventh pass: safe JSON parse diagnostics

When a provider response is not valid JSON, the private editorial report now records only a finite parse category, approximate error position, output-length bucket, and whether the response resembles an open/closed JSON object. It never records the response text, snippets, prompts, provider payloads, or credentials. These diagnostics distinguish common syntax errors from likely incomplete output so the next fix can target the actual failure rather than guessing or relaxing the validator.


The JSON diagnostic key also includes only the character classes immediately at and before the parser error (for example, quote, comma, bracket, letter, or end-of-input). It does not store the characters themselves. This helps distinguish a missing delimiter from a malformed string or incomplete container without exposing source text.


## Twelfth pass: narrowly constrained trailing-container recovery

The JSON parser may now recover only one specific structural defect: when parsing reaches end-of-input while expecting a delimiter, a quote-aware bracket scan proves that the root JSON object has one to three unmatched trailing containers, and appending only their closing delimiters produces a valid JSON object. No text, field, citation, claim, or evidence is inserted or rewritten; ordinary schema and evidence validation still applies. Missing commas, malformed strings, mismatched brackets, and other syntax errors remain rejected. The private diagnostics count the number of appended closing delimiters without storing the response.


## Thirteenth pass: multilingual construct aliases

The grouping and cross-reference specificity checks now recognize common Chinese and English variants for body image/body dissatisfaction, eating and dietary behaviors, sleep disturbance, weight perception, depression, emotional suppression, and related constructs. This prevents a substantively correct comparison from being rejected merely because one paper's wording is translated differently (for example, “饮食行为” versus “eating behaviors”). Alias matching only identifies candidate construct overlap; it does not establish a finding or replace source-level claim and quotation checks.


## Fourteenth pass: align the paragraph contract and withhold incomplete notes

The synthesis and final-polish prompts now receive an explicit paragraph-count instruction generated by the same helper used by the validator. A two-paper group must return exactly one theme paragraph; groups of three or more may return one to min(6, paper_count) paragraphs. This removes the earlier conflict in which the general prompt asked for two to six paragraphs while the validator allowed only one paragraph for a two-paper subgroup.

The independent source audit still receives the original draft note and checks its claims against that paper's own source. After the audit, a conservative text-completeness guard removes only obvious unfinished fields (for example, a finding ending at “表现出” or an open punctuation mark). If no complete findings or summary remains, the note is withheld; if another complete primary field exists, that field may be retained. The application never completes, paraphrases, or repairs an unfinished finding.

These checks improve output-shape consistency and prevent visibly incomplete single-paper text from appearing as a result. They do not establish that a real model can produce a valid comparative synthesis. A new controlled no-mail preview and the same per-source claim/evidence verification remain mandatory.


## 2026-12-11：第 20 次预览后的针对性优化

- PR #31、#32 已合并；第 20 次无邮件预览工作流成功，但真实报告仍未形成跨文献综合。
- 本轮高层诊断显示，主要拒绝来自跨文献句没有明确结果表达，以及没有逐篇点出各来源的特异构念/变量关系；这些是内容约束失败，不应通过放宽来源证据核验解决。
- 每次尝试综合一个主题组时，仅对结果表达、逐篇具体性或构念数量三类措辞问题允许一次定向重写，受现有整期调用次数和软时限约束。程序先检查整个草稿的结构、引用覆盖、方法和证据；初稿的模型调用如遇服务故障或其他校验拒绝，则进入既有拆分或独立研究回退。重写须再次通过确定性检查及逐篇原文核验，才计为成功。剩余调用额度不足以完成重写及必要核验时，直接回退。
- HTML 和 Markdown 均提供本期导读、主题综述、独立研究速览、引用追踪、自动核验与说明及 APA 7 参考文献。有暂不纳入结果的文献时单独列出。整期润色只处理已通过核验的主题综述，独立研究保留在速览中。
- 定向修复只使用当前运行的论文材料和候选构念提示；不持久化原始模型响应，不把私人论文清单、报告或缓存复制到公开仓库。先运行合成回归测试，再决定是否进行下一次无邮件预览。


## 2026-12-12：综合证据拒绝原因

第 21 次预览的综合草稿被确定性证据校验拦下。现有的 `evidence_check` 和 `claim_map_evidence` 分类继续适用。无邮件 Editorial Preview 的私人报告在「自动核验与说明」中按阶段汇总首个命中的具体规则。类别涵盖已隐藏内容、缺少来源、数字或命名统计量缺少支持、研究设计缺少支持、双向表述与反向路径不显著冲突、因果措辞，以及显著性缺少支持。CLPM 与 RI-CLPM 的方法核验继续使用原有诊断类别。

新增诊断只记录固定类别和计数。原有证据检查及执行顺序、逐篇原文复核、定向重写范围和调用额度继续适用。分类表示哪一条规则拦下了内容，实际学术判断仍需核对对应来源。

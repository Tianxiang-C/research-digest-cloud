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

Before grouping or synthesizing, a separate verifier checks every usable draft note against that paper's own source. It must return a verbatim source sentence for a supported or contradicted judgment; the application verifies that quotation against the supplied source. Contradicted, uncertain, unquotable, or verifier-unavailable notes are withheld from synthesis. The audit is fail-closed in editorial mode only.

Source excerpts and verifier quotations remain in memory for the current run. They are not written to public logs, reports, persistent state, or AI checkpoints. Per-paper checkpoints continue to contain only the validated summary output. Synthesis receives the source excerpt as well as the draft note and treats the source as authoritative.

## Sixth pass: independent source audit

Editorial mode now passes the complete abstract (up to 4,000 characters) and a larger bounded results cue to the single-paper reader. The issue-wide stage receives an ephemeral per-paper hand-off containing the abstract and any legally retrieved OA excerpt (up to 8,000 characters).

Before grouping or synthesizing, a separate verifier checks every usable draft note against that paper's own source. It must return a verbatim source sentence for a supported or contradicted judgment; the application verifies that quotation against the supplied source. Contradicted, uncertain, unquotable, or verifier-unavailable notes are withheld from synthesis. The audit is fail-closed in editorial mode only.

Source excerpts and verifier quotations remain in memory for the current run. They are not written to public logs, reports, persistent state, or AI checkpoints. Per-paper checkpoints continue to contain only the validated summary output. Synthesis receives the source excerpt as well as the draft note and treats the source as authoritative.

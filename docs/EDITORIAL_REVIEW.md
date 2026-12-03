# Editorial digest vNext (staged)
 
Opt-in only, until synthetic CI and a no-mail preview are validated. No change to production configuration or schedule.

In the PRIVATE runtime configuration, settings.dual_delivery.review_style enables one issue-wide Chinese narrative, deterministic author/year citations and a single APA bibliography for daily and weekly dual delivery. Citations use structured surnames where available; literal names otherwise. Same-author/year ambiguity has a numbered disambiguator. Citation-count events are not papers; actual citing articles enter the normal evidence workflow and retain citation relationship provenance. Duplicate DOI/openalex works are deduplicated in presentation; delivery receipts remain untouched.

settings.editorial_priority.enabled activates prioritization before the daily cap and weekly shortlist; oldest slots are reserved in the daily queue. OpenAlex source 2-year mean citedness and author h-index are bounded proxies, not JCR or CAS quartiles. Verified quartiles can be provided by ISSN in the private settings: quartile_system, quartile_year, journal_quartiles (each entry with quartile 1–4, system, year, category, source). No licensed dataset is bundled or inferred. Explicit priority_author_ids and tracked OpenAlex IDs add a bounded bonus. Missing indicators are neutral. No change to eligibility, and no paper is permanently discarded by priority. At most six bounded OpenAlex batch requests per selection, with soft fallback; metrics are not yet cached across runs.

The original layout and ordering remain the default until explicitly enabled. Weekly candidate-only preview remains a list; weekly formal review and daily review use the narrative when enabled. Existing legacy mode remains unchanged. Live AI factual accuracy, exact quartile data import, console controls, source/author metadata coverage, and SMTP delivery still require acceptance.

## No-mail live preview

After merge and CI, dispatch `digest.yml` from main with `mode=preview-editorial`. This temporarily enables editorial priority and review style in memory only; it never sends or changes delivery receipts or YAML. It writes preview-editorial HTML/Markdown to the private report directory, or samples previously notified journal papers if there are no pending records. No production flag changes. Verify the resulting private report before activation.

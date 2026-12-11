# Editorial Quality Acceptance Standard

Version: 1.0  
Scope: daily editorial review and weekly deep review. This standard is independent of CI success and does not authorize production changes.

## 1. Product principle

The digest is an evidence-led research briefing, not a requirement to force every selected paper into one literature review. A report may contain several genuine thematic syntheses and several independent research notes. If no defensible cross-paper relationship exists, the report must say so and preserve useful individual findings rather than inventing a common theme.

The target issue structure is:

1. **Issue overview** — a short editorial orientation to the issue's coverage and genuinely supported patterns. It may describe the range of topics; it must not imply a unified empirical conclusion when none exists.
2. **Thematic synthesis** — one section for each group of studies with a substantive, evidence-supported research question or finding that can be compared. Each synthesis must state what is shared and what differs.
3. **Independent research notes** — complete, source-grounded summaries for relevant papers that do not belong in a defensible multi-paper group.
4. **Citation tracking** — newly discovered citing works and citation-count changes, clearly distinguished. A citing work is not necessarily newly published, and a citation-count event is not a paper.

## 2. Fixed evaluation scenarios

The regression suite and any later model-evaluation harness must cover all of the following scenarios. Public fixtures must be synthetic and must not contain private subscriptions, cached model output, private reports, or copyrighted full-text excerpts.

| ID | Scenario | Expected behavior |
| --- | --- | --- |
| E1 | Two or more studies address a genuinely shared construct/outcome but test different, explicitly reported variable paths. | Form a comparative theme only when each source supports its own clause; state the distinct paths and directions rather than collapsing them into a generic statement. |
| E2 | Studies use the same method (for example, RI-CLPM) but investigate substantively unrelated constructs or outcomes. | Keep them separate. Method similarity alone is not a theme. |
| E3 | Studies address a related question but report heterogeneous, null, or opposing findings. | Compare the differences accurately; do not erase null findings or manufacture consensus. |
| E4 | Only one eligible study exists for a topic. | Produce a complete independent research note; do not invent a second source or label it a cross-paper synthesis. |
| E5 | A note is truncated, contains only methods/limitations, lacks source support, or confuses CLPM with RI-CLPM. | Withhold unsupported or incomplete findings; retain only fields that independently pass validation. Never complete missing text by inference. |
| E6 | A citing article is older than the current issue or a citation-count change has no identifiable citing paper. | Keep citation discovery separate from newly published research; do not infer publication recency or study findings from the count event. |

## 3. Non-negotiable hard gates

A preview fails editorial acceptance if any of these occur:

- A substantive factual statement lacks direct support from the cited paper's abstract or legally accessible full text.
- A claim is attributed to the wrong paper, or one source is used to support another source's result.
- A longitudinal path's direction, significance, wave ordering, or within-/between-person level is misstated.
- CLPM is described as separating within-person and between-person effects without an appropriate model; RI-CLPM is conflated with ordinary CLPM.
- Correlational or predictive findings are rewritten as causal effects.
- An unfinished sentence, dangling predicate, unsupported finding, fabricated number, author, or reference enters the delivered report.
- Studies are grouped solely because they share a method, broad discipline, journal, subscription, or sample label.
- A citation relationship or count-only event is represented as a newly published research paper.

A hard-gate failure cannot be offset by a high readability score.

## 4. Human review rubric

For each thematic section and a sample of independent notes, score each dimension from 0 to 2:

| Dimension | 0 | 1 | 2 |
| --- | --- | --- | --- |
| Source fidelity | Unsupported or materially inaccurate | Mostly supported but missing an important qualification | Every substantive clause is directly supported |
| Methods and result interpretation | Design, direction, significance, or level is wrong | Minor omission without changing the conclusion | Design and all reported paths are represented accurately |
| Comparative value | No real comparison or forced grouping | Comparison exists but remains generic | Explicitly compares constructs, paths, directions, differences, or boundary conditions |
| Completeness | Incomplete or key findings omitted | Main finding present, useful detail missing | Complete enough to understand question, design, main result, and important qualification |
| Citation traceability | Missing, wrong, or over-broad citations | Traceable but one-to-one mapping is not always clear | Every clause maps to the correct source and reference |
| Editorial clarity | Hard to follow or repetitive | Understandable but uneven | Concise, coherent, and readable as a research briefing |

A section passes when it scores at least **10/12**, with no dimension scored 0, and all hard gates pass. A report is not rejected merely because it has no cross-paper synthesis: it passes this aspect if the absence is justified, individual notes are complete, and no false relationship is introduced.

## 5. Validation sequence and cost control

1. **Static checks:** schema, required references, paragraph contract, no raw private data, safe fallbacks, and public-source checks.
2. **Deterministic regression:** synthetic cases E1–E6, including source-to-claim mapping, path direction/significance, model distinctions, incomplete-note handling, and citation-event classification. These tests must not call an external model.
3. **One controlled live preview:** after a relevant code change has been merged to trusted `main`, run one no-mail preview against the private runtime data. Inspect the private report and diagnostics in the private repository only. Keep the preview's default OpenAlex Content API download cap at zero.
4. **Targeted repair:** if the preview fails, identify the failing stage (selection, grouping, note generation, source audit, synthesis schema, claim mapping, or rendering). Batch fixes for that stage and rerun deterministic tests first. Do not rerun a live preview for documentation-only changes or an unrelated code change.
5. **Production acceptance:** a successful workflow run is not enough. Production-format changes require passing editorial review, explicit user approval, and a separate no-mail/production-readiness check. Do not alter schedules, SMTP, subscriptions, delivery receipts, or production YAML as part of an editorial preview.

## 6. What must remain private

Actual subscriptions, article-level private reports, cached prompts/responses, model payloads, source excerpts collected for a run, detailed private diagnostics, credentials, and delivery receipts remain in `Tianxiang-C/research-digest` (Private). Public fixtures are synthetic. Public status documents may record only high-level technical outcomes and links to public code/CI, never private article lists or report contents.

# Plan: two idea reports from the recorded results (idea-reports)

**Plan Status:** 🟢 Completed 2026-11-08.

**Source:** the owner's goal of 2026-11-08 and round 9 of `.ignore/owner_decisions.md`. Backlog: `idea-reports` in `.ignore/todo/todo.md`. Process: `.agents/parallel_prompt.md`.

## 1. What is built

Two LaTeX reports in `doc/repport/`, compiled to PDF, in simple English. Diagrams and charts carry the content; text is short summaries and conclusions.

- `failed_ideas_report.tex`: the 57 ideas that did not win.
- `winning_ideas_report.tex`: the 7 winners (09 with 59, 14, 47 with 61, 56 with 62).

No flow, training or timing runs. Every number comes from a recorded file. Python generates every chart and table; no number is typed by hand in any `.tex` file. Where an idea has no number comparable to its gate, print `not comparable`; never invent one.

## 2. Allocation matrix

| Lane | Title | Exclusive files | Model |
|---|---|---|---|
| W1 | Data loader | `doc/repport/script/report_data.py`, `doc/repport/script/test_report_data.py` | haiku, medium |
| W2 | Charts | `doc/repport/script/report_charts.py` | haiku, medium |
| W3 | LaTeX tables and the number check | `doc/repport/script/report_tables.py`, `doc/repport/script/check_report_numbers.py` | haiku, medium |
| W4 | Failed report | `doc/repport/failed_ideas_report.tex` | haiku, medium |
| W5 | Winning report | `doc/repport/winning_ideas_report.tex` | haiku, medium |
| W6 | Mechanism diagrams | `doc/repport/diagrams/mechanism_<idea>.puml` for the 7 winners | haiku, medium |
| Main | Entry point, baseline diagram, trackers, runs | `doc/repport/script/build_idea_reports.py`, `doc/repport/diagrams/baselines_overview.puml`, this plan, todo, owner decisions | main session |
| Audit | Read-only conformity audit | none | fable, medium |

Workers write files only. Python is 3.9: use `from __future__ import annotations`, and no `match` statements.

## 3. Frozen contract

Paths below are relative to `doc/repport/`, unless they start with a repository folder.

### 3.1 `report_data.json`

`script/report_data.py` exposes:

```python
def load_ideas(repo: Path) -> dict          # the whole document below
def write_data(doc: dict, path: Path) -> None   # JSON, indent=1, sort_keys=False, UTF-8
def margin_of(value: float, op: str, threshold: float) -> float   # positive means the gate is met
def passes(value: float, op: str, threshold: float) -> bool
def baseline_classes(text: str | None) -> list[str]
```

It is written to `figures/idea_reports/report_data.json`. Every other lane reads that file, or the same dict. Document:

```json
{"families": [{"id": "splits", "title": "...", "intro": "..."}],
 "counts": {"total": 64, "winning": 7, "failed": 57, "fail": 53, "lost_confirmation": 3, "no_result": 1},
 "ideas": [ IDEA, ... ]}
```

`IDEA`, one per playground folder, ordered by id. Absent values are JSON `null`, never a placeholder number.

| field | type | meaning and source |
|---|---|---|
| `id`, `num`, `name` | str | folder name; first two characters; the rest, underscores turned to spaces |
| `family`, `family_title` | str | `doc/ideas/catalog.json` |
| `one_line`, `abstract` | str | catalog |
| `group` | str | `winning` or `failed` |
| `failed_kind` | str or null | `fail`, `lost_confirmation` (23, 24, 43), `no_result` (35), null for winners |
| `verdict` | str | `playground/_output/<id>/full/verdict.json` |
| `passed`, `total` | int or null | verdict.json |
| `finished_utc` | str | verdict.json |
| `integrity` | str | first word of the idea's summary in `doc/ideas/integrity_snapshot.json` |
| `integrity_summary` | str | that summary |
| `gate_text` | str | verdict.json `gate` |
| `quantifier`, `unit`, `at_least` | str, str, int or null | verdict.json `provenance.gate_spec`; null when the gate_spec is a dict of named specs |
| `baseline_text` | str or null | `provenance.gate_spec.baseline`; for a dict of named specs (27, 33), their baselines joined with `; ` (amended after the audit) |
| `baseline_classes` | list[str] | see 3.2 |
| `criteria` | list | `[{"metric": str, "op": str, "threshold": number}]` from gate_spec; for a dict of named specs, all their criteria |
| `detail` | str | verdict.json `detail` |
| `key_metrics` | dict | verdict.json, unchanged |
| `rows` | list | see 3.3 |
| `comparable` | bool | `rows` is not empty |
| `partial` | bool | comparable, but at least one criterion has no row (amended after the page review: idea 51's only recorded condition passed while the idea failed); shown with `*` |
| `worst_margin` | float or null | the smallest `margin` in `rows` |
| `diagram` | str | `diagrams/<id>.png` |
| `mechanism` | str or null | `diagrams/mechanism_<id>.png` for winners, else null |
| `partner` | str or null | see 3.4 |
| `partner_role` | str or null | `confirmed_by`, `confirms` or `lost_to` |
| `partner_verdict`, `partner_passed`, `partner_total` | | the partner's verdict.json |
| `why` | str | see 3.5 |
| `seed_rows` | list | winners only, see 3.6; `[]` for others |

### 3.2 Baseline classes

`baseline_classes(text)` lowercases the text and returns, in this order, every class whose keyword is present; `["none"]` if `text` is null or empty; `["other"]` if no keyword matches.

| class | label for readers | keywords (any) |
|---|---|---|
| `sah` | SAH | `sah` |
| `oracle` | Per-view oracle | `oracle` |
| `heuristic` | Hand-written heuristic | `heuristic`, `longest-axis`, `longest axis` |
| `best_single` | Best single structure | `global best`, `globally best`, `global-top`, `best single`, `single structure` |
| `constant` | Best constant | `constant`, `majority` |
| `prior_idea` | Earlier idea or model | `idea `, `model `, `phase ` |
| `other` | Other | none of the above |
| `none` | No baseline | null or empty |

### 3.3 `rows`

One row for each `key_metrics` entry measured against a criterion:

```json
{"criterion": "ratio_vs_sah", "key": "ratio_vs_sah_seed7", "value": 0.99, "op": "<=", "threshold": 0.99, "margin": 0.0, "passes": true}
```

- Key `k` belongs to criterion metric `m` when `k == m` or `k` starts with `m + "_"`. If two criteria match, the longest metric name wins.
- Only numeric values, and no booleans. NaN and infinity are skipped.
- `margin_of`: for `<` and `<=` it is `threshold - value`; for `>` and `>=` it is `value - threshold`; for `==` it is `-abs(value - threshold)`.
- `passes` uses the op exactly. The row's `passes` is about that key only; the verdict stays verdict.json's.
- Winners whose metric names differ use this explicit alias table (key prefix to criterion), with `<s>` being the seed:

| idea | key | criterion |
|---|---|---|
| 56 | `classifier_vs_sah_cap_holdout_seed<s>` | `ratio_vs_sah` |
| 56 | `classifier_vs_sah_ci_upper_cap_holdout_seed<s>` | `ratio_vs_sah_ci_upper` |
| 56 | `classifier_vs_constant_ci_upper_cap_holdout_seed<s>` | `ratio_vs_constant_ci_upper` |
| 62 | `rejitter_vs_sah_seed<s>` | `ratio_vs_sah` |
| 62 | `rejitter_vs_sah_ci_upper_seed<s>` | `ratio_vs_sah_ci_upper` |
| 62 | `rejitter_vs_constant_ci_upper_seed<s>` | `ratio_vs_constant_ci_upper` |
| 37 | `pooled_ray_reduction_e1_vs_c1` | `pooled_ray_reduction_vs_c1` |
| 37 | `pooled_ray_reduction_e1_vs_e0` | `pooled_ray_reduction` |

Amended after the audit (2026-11-08): idea 37's keys carry the aliases above, because the prefix rule attached one to the wrong criterion.

### 3.4 Partners

| idea | partner | role |
|---|---|---|
| 09, 47, 56 | 59, 61, 62 | `confirmed_by` |
| 59, 61, 62 | 09, 47, 56 | `confirms` |
| 23, 24, 43 | 63, 64, 60 | `lost_to` |

### 3.5 `why`

A generated plain text, never hand-written per idea:

- `fail`: `It tested: {one_line} {P} The gate needed {need}.` where `{P}` is `It met the gate on {passed} of {total} {unit}.` when both are known, else `It did not meet its gate.`, and `{need}` is `every {unit}` for quantifier `every`, `at least {at_least} {unit}` for `at_least`, else `all its conditions`.
- `lost_confirmation`: `It passed its own run ({passed} of {total}), then failed its confirmation {partner_num}: {partner_passed} of {partner_total}.`
- `no_result`: `It has no result: {detail, first sentence}`.
- winners: `It met the gate on {passed} of {total} {unit}.`, plus `Confirmed by idea {partner_num}.` or `It confirms idea {partner_num}.`

### 3.6 `seed_rows` (winners)

`[{"label": str, "seed": int or null, "value": float, "ci_low": float or null, "ci_high": float or null, "source": str}]`, where `source` is the repository-relative file path. Label names the ratio.

| ideas | labels and keys (in `verdict.json` `key_metrics`) |
|---|---|
| 09, 59 | `model / heuristic`: `ratio_vs_heuristic_seed<s>` |
| 47, 61 | `H1 / H0`: `ratio_vs_node_wise_seed<s>`; `H1 / heuristic`: `ratio_vs_heuristic_seed<s>`; `H1 / SAH`: `h1_vs_sah_seed<s>` |
| 56 | `classifier / SAH`: value and CI from the seed table in `07_summary/gate_summary.md` |
| 62 | `classifier / SAH`: value and CI from the seed table in `04_summary/gate_summary.md` |
| 14 | one row each, seed null: `view-dependence index`: `view_dependence_index`; `oracle gain %`: `oracle_gain_pct` |

Seeds are 1337, 7, 42. The gate-summary seed tables have rows `| 1337 | 0.99459 [0.99370, 0.99543] | ...`; the first number and bracket after the seed are the value and the CI.

### 3.7 Generated files

`<g>` is `failed` or `winning`. All under `figures/idea_reports/<g>/`. Charts are PDF, one Matplotlib style, readable in black and white (marks and hatches, not colour alone).

`script/report_charts.py` exposes `def build_charts(doc: dict, out_root: Path) -> list[Path]` and writes, for both groups unless noted:

| file | content |
|---|---|
| `verdict_counts.pdf` | ideas per verdict or kind in the group |
| `ideas_per_family.pdf` | ideas per family in the group |
| `margins.pdf` | horizontal bars: `worst_margin` per comparable idea, the 0 line marked; the title states how many were not comparable |
| `baseline_matrix.pdf` | grid, ideas by baseline classes, a mark where it applies |
| `gain_vs_baseline.pdf` | gain `(1 - value) * 100` for rows whose criterion contains `ratio`, grouped by the idea's first baseline class; if no such rows, a chart of pass fractions instead |
| `family_<family>.pdf` | passed / total per idea in that family, for each family with ideas in the group; ideas with null totals are shown as `no count` |
| `seeds_<num>.pdf` | winning only, for each winner with `seed_rows`: value per seed and label, with CI bars where recorded and a line at 1.0 for ratios |
| `compare_<num>.pdf` | winning only, for 09, 47, 56: original against its confirmation per seed, same y axis |

`script/report_tables.py` exposes `def build_tables(doc: dict, out_root: Path) -> list[Path]` and writes `.tex` fragments (booktabs; LaTeX special characters escaped) to `tables/` inside the same folder:

| file | content |
|---|---|
| `tables/summary.tex` | the counts for the one-page summary, as a small table |
| `tables/baselines.tex` | class, label, ideas in this group, example baseline text |
| `tables/family_<family>.tex` | idea, baseline (first class label), gate threshold, measured value, margin, verdict, integrity; `not comparable` where `rows` is empty; uses `longtable` |
| `tables/idea_<num>.tex` | that idea's `rows` (max 12, then a line saying how many more), or `not comparable` |
| `tables/ideas_body.tex` | for each family: `\subsection`, `\input` of its table and chart; for each idea: `\subsubsection`, the diagram, its table, the escaped `why`. For winners also the mechanism diagram, seeds chart and seed table |
| `tables/seeds_<num>.tex` | winning only: label, seed, value, CI low, CI high |
| `tables/caveats.tex` | winning only: the caveats below as an itemize list |

`script/check_report_numbers.py` exposes `def check(doc: dict, out_root: Path, repo: Path) -> list[str]` (empty when all is well) and a `main()` that exits 1 on any problem. It re-reads each verdict.json and confirms that every row and seed_row value, passed, total and verdict in `report_data.json` matches its source, and that every number in the generated table cells appears in the document.

Winner caveats, exactly: costs are counted, not timed; only 56 and 62 beat SAH; idea 58 timed the trees of 56 and found no wall-clock gain; 14's gain is an in-sample oracle and its gate is coverage only.

`script/build_idea_reports.py` (main session): loads the document, writes the JSON, runs both builders.

### 3.8 LaTeX frames

Both reports: `\documentclass[11pt]{article}`, packages `graphicx`, `booktabs`, `longtable`, `array`, `float`, `geometry`, `hyperref`, `xcolor`; `\graphicspath{{./}}`; compiled from `doc/repport/`. They contain no numeric result typed by hand. Structure: title; one-page summary (`\input` of `tables/summary.tex` and `verdict_counts.pdf`); `\section{Baselines}` (`diagrams/baselines_overview.png`, `tables/baselines.tex`, `baseline_matrix.pdf`); `\section{Overview}` (`ideas_per_family`, `margins`, `gain_vs_baseline`); `\section{Ideas}` with `\input{.../tables/ideas_body.tex}`; `\section{Conclusions}`, a short list. The winning report adds `\input` of `tables/caveats.tex` on the summary page and a `\section{Original against confirmation}` with the three `compare_<num>.pdf`.

## 4. Execution log

| Stage | Result |
|---|---|
| Step 1, CI on e973ed45 | GitHub refused to start the job (billing). Owner chose a local run as ground truth: build clean, 327/327 tests, MinGW GCC 14.2 in `build-variants/ci_local`. |
| Workers W1-W6 | Six haiku lanes wrote their exclusive files; no unattributed path. |
| Audit (fable) | REVISE twice: 10 findings, then one (a false gate statement), then one wrong word after the layout work. All fixed by the owning lanes. Final status PASS. |
| Page review | First compile had tables and charts off the page, ghosted chart fonts, a chart cut at the page end, and one flattened scale. Fixed. Added `partial` after idea 51's only recorded condition passed while it failed. |
| Result | `failed_ideas_report.pdf` 51 pages, `winning_ideas_report.pdf` 23 pages, 30 charts, 88 tables, number check passes, no undefined references or missing figures, 3 small overflows (under 8pt) in the failed report. |


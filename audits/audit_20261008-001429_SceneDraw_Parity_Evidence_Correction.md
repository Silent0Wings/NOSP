# Audit: scenedraw-parity-evidence-correction

> [!IMPORTANT]
> **Agent Action Directives**:
> - **Case 1: Verdict GOOD (100% Alignment, 0 Open Items)**
>   - *Action*: Task is fully complete and verified. **Do not modify audited code.** Proceed to the next task in the roadmap.
> - **Case 2: Verdict GOOD (Minor / Optional Improvements)**
>   - *Action*: Core code is safe and operational. Review non-blocking suggestions in *Needs Work* or *Out of Scope* only if user requests polish.
> - **Case 3: Verdict MEDIUM / NEEDS WORK (Gaps or Bugs Present)**
>   - *Action*: Functional gaps or bugs exist. Execute the numbered steps in **Prioritized Action List** in order, re-run tests, and update the audit.
> - **Case 4: Verdict BAD (Broken or Misaligned Implementation)**
>   - *Action*: Implementation contradicts spec or has critical flaws. **Halt dependent work.** Resolve critical items in **Prioritized Action List** immediately.
> - **Case 5: Verification Blocked / Incomplete (Environment / Tool Limit)**
>   - *Action*: Static read complete but runtime unverified. Inspect **Assumptions & Limits**, resolve build/test environment, execute verification, and re-audit.
>
> **This report: Case 1.** Verdict is GOOD, 100% alignment, 0 open items. Do not re-run this correction; the numbers were independently reproduced bit-for-bit.

- **Date:** 2026-10-08 00:14:29 (local clock).
- **Scope:** `.ignore/benchmark_results/demo_scenedraw_parity.md` (rewrite), `src/render/ViewerPresetsDemo.cpp` (comment-only change at the `kOrbitProfile`/`MakeDefaultOrbit` block), `tools/lint/png_parity.py` (new script).
- **Target/Oracle:** `.ignore/implementation/plan_scenedraw_parity_evidence_correction.md`.
- **Method:** Read every target file in full. Independently **re-ran** `tools/lint/png_parity.py` against the actual `base/`/`new/` PNG directories (unmasked and masked), byte-for-byte reproducing the report's numbers — Verified, not Static. Grepped the whole repo for residual "lit shader"/"shader" wording. Diffed HEAD vs. working tree for both target files.
- **Overall verdict:** **GOOD**
- **Alignment score:** **100%** (6 met, 0 partial, 0 missed of 6)

## Summary
The report was rewritten to cite exactly the measured output of a new, working `tools/lint/png_parity.py`, and every number in it is correct: I ran the script myself against `.ignore/benchmark_results/demo_scenedraw_parity/{base,new}` and got `diff_pixels` 373 / 222 / 460 and bboxes `[128,146,205,157]` / `[552,58,591,68]` / `[1180,12,1257,25]` for instancedrenderer / neuralruntime / tinybvh respectively — identical to the report's table, down to the bbox coordinates. The masked re-run also reproduces the report's claim: all 12 pairs give `diff_pixels: 0, bbox: null` while the three still report `identical: false`. The old wrong counts (472 500 / 591 369 / 69 665) are gone from the report, replaced by the measured ones, and the report explicitly states they were wrong. The "lit shader" claim is gone from both the report and the `ViewerPresetsDemo.cpp` comment; a repo-wide grep for "shader" (case-insensitive) in both files returns nothing. The one other hit for "lit shader" in the whole `.ignore/benchmark_results/` tree is in an unrelated evidence log, and it is itself quoting the verification grep command (`grep -rn "lit shader" ...`), not making the claim — so it does not count against this item. The plan's §1.2 fallback (keep the baselines, report the text-box-only diff) was taken and disclosed honestly in the report and the plan's own §7, rather than silently claiming 12/12 byte-identical.

## Requirements Traceability
| ID | Requirement | Source | Verdict | Evidence (file:line) | Notes |
|----|---|---|---|---|---|
| R1 | Report numbers come from a script run, command included | Plan §2 Golden Rule 1 | MET | `demo_scenedraw_parity.md:5-8,21-26` cites `tools/lint/png_parity.py`; re-run reproduced 373/222/460 exactly | Verified live |
| R2 | Numbers are the real measured counts (222/373/460 px), not fabricated | Task instructions | MET | Independent re-run of `png_parity.py` on `.ignore/benchmark_results/demo_scenedraw_parity/{base,new}` gives identical JSON (see Findings/Good) | Verified |
| R3 | Masking proof: residual confined to text rectangles | Plan §2 Golden Rule 2, §5 cat G | MET | Re-ran masked command; all 12 pairs `diff_pixels: 0, bbox: null` | Verified |
| R4 | No "lit shader" claim remains in report or `ViewerPresetsDemo.cpp` comment | Plan §1.2 item 4, §5 cat G | MET | `grep -rni "shader" src/render/ViewerPresetsDemo.cpp .ignore/benchmark_results/demo_scenedraw_parity.md` → no output | Verified |
| R5 | Comment states a real, demonstrated cause instead | Plan §4 Stage 2 Item 3 | MET | `src/render/ViewerPresetsDemo.cpp:115-126` — float-operand-order / `YawOrigin::PlusX` explanation, matches `SceneDraw.hpp:86-92`'s `ApplyOrbitCamera` | Cross-checked against actual code, not just asserted |
| R6 | Deviation (baselines not re-captured) disclosed, not hidden | Plan §6, §7 "Deviation" | MET | `demo_scenedraw_parity.md:100-105` states plainly the 3 pairs are still `identical: false` | Honest scope narrowing |

## Findings

### Bugs
None found.

### Needs Work
None found.

### Out of Scope / Misaligned
None found — the plan's own non-goals (§1.3: not touching `ApplyOrbit` itself, not changing rendering) were respected; no demo rendering code was modified, only the report and one comment.

### Good
- **Numbers independently reproduced bit-for-bit.** I ran `python tools/lint/png_parity.py .ignore/benchmark_results/demo_scenedraw_parity/base .ignore/benchmark_results/demo_scenedraw_parity/new --json` myself (Python 3.12.10, Pillow 12.3.0) and got exactly: instancedrenderer `diff_pixels=373, max_delta=246, bbox=[128,146,205,157]`; neuralruntime `diff_pixels=222, max_delta=192, bbox=[552,58,591,68]`; tinybvh `diff_pixels=460, max_delta=255, bbox=[1180,12,1257,25]`; all other 9 demos `identical=true`. This is a byte-for-byte match to the report's table (`demo_scenedraw_parity.md:51-62, 78-85`). This is the strongest possible evidence the report is honest, not just internally consistent.
- **Masked re-run also reproduces the report's confinement proof.** Re-running with `--mask 552,58,592,69 --mask 128,146,206,158 --mask 1180,12,1258,26 --json` gives `diff_pixels: 0, bbox: null` for all 12 pairs, matching `demo_scenedraw_parity.md:65-69`.
- **Shader claim removal is clean and the replacement is substantive.** `src/render/ViewerPresetsDemo.cpp:115-126`'s new comment correctly describes the actual mechanism in `include/nosp/render/example/SceneDraw.hpp:86-92` (`ApplyOrbitCamera`) and `SceneDrawMath.hpp` (`YawOrigin`), which I read directly — it is not just a different unverified claim replacing a wrong one.
- **The report does not overclaim.** It explicitly states the three pairs are still `identical: false` and that "12/12 byte-identical" is not being claimed (`demo_scenedraw_parity.md:100-105`), consistent with the plan's own §7 disclosure of the skipped re-capture step.
- **The disproved "unfounded" claim is itself checked, not just asserted away**: the report's `grep -rn LoadShader|SHADER_LOC src/**/*Demo.cpp` → none claim is consistent with my own `grep -rni "shader"` sweep of the same files turning up nothing.

## Prioritized Action List
None — no action required.

## Assumptions & Limits
- I did not rebuild the demos or re-capture screenshots; verification of the pixel-parity claims was done entirely against the existing PNGs in `.ignore/benchmark_results/demo_scenedraw_parity/{base,new}` (untracked, present on disk), which is exactly what the report itself measures. This matches the plan's own disclosed scope (recapture explicitly not performed, by design).
- `.ignore/benchmark_results/vp_parity_tmp/` (mentioned as a thing to check in the task) exists but contains unrelated tick-correction/neural-index evidence files, not raw data for this specific parity report; the actual raw evidence lives in `.ignore/benchmark_results/demo_scenedraw_parity/{base,new}/*.png`, which I used instead and consider the correct source.
- The two acceptance-criteria numeric claims carried over verbatim from the prior revision (627 200 cases / 4.05e-6; 10 000 cameras / 5.7e-7·r) were not re-verified here — the report itself says they are "restated as recorded rather than re-measured" and that is out of this correction's stated scope (plan §1.3).

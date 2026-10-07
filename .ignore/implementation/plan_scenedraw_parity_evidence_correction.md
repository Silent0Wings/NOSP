# Implementation Plan: Correct the SceneDraw pixel-parity evidence

**Feature Name:** `scenedraw-parity-evidence-correction`
**Plan Status:** 🟡 Planned
**Opened:** 2026-10-07 from audit `audits/audit_20261007-123036_Remediation_Followups_SceneDraw_NA_HudLayout_BunnyInstances.md` **B3**.

**Target Files:**
- `.ignore/benchmark_results/demo_scenedraw_parity.md`: rewritten with measured numbers.
- `.ignore/benchmark_results/demo_scenedraw_parity/base/{neuralruntime,instancedrenderer,tinybvh}.png`: re-captured with the timing freeze applied.
- `src/render/ViewerPresetsDemo.cpp:112-117`: the false "lit shader" comment is removed (only the comment changes).
- `tools/lint/png_parity.py` (new, small): the comparison script the report cites, so the numbers can be re-run.

**Architectural References:** `.ignore/architectural_solution.md` §3.5 (rendering; Raylib's default shader); the user's standing rule "never guess, test; claims only at measured scope".

---

## 1. Problem Statement & Scope

### 1.1 Problem (measured 2026-10-07, Pillow RGB difference of `base/` vs `new/`)

| Demo | Reported | Measured px | Diff bbox (x0,y0,x1,y1) | Content |
|---|---|---|---|---|
| neuralruntime | 472,500 | **222** | (552,58)-(592,69) | "infer %.3f ms" text |
| instancedrenderer | 591,369 | **373** | (128,146)-(206,158) | "CPU submit %.1f us" text |
| tinybvh | 69,665 | **460** | (1180,12)-(1258,26) | FPS counter |

- The report attributes the remainder to "a numerical sensitivity of Raylib's default lit shader". No demo loads a shader (`grep LoadShader|SHADER_LOC src/*/*Demo.cpp` → none), and Raylib's default shader is unlit. The claim is unfounded, and it is repeated in a code comment (`ViewerPresetsDemo.cpp:112-117`).
- **Cause of the residual diffs:** the `--smoke-shot` freezes of the timing text were added *after* the baselines were captured.

### 1.2 Scope
1. Re-capture the 3 affected baselines from the un-migrated sources with the freeze applied, by building HEAD's demo sources plus the freeze into a scratch tree. If that is not possible, keep the current baselines and report the text-box-only diff with its bbox.
2. Add a reusable `png_parity.py` that prints, per pair: identical yes/no, the differing-pixel count, the max channel delta and the bbox.
3. Rewrite the report from that script's output, with the command.
4. Remove the lit-shader wording from the report and from the code comment.

### 1.3 Non-Goals
- Changing any demo's rendering.
- The `ApplyOrbit` adapter itself (`viewerpresets-orbit-adapter-unification`).

## 2. Golden Rules
1. Every number in the report comes from a script run whose command is in the report.
2. A cause is stated only if it was demonstrated, e.g. by masking the text bbox and getting a byte-identical remainder.

## 3. Baseline State
- `demo_scenedraw_parity.md` exists, with 9/12 BYTE-IDENTICAL and 3 DIFF rows carrying wrong counts.
- `new/*_r1.png == new/*_r2.png` for 4 demos (deterministic captures).

## 4. Staged Implementation
**Stage 1, Item 1:** `tools/lint/png_parity.py <base_dir> <new_dir> [--mask x0,y0,x1,y1 ...]`, which outputs one JSON line per pair.
**Stage 2, Item 1:** For the 3 DIFF pairs, run with the text bbox masked; the expected result is identical. Record both the unmasked and the masked result.
**Stage 2, Item 2:** Re-capture the baselines with the freeze, if HEAD sources can be built in a scratch dir without touching the tree. Then re-run, with 12/12 identical as the target.
**Stage 2, Item 3:** Rewrite the report table and notes; edit the comment at `ViewerPresetsDemo.cpp:112-117` to state the measured reason (float evaluation order of the +X camera write), or delete it.
**Stage 3, Item 1:** `grep -rn "lit shader" src/ .ignore/benchmark_results/` → no output.

## 5. HTP Test Matrix
| Cat | Check | Assertion |
|---|---|---|
| E | `png_parity.py` output in the report | counts equal the script's JSON |
| G | masked comparison | 3 DIFF pairs identical outside the text bbox |
| D | re-run | the script gives identical JSON twice |
| G | grep | 0 "lit shader" mentions |

## 6. Acceptance Criteria
- The report states measured counts, bboxes and causes only, with commands. It shows 12/12 identical (or 12/12 identical outside a named text bbox).
- No "lit shader" claim remains in code or evidence.

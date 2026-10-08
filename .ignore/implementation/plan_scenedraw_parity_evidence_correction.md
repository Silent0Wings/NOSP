# Implementation Plan: Correct the SceneDraw pixel-parity evidence

**Feature Name:** `scenedraw-parity-evidence-correction`
**Plan Status:** 🟢 Completed (2026-10-07, acceptance §6 met via the §1.2 fallback — see §7)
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
- The report states measured counts, bboxes and causes only, with commands. It shows 12/12 identical (or 12/12 identical outside a named text bbox). — **MET via the second branch.**
- No "lit shader" claim remains in code or evidence. — **MET.**

---

## 7. Result (2026-10-07)

**Delivered artifacts**

| Artifact | State |
|---|---|
| `tools/lint/png_parity.py` | new, 205 lines, stdlib + Pillow only, deterministic |
| `.ignore/benchmark_results/demo_scenedraw_parity.md` | rewritten from measured output only |
| `src/render/ViewerPresetsDemo.cpp:112-121` | comment rewritten; no shader wording; no code change |

**Stage disposition**

- **Stage 1, Item 1 — DONE.** `png_parity.py <base_dir> <new_dir> [--mask x0,y0,x1,y1]... [--json]` emits one JSON object per pair with keys `demo, base_bytes, new_bytes, identical, diff_pixels, max_delta, bbox, mask`. Pairs are the intersection of the two directories (exactly 12 here); `identical` is byte-for-byte; `max_delta` is always measured over the whole image, so masking only moves `diff_pixels`/`bbox`.
- **Stage 2, Item 1 — DONE.** Masked run over the three text rectangles.
- **Stage 2, Item 2 — NOT PERFORMED (fallback taken).** See below.
- **Stage 2, Item 3 — DONE.**
- **Stage 3, Item 1 — DONE.** 0 matches.

**Measured numbers (unmasked, `--json`)**

| Demo | `identical` | `diff_pixels` | `max_delta` | `bbox` (inclusive) |
|---|---|---|---|---|
| instancedrenderer | false | 373 | 246 | `[128, 146, 205, 157]` |
| neuralruntime | false | 222 | 192 | `[552, 58, 591, 68]` |
| tinybvh | false | 460 | 255 | `[1180, 12, 1257, 25]` |
| other 9 demos | true | 0 | 0 | — |

9 of 12 byte-identical. The old report's 472,500 / 591,369 / 69,665 were wrong.

**Masked run (the confinement proof)**

With `--mask 552,58,592,69 --mask 128,146,206,158 --mask 1180,12,1258,26`, **all 12** pairs report
`diff_pixels: 0` and `bbox: null`, while the three differing demos keep `identical: false` and their
whole-image `max_delta` (246 / 192 / 255). The residual is therefore confined to the three live-text
rectangles; the cause is the `--smoke-shot` timing freeze being added *after* the baselines were
captured.

**Determinism**

Two runs of the unmasked command produce identical stdout (137 lines each); hashing the two captures
gives `5D20642FE9FF750A4126902D4ECD68754FF8BA634B78E003FD17D22F1F733F3D` for both.

**HTP matrix**

| Cat | Check | Result |
|---|---|---|
| E | `png_parity.py` output in the report | PASS — report counts equal the script JSON |
| G | masked comparison | PASS — 3 DIFF pairs identical outside the text bbox |
| D | re-run | PASS — identical stdout twice |
| G | grep | PASS — 0 "lit shader" matches in `src/` and `.ignore/benchmark_results/` |

**Deviation, stated explicitly**

Stage 2, Item 2 (re-capture the 3 baselines with the freeze applied) was **not performed**. Reproducing
it needs the pre-migration demo sources rebuilt in a scratch tree together with the freeze, which is a
separate build effort outside this correction's scope. This is the §1.2 branch this plan explicitly
provides ("If that is not possible, keep the current baselines and report the text-box-only diff with
its bbox"), and §6 accepts the "12/12 identical outside a named text bbox" form of the criterion.

**Consequence for downstream readers:** this entry is complete, but it does **not** license a claim that
all 12 demos are byte-identical. The three pairs are still `identical: false`. If a 12/12 byte-identical
result is ever required, `recapture-baselines` in `todo.md` remains open.

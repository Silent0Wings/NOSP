# Implementation Plan: Remove the 2026-10-07 dispatch debris and stop it recurring

**Feature Name:** `dispatch-debris-cleanup`
**Plan Status:** 🟢 Completed (not sure need supervision and confirmation once done)
**Opened:** 2026-10-07 from audit `audits/audit_20261007-123036_...` **M2**.

**Target Files:**
- Deletions only: the paths listed in §1.1.
- `.gitignore`: one line, `build-*.log`.
- `.ignore/agent_patches/dispatch.ps1`: probes write to the scratch directory, not into the repo (only if the user keeps using it).

**Architectural References:** the prior audit `audit_20261006-182259_...` M3/M4 (the same class of debris).

---

## 1. Problem Statement & Scope

### 1.1 Problem (inventoried 2026-10-07 12:40)
| Item | Size / count | Ignored by git? |
|---|---|---|
| `build-g/`, `build-h/`, `build-i/`, `build-j/`, `build-final/` | 500 + 583 + 189 + 512 + 188 MB ≈ 2.0 GB | yes (`build-*/`) |
| root `build-h_build1.log`, `build-h_build2.log`, `build-h_build3.log`, `build-h_build_full.log`, `build-h_configure.log`, `build-h_ctest1.log`, `build-h_ctest_final.log` | 7 files | **no** (show as `??`) |
| `.ignore/agent_patches/deepseek_probe.txt`, `logs/probe_deepseek.log` | re-created 03:48 after the prior audit deleted them | — |
| `.ignore/agent_patches/logs/probe_xiaomi_flash.log`, `logs/probe_xiaomi_pro.log`, `xiaomi_probe.txt`, `tasks/probe_xiaomi.md` | 4 new probe files | — |
| parity debug images in `.ignore/benchmark_results/demo_scenedraw_parity/`: `new/instanced_dbg.png`, `new/vp_dbg.png`, `new/vp_oldcam.png`, `new/viewerpresets_rawmodel.png`, `base/meshsplitter_again.png`, `base/meshsplitter_test.png`, `base/telemetryhud_again.png`, `neuralruntime_diff.png`, `viewerpresets_diff.png` | 9 files | — |

**Keep:**
- `base/<demo>.png`, `new/<demo>.png` and `new/*_r1/_r2.png` (evidence for audit R8 and R11);
- `logs/agent_*.log` and `tasks/agent_*.md`, which back the audit's evidence;
- `build/`, the canonical tree.

### 1.2 Scope
1. Look at each target before deleting it, by listing it, and confirm it matches this table.
2. Delete the listed items.
3. Add `build-*.log` to `.gitignore`.
4. If `dispatch.ps1` stays in use, point its probe outputs at the session scratchpad.

### 1.3 Non-Goals
- Older build trees (`build-b` … `build-f`, `build_bench`, …), which are not from this dispatch and were not audited. Ask the user before touching them.
- Any git operation. Untracked files need none.

## 2. Golden Rules
- Delete only what is listed, after looking at it.
- No mutating git commands.

## 3. Baseline
- `git status` shows the 7 root logs and the probe files as `??`.
- The build trees are ignored.

## 4. Staged Implementation
**Stage 1, Item 1:** `ls -la` of every target; compare against §1.1.
**Stage 2, Item 1:** Delete them.
**Stage 2, Item 2:** Add the `.gitignore` line, plus the `dispatch.ps1` probe path if applicable.
**Stage 3, Item 1:** Run `git status --short`: none of the listed paths appear. Run `ls build-*/`: only the older trees remain. The canonical `build/` still configures, builds and passes `ctest`.

## 5. HTP Test Matrix
| Cat | Check | Assertion |
|---|---|---|
| G | `git status` | no listed path present |
| I | canonical build | `cmake --build build` exit 0; full ctest green |
| E | entry Result | freed size and the list of deleted paths |

## 6. Acceptance Criteria
- All listed debris is removed.
- Root build logs are ignored from now on.
- The canonical build is unaffected.
- **2026-10-15 execution:** listed debris already absent; root `build-d/` was E06 live output (default path fixed to `build/e06_live/`); `build-mock-check/` and `build-d/` deleted on the owner's answer; build rc 0, ctest 149/149.

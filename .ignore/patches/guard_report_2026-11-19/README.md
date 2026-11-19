# Patch: guard report (shared code, prepared, NOT applied)

Status: prepared for the owner. Nothing in `playground/` was changed. The patch adds one new shared module.

## Read this first: the integrity effect

Adding any file to `playground/_shared/` changes `shared_sha256`, which covers every top-level `_shared/*.py`.
`integrity.py` (C5, lines 341-345) compares that hash with each full verdict's provenance. So after this patch,
**all 146 full verdicts that carry provenance would be marked BROKEN ("the verdict came from older code")**. That
includes every winner (09, 14, 47, 56, 59, 61, 62, 75, 81, 125, 145, 146, 160) and the frozen passes (23, 24, 98,
100, 108). The verdict files themselves are not rewritten. Only the check result changes. I measured the hash
change by reading the files: `shared_sha256` cc4dd83c21917a37 becomes 32d919dbb9c9e2ad. I did not run
`integrity.py` itself.

The scoped hash (`shared_scoped_sha256`) does not change for any idea, because no current flow imports the new
module. The patch does not touch `pipeline.py`, which every flow imports. Changing it would have changed the scoped
hash of every idea and forced a re-run of every stage. Nothing is re-run.

**Owner decision:** either accept that the 146 verdicts show BROKEN until each is re-verified or re-run (winners are
frozen, so this needs your call), or place the module outside `_shared` (see "Alternative" below).

## What the patch does

- New file `playground/_shared/guard_report.py` (about 110 lines, standard library only, imports no playground
  module). Class `GuardReport`:
  - `collect(unit, guard, value, limit, ok, note)`: records one guard result on one unit (a mesh and seed, a shell,
    or a set of views). Every unit is evaluated; nothing stops at the first failure.
  - `write(run_dir)`: writes `guard_report.json` (schema `nosp.guard_report/1`: units, guards, passed, failed, and
    one row per result with unit, guard, value, limit, ok, note). Non-finite numbers become null.
  - `table()` and `finish(run_dir, exc_type, prefix)`: write the report, print one table, then raise `exc_type`
    once, naming every failing unit. An all-pass report returns quietly. An empty report raises ValueError, so a
    guard that collected nothing never passes.
- No existing flow uses it. No verdict, gate, or exit code changes. `pipeline.py` is not changed, so no hook is
  needed: the flow's guard stage calls `finish` itself, and the engine reads the `Incomplete` as today.

## Survey of guard patterns today (playground, file:line)

1. Raise at the first failing unit, inside the loop. Idea 109 `scripts/run_flow.py:450` (degenerate network per
   seed), `:569` (baseline per shell), `:575` (network per seed). Idea 121 `:425` (degenerate) and `:430` (holes).
   Ideas 103 `:425` and 104 `:414`.
2. Collect, then raise once. Idea 100 `scripts/run_flow.py:530-559` (`problems` list, early_guards.json written,
   one raise). Idea 149 around `:296`, `:360-366` (`problems`, guard.json, one `Incomplete("BLOCKED: ...")`).
   This is the pattern the patch standardises.
3. Pure reason functions that the caller raises on: `_shared/early_guards.py` (`degenerate_reason`,
   `hole_budget_problem`, `flip_floor_problem`, `tier_shortfall_problem`), and idea 109's `shadow_caster_culling_core`
   (`degenerate_reasons`, `baseline_reasons`).
4. Input and shape checks as `fc.StepFailed` (idea 121 `:149-230`, idea 109 `:165-224`), and a `guarded()` wrapper
   that turns a `ValueError` into `StepFailed` (149 `:83`, 164 `:66` and others). Idea 121 borrows idea 95's
   `guarded` through importlib (`:87`).
5. Single-check guards (not per unit): idea 164 `guard_stage` `:191-211` (estimate at most 3 hours); idea 165
   `:383` (full-run estimate).

## Before and after: one real guard (idea 109, `scripts/run_flow.py:573-576`)

Before (today, stops at the first seed that fails):

```python
            for s in _seeds(ctx):
                net = _mask_of(ctx.root / ctx.out["masks"][mesh][str(s)]["mask"], len(held), n_groups)
                reasons = Q.degenerate_reasons(None, net, baseline=base)
                if reasons:
                    raise Incomplete(f"BLOCKED: degenerate network, {mesh} seed {s}: " + "; ".join(reasons))
                guard[mesh]["net_kept_share"][str(s)] = float(net.mean())
```

After (every seed is checked; one report, one stop at the end of the stage):

```python
            for s in _seeds(ctx):
                net = _mask_of(ctx.root / ctx.out["masks"][mesh][str(s)]["mask"], len(held), n_groups)
                reasons = Q.degenerate_reasons(None, net, baseline=base)
                rep.collect(f"{mesh} seed {s}", "network decides", float(net.mean()), "not degenerate",
                            not reasons, "; ".join(reasons))
                guard[mesh]["net_kept_share"][str(s)] = float(net.mean())
    ...  # at the end of guard_stage, instead of "return {"guard": guard}":
        rep.finish(ctx.stage_dir, Incomplete, prefix="BLOCKED: ")
        return {"guard": guard}
```

(`rep = GuardReport()` is created at the top of the stage. The shell check above the loop would use `collect` the
same way. This snippet is only the idea for the owner to read. No flow file was edited.)

## Files in this folder

- `README.md`: this file.
- `guard_report.patch`: the unified diff (113 lines), a new file only. There is no "untouched copy" for it, because
  the file does not exist yet, so the diff is `git diff --no-index -- /dev/null <edited copy>`, with the headers
  rewritten to repo paths.
- `files/playground/_shared/guard_report.py`: the edited copy of the new module.
- `tests/test_guard_report.py`: 11 tests that load the copy by path (collect, all units evaluated before one raise,
  the failing units named, all-pass silent, report written before the raise, JSON schema, non-finite and numpy
  values, table, empty report, flow exception type kept, module pure).

## How to apply and undo

Apply (from the repo root, after the owner agrees):

    git apply .ignore/patches/guard_report_2026-11-19/guard_report.patch

Check first, without changing anything: `git apply --check <patch>` (done: it passes, the live file does not exist).

Undo: `git apply -R .ignore/patches/guard_report_2026-11-19/guard_report.patch`, or delete
`playground/_shared/guard_report.py`.

## Alternative (no integrity effect on existing ideas)

Put the same module in a folder that `_shared` hashes do not cover, for example `tools/`. Then `shared_sha256` is
unchanged, and only a new flow that imports it changes its own `imported_sha256`. The cost: flows must add that
folder to `sys.path` themselves, because `import_scan.roots` lists only `tools/training`. This would need a new
copy of the module at the new path. I have not prepared that copy.

## What I could not verify

- `integrity.py` (C5 result for the 146 verdicts) was not run. The BROKEN result follows from reading the code and
  from the hash measurement above.
- The repo lint (rule 9, `tests/lint`) was not run on the new file.
- No flow uses the module yet, so there is no end-to-end run of a stage that stops with it. The stop path is covered
  only by the unit tests on the copy, with a stand-in exception type (the live `pipeline.Incomplete` was not
  imported, to keep the live modules and their `__pycache__` untouched).
- No flow was run. No timed or training run was started.

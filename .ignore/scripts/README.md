# NOSP Internal Maintenance Scripts (`.ignore/scripts/`)

This directory contains Node.js maintenance and validation utilities designed for task tracking, plan verification, and git repository hygiene.

---

## 🛠️ Script Reference

### 1. `check-orphan-references.js`
Scans all `.ignore/todo/todo*.md` files for references to markdown files (e.g. implementation plans, architectural specifications) and verifies that every target exists on disk.
```bash
node .ignore/scripts/check-orphan-references.js
node .ignore/scripts/check-orphan-references.js --verbose
node .ignore/scripts/check-orphan-references.js --json --output report.json
```

### 2. `check-orphaned-plans.js`
Scans all `.md` files inside `.ignore/implementation/` and confirms they are actively linked within `.ignore/todo/*.md` files.
```bash
node .ignore/scripts/check-orphaned-plans.js
node .ignore/scripts/check-orphaned-plans.js --verbose
```

### 3. `todo-entries.mjs`
Dumps checklist entries from `.ignore/todo/todo_*.md` as structured JSON with advanced filtering options.
```bash
# Show open tasks with plan links
node .ignore/scripts/todo-entries.mjs open --plan with

# Summary statistics grouped by difficulty and file
node .ignore/scripts/todo-entries.mjs both --stats

# Filter by file and difficulty
node .ignore/scripts/todo-entries.mjs open --file camera --difficulty Medium,Hard
```

### 4. `prepare-git-commit.js`
Pre-commit sanitation tool: cleans stray build residue from `src/`, `include/`, and `tools/`, ensures no large binaries (`.exe`, `.dll`, `.lib`, `.zip`) are staged, normalizes trailing whitespace and EOF newlines, and executes clean commits.
```bash
node .ignore/scripts/prepare-git-commit.js "Your commit message"
```

### 5. `check_prompt.js`
Diagnostic utility that reads and parses conversation transcript JSONL logs from the Antigravity IDE brain directory.
```bash
node .ignore/scripts/check_prompt.js
```

### 6. `validate-tracker.mjs` (tracker integrity routine)
Run after **every** edit to `.ignore/todo/*.md` or `.ignore/implementation/*.md`. Runs the checks above in order (reusing them, read-only), aggregates the results, and exits non-zero on failure.
```bash
# Run from the repository root
node .ignore/scripts/validate-tracker.mjs

# Machine-readable aggregated result
node .ignore/scripts/validate-tracker.mjs --json

# Or via the package script (cwd can be anywhere)
npm --prefix .ignore/scripts run validate-tracker
```
Steps:
1. `orphan-reference-check` — `check-orphan-references.js`. **Fails on dead links** (`missingReferencesCount` > 0). Planned references and placeholders are reported as counts only.
2. `orphan-plan-check` — `check-orphaned-plans.js`. **Fails on any orphaned plan** (`orphanedCount` > 0).
3. `stats-snapshot` — `todo-entries.mjs both --stats`. Recorded (open/closed, with/without plan, byDifficulty); it fails only if it cannot run.

"Clean" means steps 1 and 2 report zero failures; exit code `0` = clean, `1` = at least one check failed or a check script could not run. Capture the text output (its stats block) alongside any tracker commit. Fix findings by repairing the reference, not by editing around the checker.

### 7. `critical-path.mjs` (generated critical path)
Read-only. Builds the dependency graph from every `.ignore/todo/todo*.md` entry's `**Depends on:**` / `**Blocks:**` lines and computes the longest chain of **open** entries. It never writes todo files; `--out` writes only to the path you name (refused for `todo*.md`).
```bash
# Default: dependency-scrape report + path-compute report
node .ignore/scripts/critical-path.mjs

# dependency-scrape only; --strict exits 1 on dangling edges or edges to SUPERSEDED/VOID entries
node .ignore/scripts/critical-path.mjs scrape --strict

# longest open chain, overall and per root
node .ignore/scripts/critical-path.mjs path

# artifact-emit: mermaid `graph TD` block + one-line prose chain to stdout ...
node .ignore/scripts/critical-path.mjs emit
# ... or to a file (the orchestrator pastes it between the markers)
node .ignore/scripts/critical-path.mjs emit --out PATH

# drift-check: compare the mermaid block between the markers in FILE with the generated one
#   <!-- critical-path:begin -->  ...  <!-- critical-path:end -->
node .ignore/scripts/critical-path.mjs --check .ignore/todo/todo.md
```
Model: a node is an entry with a bold or backticked lowercase id; `Depends on: X` on entry O gives `X -> O`, `Blocks: Y` gives `O -> Y`. A Depends/Blocks line belongs to the nearest entry above it with a smaller indent. Entries sharing an id (mirrored into a `todo_*.md` file) are merged. "Superseded/VOID" means the uppercase word in the first 120 characters of an entry's text; check the flagged list in the scrape report, since this is a heuristic. Milestones (M2/M3/M4) are not machine-readable, so chains are computed overall and per root.

Exit codes: `0` ok, `1` `--strict` violation or drift, `2` usage / IO error or markers missing for `--check`.

### 8. `recertify_all.py` (Python)
Re-runs every idea's full flow, one at a time, after a change that stales their verdicts. Reads each earlier verdict from `<out>/verdicts_before/`, appends one JSON line per idea to `<out>/results.jsonl` and rewrites `<out>/report.md`, so a stopped run resumes where it left off. It is a heavy run: start it only when the machine is free.
```bash
python .ignore/scripts/recertify_all.py [--only 09,23] [--exclude 56] [--dry-run]
```

### 9. `induced_load_ctest.py` (Python)
Clean-builds a variant tree, then runs ctest 3 times with every core saturated (the `induced-load-rerun` check). It works in a variant tree on purpose, so `build/` is never relinked. Exit code `0` means all 3 runs were green, `1` means a run was red or the build failed.
```bash
python .ignore/scripts/induced_load_ctest.py --build-dir build-variants/gcc --cmake-bin DIR --out DIR [--jobs 1]
```

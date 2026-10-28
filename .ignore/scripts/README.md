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

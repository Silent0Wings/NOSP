# `plantuml` Skill Examples Catalog

Status: PLAN ONLY. Pattern: [artifact-examples-catalog-lookup.md](artifact-examples-catalog-lookup.md). Shared contract: [skill-examples-catalogs-rollout.md](skill-examples-catalogs-rollout.md).

## 1. Goal
The skill documents the CLI thoroughly (214 lines) but ships no `.puml` sources. Diagram syntax is the part agents get wrong, and the fastest correction is a worked source per diagram type.

## 2. Scope / non-goals
In: 6 curated `.puml` examples with their render command and a syntax-check gate.
Out: bundling Java/Graphviz, changing `render_diagrams.bat`, PlantUML server mode examples, auto-importing community galleries.

## 3. Architecture priorities
1. Separation: `.puml` sources are data; rendering stays in the existing jar/bat.
2. Decoupling: validation calls the jar's check-only mode (SKILL.md recipe 2), not the app.
3. Modularity: one folder per diagram type.
4. Simplicity: `kind: "recipe"` = `diagram.puml` + `command.md`.
5. Performance: batch check with the multi-thread flag from recipe 1.

## 4. Approach
Seeds: `sequence-login`, `class-domain-model`, `component-plugin-graph`, `state-lifecycle` (chains with `fsm`), `usecase-basic`, `dark-mode-skinparam` (recipe 3). Each `.puml` ≤ 40 lines.
Validator: run the CI syntax gate (SKILL.md recipe 2) over `examples/**/diagram.puml`; SKIP with a warning when Java or Graphviz is absent, never fail on a missing toolchain.
No rendered PNG/SVG is stored (bytes vary by version); `get` returns source + command only.

## 5. Baseline
- `plantuml/SKILL.md` (§1 setup, §2 rendering, §3 output dirs, §4 formats, §5 wildcards, §6 pipe mode, §7 CLI reference, §8 practical recipes, §9 VS Code).
- `plantuml/plantuml-mit-1.2026.5.jar`, `plantuml/render_diagrams.bat`.
- No existing example sources. TODO/stub scan: only the phrase "error image placeholder" (`--no-error-image` flag description, SKILL.md:147), which is documentation, not a stub.

## 6. Steps
1. Write the 6 sources; verify each with the jar.
2. Add `example.json` per folder and the `catalog.json`.
3. Wire the validator's check-only command.
4. Add ≤20-line "Examples" section to `SKILL.md`.
5. Link `state-lifecycle` from the `fsm` catalog (`skills[]` only).

## 7. Touchpoints
New: `plantuml/examples/**`. Modified: `plantuml/SKILL.md` (section only).

## 8. Risks / open questions
- Syntax differences across jar versions: pin to the bundled `1.2026.5` in the validator.
- Open: include C4 / Gantt examples later?

## 9. Acceptance
6 examples pass the check-only gate (or skip cleanly); `search "state"` returns `state-lifecycle`; SKILL.md section ≤20 lines.

## Implementation notes (2026-09-22)
Four `.puml` examples (`sequence-login`, `class-domain-model`, `component-plugin-graph`, `state-lifecycle`), each checked with the bundled jar (`-checkonly`, verified to fail on a broken diagram). Only syntax is checked: no image was rendered (Graphviz is not installed here).
Shared lookup: `.agents/skills/skill-examples/` (`lookup-example.cjs`, `validate-examples.cjs --run`); each catalog is generated (`--write`) from the example folders.

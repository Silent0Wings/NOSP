---
name: skill-examples
description: Shared lookup for the worked examples a skill ships in its own examples/ folder. Use when a skill's SKILL.md has an Examples section and you want the closest known-good example (prompt phrasing, diagram, command line) to adapt instead of writing from scratch; also the validator that keeps example catalogs honest.
---

# skill-examples — find a worked example, adapt it, do not paste it

A skill that ships `examples/catalog.json` exposes small, hand-curated examples: an input, the output it produces, and the files to adapt. This skill is the one lookup contract for all of them.

## Two-step lookup

1. **Search** (at most 5 one-line hits):

   ```bash
   node "<skills root>/skill-examples/scripts/lookup-example.cjs" <skill> search "<what you are doing>"
   ```

2. **Get** the closest one (prints `example.json` and the absolute paths of its files):

   ```bash
   node "<skills root>/skill-examples/scripts/lookup-example.cjs" <skill> get <label>
   ```

`<skills root>` is the parent of this skill's directory (for a checkout, `.agents/skills`). `<skill>` is a skill directory name, or a path to a skill directory. Add `--json` for machine-readable output.

Exit codes: `0` hit, `1` no match (the message lists the available labels), `2` usage or catalog error.

## Rules

- **Adapt, do not paste.** An example shows the shape that works; change it to the user's request.
- Read only the example you picked. Do not list or open every example folder.
- If nothing matches, follow the skill's normal instructions; an example is a shortcut, not a requirement.

## Skills that ship examples

In this checkout only `plantuml` ships examples (`.agents/skills/plantuml/examples/`). The full list across the owner's skill sets: `math`, `plantuml`, `aqs-parser`, `cpp`, `libfind`, `dimension`, `shapes-to-obj`, `fsm`, `babylon-3d`, `jsxgraph`, `dsh-ambiguity-solver`. Add a skill by creating `examples/<label>/example.json` folders and running the validator with `--write`; see [schema.md](schema.md).

A catalog can also be `"generated": true` — a wider, machine-built index over files that already exist elsewhere (e.g. a third-party example tree), addressed by `path` rather than a per-label folder. `jsxgraph` uses this for its full 197-example index; `babylon-3d` additionally keeps one as `generated.json`, a secondary overflow catalog beside its curated `catalog.json`. See the header comment in `scripts/validate-examples.cjs` for the exact validation rules.

## Validate

```bash
node "<skills root>/skill-examples/scripts/validate-examples.cjs" [<skill> ...] [--write] [--run]
```

`--write` regenerates `catalog.json` from the folders; `--run` re-executes each example that carries a `command` and compares its output to `expected.stdout`, so deterministic examples cannot rot silently. Run it after editing any example.

# Example catalog schema

One folder per example: `<skill>/examples/<label>/example.json` plus any files it lists. `catalog.json` is generated (`validate-examples.cjs --write`), never hand-edited.

## example.json

| Field | Required | Meaning |
|---|---|---|
| `label` | yes | Kebab-case; must equal the folder name. |
| `title` | yes | Short human title. |
| `description` | yes | One or two sentences: what it shows and when to pick it. |
| `tags` | yes | At least one lowercase tag; searched with weight. |
| `kind` | yes | `input-output` (a prompt or command and its result), `recipe` (a procedure with files), or `artifact` (a deliverable file to adapt). |
| `input` | input-output | What goes in (for example `{ "prompt": "..." }`). |
| `expected` | input-output | What comes out: `{ "stdout": "..." }` (exact, trimmed) or `{ "contains": ["..."] }` when the output has machine-specific paths and only stable fragments can be checked. |
| `expected.exitCode` | optional | Process exit status the `command` must return (default 0). |
| `expected.stream` | optional | `"stderr"` appends stderr to the text that `stdout` / `contains` is checked against (for tools that report on stderr). |
| `expected.files` | optional | `[{ "path": "{tmp}/x.obj", "objStats": { "v": 8, "f": 12, "vn": 8 } }]`: a file the command wrote, checked by counting Wavefront OBJ `v`, `f`, `vn` lines. Use with `"stdout": ""` for tools that print nothing. |
| `command` | optional | argv array; `{skill}` expands to the skill directory and `{tmp}` to a per-run scratch directory (deleted afterwards). When present, `--run` re-executes it and compares trimmed stdout to `expected.stdout` (or checks every `expected.contains` fragment). |
| `env` | optional | Environment overrides for the command; a `null` value unsets the variable (for example `{ "LIBRARIES_IO_API_KEY": null }` to force an offline run). |
| `files` | optional | Paths relative to the example folder; must exist. |
| `skills` | optional | Related skills; each must exist under the skills root. |
| `keywords` | optional | Extra search terms. |
| `notes` | optional | Pitfalls worth knowing. |

## catalog.json (generated)

```json
{ "version": "1.0", "skill": "math", "examples": { "<label>": { "title": "", "description": "", "tags": [], "kind": "", "path": "<label>" } } }
```

Each skill keeps 3 to 6 examples; each `example.json` stays under 64 KB.

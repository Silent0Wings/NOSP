# tools/meshes

`fetch_objaverse.py` downloads a fixed number of test meshes per category from Objaverse 1.0 (the Sketchfab part of Objaverse-XL) and converts them to plain OBJ. The default is 4 per category in 6 categories, 24 meshes. Idea 78 uses a set like this.

Objaverse 1.0 is used because its metadata gives each object's licence, triangle count and tags before anything is downloaded.

## What it fetches

Each mesh joins the first category (in this order) that has a term matching one of its tags, categories or title words. A term must match a whole tag or word. Triangle limits are checked on the metadata and again on the converted mesh.

| Category | Terms | Triangles |
|---|---|---|
| `lowpoly` | lowpoly, low-poly, low_poly | 200 to 5000 |
| `interior` | interior, room, livingroom, bedroom, kitchen, corridor | 2000 to 100000 |
| `clutter` | city, town, village, street, market, warehouse, junkyard | 2000 to 100000 |
| `thin` | tree, plant, fence, bicycle, scaffold, wire | 2000 to 100000 |
| `architecture` | building, architecture, house, castle, church, temple | 2000 to 100000 |
| `organic` | character, creature, animal, statue, sculpture, scan | 2000 to 100000 |

The source of truth is the `CATEGORIES` table in the script. An uneven-detail scene cannot be found by tag, so it is not a category.

Selection is deterministic for a given `--seed`: the same command picks the same meshes. A converted mesh is rejected if it has no triangles, non-finite vertices, a bad face index, a triangle count outside the category range, a flat or line shape, or more than half of its triangles with no area. Rejects are replaced from the candidate list.

## Licence filter

Only objects whose Objaverse `license` is `cc0` or `by` (CC-BY) are taken, and age-restricted objects are skipped. The list is `ALLOWED_LICENCES` in the script. Every CC-BY mesh needs credit, so the script writes `ATTRIBUTION.md` next to the meshes. Keep that file with the meshes.

## Set up

Use a venv of its own. Never use `tools/training/.venv`. The script exits with code 2 unless `objaverse` is exactly 0.1.7, because it uses two private names of that package.

```
py -m venv build/objaverse_venv
build/objaverse_venv/Scripts/python.exe -m pip install objaverse==0.1.7 trimesh==4.12.2
```

## Run

From the repo root:

```
build/objaverse_venv/Scripts/python.exe -I -B tools/meshes/fetch_objaverse.py --per-category 4
```

`-I` keeps the current folder off the import path. Add `--dry-run` first to read the metadata and list the candidates without downloading a mesh.

Options:

| Flag | Default | Meaning |
|---|---|---|
| `--per-category N` | 4 | Meshes to keep in each category. This is how you change the count. |
| `--categories ...` | all six | Fetch only these categories. |
| `--out DIR` | `external/downloads/objaverse` | Output folder. |
| `--seed N` | 20261109 | Selection seed. |
| `--max-shards N` | 8 | Metadata shards to read at most, about 20 MB each. |
| `--candidates N` | 5 | Eligible candidates wanted per wanted mesh, to replace rejects. |
| `--dry-run` | off | Read metadata and list candidates only. |

To change the count, pass a different `--per-category`. If a category ends short, the script says so and exits 1. Raise `--max-shards` to search more metadata.

A run resumes. Meshes already in `manifest.json` are kept and counted, so raising `--per-category` only fetches the difference. Changing `--seed` or `--categories` against an existing output folder mixes the old and new meshes.

## Outputs

Under the output folder:

| Path | Content |
|---|---|
| `meshes/<category>_<uid>.obj` | Triangles only (`v` and `f` lines), no materials, LF line ends. |
| `manifest.json` | Per mesh: uid, category, file, title, licence, author, author URL, viewer URL, triangle count, sha256 of the OBJ and of the GLB. |
| `ATTRIBUTION.md` | The credit line for each mesh. |
| `cache/` | Objaverse's metadata. Each GLB is deleted after conversion; the OBJ and its hash are what runs use. |

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Done. |
| 1 | A category finished with fewer meshes than asked. |
| 2 | `objaverse` is not version 0.1.7. |
| 3 | Stopped: under 5 GB free on the output drive. |

Only GLB files are read, and no downloaded file is executed.

## Tests

`tools/meshes/tests/test_fetch_objaverse.py`.

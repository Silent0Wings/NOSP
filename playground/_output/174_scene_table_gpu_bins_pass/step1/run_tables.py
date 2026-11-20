import json, sys
from pathlib import Path
sys.path.insert(0, "playground/174_scene_table_gpu_bins_pass/scripts")
import table_export as TE
cfg = json.load(open("playground/174_scene_table_gpu_bins_pass/configs/scene_stored_tables.json"))
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
res = []
for seed in cfg["seeds"]:
    for name in cfg["meshes_pool"]:
        r = TE.check(name, seed, out / "table_checks")
        res.append(r)
        if r["keys_differing_numpy"] or r["rows_differing_idea145"] or r["part_lists_differing_idea145"]:
            print("DIFFERS", name, seed, r)
(out / "table_checks.json").write_text(json.dumps(res, indent=1))
print("tables checked", len(res), "all zero:", all(not (r["keys_differing_numpy"] or r["rows_differing_idea145"] or r["part_lists_differing_idea145"]) for r in res))

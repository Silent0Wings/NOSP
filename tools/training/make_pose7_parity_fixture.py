"""Write tests/neural/fixtures/pose7_parity_multidist.txt.

100 poses of the multi-distance bunny dataset (fixed seed), the cameras
(position + orbit target = provenance AABB centre) and the EXPECTED 7D features
from dataset_preprocessor.normalize_poses (stats from compute_norm_stats over the
whole dataset). tests/neural/test_pose7_parity.cpp encodes the cameras with
PoseTensorEncoder::EncodePose7 and compares within 1e-6.

Run from the repo root:  tools/training/.venv/Scripts/python tools/training/make_pose7_parity_fixture.py
"""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
from nosp_schema import load_nosp_dataset  # noqa: E402
from dataset_preprocessor import compute_norm_stats, normalize_poses  # noqa: E402

DS = ROOT / ".ignore/benchmark_results/bunny_dataset_multidist.nospds"
OUT = ROOT / "tests/neural/fixtures/pose7_parity_multidist.txt"
SEED, N = 1337, 100

_, recs = load_nosp_dataset(DS)
prov = json.loads(Path(str(DS) + ".provenance.json").read_text())
tgt = np.array([(prov[f"aabb_min_{a}"] + prov[f"aabb_max_{a}"]) / 2 for a in "xyz"], np.float32)

stats = compute_norm_stats(recs)
idx = np.sort(np.random.default_rng(SEED).choice(len(recs), N, replace=False))
sel = recs[idx]
feats = normalize_poses(sel, stats)
pos = np.stack([sel["pose"]["posX"], sel["pose"]["posY"], sel["pose"]["posZ"]], 1).astype(np.float32)

with OUT.open("w", newline="\n") as f:
    f.write("# pose7 parity fixture: dataset=bunny_dataset_multidist.nospds seed=%d n=%d\n" % (SEED, N))
    f.write("# convention: [p_hat, q]; p_hat=(p-center)/radius (float64); q unit, qw>=0 (direction_yaw_pitch record)\n")
    f.write("stats %.17g %.17g %.17g %.17g\n" % (*stats.center, stats.radius))
    f.write("# index posX posY posZ tgtX tgtY tgtZ | expected7\n")
    for i in range(N):
        row = [int(idx[i])] + [float(v) for v in pos[i]] + [float(v) for v in tgt]
        f.write("%d " % row[0] + " ".join("%.9g" % v for v in row[1:]) + " | "
                + " ".join("%.9g" % float(v) for v in feats[i]) + "\n")
print("wrote", OUT, "radius ratio max/min", np.linalg.norm(feats[:, :3], axis=1).max() / np.linalg.norm(feats[:, :3], axis=1).min())

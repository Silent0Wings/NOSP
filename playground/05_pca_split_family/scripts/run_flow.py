"""
Idea 05 - PCA split family (family 4), declared on the shared pipeline engine
(rebuild: .ignore/implementation/plan_fake_data_idea_05.md).

The stages are the shared root-split flow (_shared/family_root.py): measured
family-4 labels from PATH.nospfam, an MLP exported to ONNX, nosp_pred_eval on its
own predictions and on the best constant (pcaAxis, t). Idea-specific: the audit
header reports the PCA frame stability of the mesh.

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list]
"""
import sys
from pathlib import Path
from typing import List

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_shared = IDEA.parent / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))

import family_root as F  # type: ignore # noqa: E402
from pipeline import Params, Pipeline  # type: ignore # noqa: E402


def _obj_triangles(path: Path) -> np.ndarray:
    """(T, 3, 3) triangles of an OBJ, faces fan-triangulated."""
    verts, tris = [], []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split()
        if not parts:
            continue
        if parts[0] == "v":
            verts.append([float(x) for x in parts[1:4]])
        elif parts[0] == "f":
            idx = [int(tok.split("/")[0]) for tok in parts[1:]]
            idx = [i - 1 if i > 0 else len(verts) + i for i in idx]
            tris += [(idx[0], idx[k], idx[k + 1]) for k in range(1, len(idx) - 1)]
    v = np.asarray(verts, np.float64)
    return v[np.asarray(tris, np.int64)]


def frame_stability(ctx, lab, prov) -> List[str]:
    """PcaFrameStability (SplitFamily.cpp) recomputed from the mesh: centroid
    covariance eigenvalues l0 >= l1 >= l2, min(l0 - l1, l1 - l2) / l0 (invariant
    under the loader's centring and uniform scale; the C++ value for the bunny,
    0.175101, is pinned in split_families_ext). Refused, not estimated, when the
    triangle count differs from the collector's."""
    mesh = Path(prov.get("mesh_path", ""))
    if not mesh.is_file():
        return [f"frame stability: unavailable (mesh not found: {mesh})  "]
    tris = _obj_triangles(mesh)
    if len(tris) != int(prov.get("triangle_count", -1)):
        return [f"frame stability: unavailable ({len(tris)} triangles parsed, collector had "
                f"{prov.get('triangle_count')})  "]
    c = tris.mean(axis=1)
    d = c - c.mean(axis=0)
    lam = np.sort(np.linalg.eigvalsh(d.T @ d / len(d)))[::-1]
    stab = float(max(0.0, min(lam[0] - lam[1], lam[1] - lam[2]) / lam[0]))
    ctx.metrics["pca_frame_stability"] = round(stab, 6)
    return [f"frame stability (min eigen gap / l0; recomputed from the mesh): **{stab:.4f}** "
            f"(eigenvalues {', '.join(f'{x:.4g}' for x in lam)})  "]


PIPE = Pipeline(
    IDEA,
    gate=F.gate_text(F.PCA),
    params=Params(**F.PARAMS),
    stages=F.stages(F.PCA, audit_extra=frame_stability),
    gate_spec=F.gate_spec(F.PCA),
)

if __name__ == "__main__":
    PIPE.main()

"""
Helpers for idea 31 (kNN cross-mesh transfer), used by scripts/run_flow.py.

Everything here is arithmetic over numbers that the C++ tool (nosp_knn_cross_mesh)
or the datasets measured. Nothing is sampled, defaulted or invented (PLAYGROUND_RULES
rule 9). The flow declares the gate; this module only checks, summarises and formats.

  descriptor_parity      tool dims 0..7 vs geometry_descriptors (cross-check)
  zscore_matrix          z-score over the LOMO meshes, then pairwise Euclidean distance
  index_identity         canonical kNN index identity (sha256) for provenance
  prediction_provenance  one prediction_provenance entry (check_integrity C5)
  arm / mean_of          read the tool's summary.json (ContractError on a missing key)
  render_report          the markdown report (reports/knn_lomo_summary.md)
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

import numpy as np

DESCRIPTOR_DIM = 24      # g = [8D idea-17 descriptor || 16-bin sorted silhouette signature]
IDEA17_DIM = 8           # dims 0..7 are the idea-17 descriptor
FEATURE_NAMES = ("aspect_ratio_y", "aspect_ratio_z", "compactness", "pca_lambda_1",
                 "pca_lambda_2", "pca_lambda_3", "log_triangles", "density_factor")
PROVENANCE_MODE = "knn-cross-mesh-lookup"
PROVENANCE_NOTE = ("non-parametric kNN index; predicted bin cost looked up in the held-out "
                   "dataset's measured costVector (same as idea 17)")
MAIN_HEAD = ("| Held-Out Mesh | Views | eta (pooled) | Mean eta | Median eta | "
             "Cost Ratio (C_pred/C_opt) | SAH Ratio (C_pred/C_SAH) | Regr % | Status |")
MAIN_SEP = "|:---|---:|---:|---:|---:|---:|---:|---:|:---:|"


class ContractError(ValueError):
    """The tool output lacks a key the flow needs. A contract break, never a default."""


def need(obj: Any, key: str, where: str) -> Any:
    if not isinstance(obj, dict) or key not in obj:
        raise ContractError(f"{where}: key {key!r} missing from the tool output")
    return obj[key]


def arm(summary: Dict[str, Any], name: str) -> Dict[str, Any]:
    return need(need(summary, "arms", "summary"), name, "arms")


def mean_of(values: Sequence[float]) -> float:
    vals = [float(v) for v in values]
    return sum(vals) / len(vals)


# -- descriptors -------------------------------------------------------------------
def descriptor_parity(name: str, tool_vec: Sequence[float], py_vec: Sequence[float],
                      tol: float) -> List[str]:
    """Mismatch messages for dims 0..7 of one mesh (an empty list means parity)."""
    if len(tool_vec) != DESCRIPTOR_DIM:
        return [f"{name}: tool descriptor has {len(tool_vec)} dims, expected {DESCRIPTOR_DIM}"]
    problems: List[str] = []
    for i in range(IDEA17_DIM):
        t, q = float(tool_vec[i]), float(py_vec[i])
        diff = abs(t - q)
        if not diff <= tol:  # also true for NaN
            problems.append(f"{name} dim {i} ({FEATURE_NAMES[i]}): tool {t:.9g} vs python {q:.9g} "
                            f"(|diff| {diff:.3g} > {tol:g})")
    return problems


def zscore_matrix(names: Sequence[str], vectors: Dict[str, Sequence[float]]):
    """z-score each of the 24 dims over the given meshes (population std), then the
    pairwise Euclidean distance. A dim that is constant across the meshes carries no
    distance and is left at 0."""
    X = np.asarray([[float(x) for x in vectors[n]] for n in names], dtype=np.float64)
    if X.ndim != 2 or X.shape[1] != DESCRIPTOR_DIM:
        raise ContractError(f"descriptor matrix has shape {X.shape}, expected (n, {DESCRIPTOR_DIM})")
    mu = X.mean(axis=0)
    sd = X.std(axis=0)
    Z = np.zeros_like(X)
    for j in range(X.shape[1]):
        if sd[j] > 0.0:
            Z[:, j] = (X[:, j] - mu[j]) / sd[j]
    D = np.sqrt(((Z[:, None, :] - Z[None, :, :]) ** 2).sum(axis=2))
    return Z, D


def descriptor_markdown(names: Sequence[str], tool_vecs: Dict[str, Sequence[float]],
                        dist: Sequence[Sequence[float]], tol: float) -> str:
    lines = [
        f"Dims 0..7 of the tool descriptor were checked against "
        f"`geometry_descriptors.extract_mesh_descriptors` within abs {tol:g} (passed). "
        f"The 24D vector is the idea-17 8D descriptor plus a 16-bin sorted silhouette signature.",
        "",
        "### 1a. Idea-17 8D descriptor (tool output)",
        "",
        "| Mesh | " + " | ".join(FEATURE_NAMES) + " |",
        "|:---|" + "---:|" * IDEA17_DIM,
    ]
    for n in names:
        cells = [f"{float(v):.4f}" for v in tool_vecs[n][:IDEA17_DIM]]
        lines.append(f"| `{n}` | " + " | ".join(cells) + " |")
    lines += ["", "### 1b. Silhouette signature (dims 8..23)", "",
              "| Mesh | min | max | mean |", "|:---|---:|---:|---:|"]
    for n in names:
        sig = [float(v) for v in tool_vecs[n][IDEA17_DIM:]]
        lines.append(f"| `{n}` | {min(sig):.4f} | {max(sig):.4f} | {mean_of(sig):.4f} |")
    lines += ["", "### 1c. Pairwise distance (24D, z-scored over the 5 LOMO meshes, Euclidean)", "",
              "| | " + " | ".join(f"`{n}`" for n in names) + " |",
              "|:---|" + "---:|" * len(names)]
    for i, n in enumerate(names):
        lines.append(f"| `{n}` | " + " | ".join(f"{dist[i][j]:.3f}" for j in range(len(names))) + " |")
    return "\n".join(lines) + "\n"


# -- provenance ----------------------------------------------------------------------
def index_identity(pool_dataset_sha256: Sequence[str], k_mesh: int, k: int, eps: float,
                   tool_sha256: str) -> str:
    """sha256 of the canonical string (sorted pool dataset hashes, k_mesh, k, eps, tool)."""
    canon = "|".join([
        "pool=" + ",".join(sorted(pool_dataset_sha256)),
        f"k_mesh={int(k_mesh)}",
        f"k={int(k)}",
        f"eps={float(eps)!r}",
        f"tool={tool_sha256}",
    ])
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def prediction_provenance(*, csv_path: Path, rows: int, model_sha256: str,
                          train_sha256: Sequence[str], eval_sha256: str) -> Dict[str, Any]:
    return {
        "csv": str(csv_path),
        "onnx": "",
        "checkpoint": "",
        "mode": PROVENANCE_MODE,
        "rows": int(rows),
        "model_sha256": model_sha256,
        "train_dataset_sha256": ",".join(train_sha256),
        "eval_dataset_sha256": eval_sha256,
        "note": PROVENANCE_NOTE,
    }


# -- report cells ----------------------------------------------------------------------
def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def _gen(x: Any) -> str:
    if x is None:
        return "-"
    if isinstance(x, bool):
        return str(x)
    if isinstance(x, float):
        return f"{x:.4f}"
    if isinstance(x, (int, str)):
        return str(x)
    return json.dumps(x, sort_keys=True)


def metric_cells(m: Dict[str, Any], where: str) -> List[str]:
    """Views | eta pooled | mean | median | cost | SAH | regression %, from one arm dict."""
    g = lambda k: need(m, k, where)  # noqa: E731
    return [
        str(g("views")),
        f"{float(g('eta_pooled')):.4f}",
        f"{float(g('mean_eta')):.4f}",
        f"{float(g('median_eta')):.4f}",
        f"{float(g('cost_ratio')):.4f}",
        f"{float(g('sah_ratio')):.4f}",
        f"{float(g('regression_pct')):.1f}%",
    ]


def read_idea17(path: Path) -> Optional[Dict[str, Any]]:
    """idea 17's verdict key_metrics, cited (never rerun). None when the file is absent."""
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8")).get("key_metrics") or {}


# -- report ---------------------------------------------------------------------------
def render_report(*, meta: Dict[str, Any], descriptor_md: str, folds: List[Dict[str, Any]],
                  dragon: Dict[str, Any], idea17: Optional[Dict[str, Any]], idea17_path: Path,
                  gate_row: Callable[[Dict[str, Any]], bool], conclusion: str,
                  few_shot_arms: Sequence[str]) -> str:
    out: List[str] = []
    out += [
        "# kNN Cross-Mesh Transfer (idea 31): LOMO summary",
        "",
        f"> **Gate (declared, rule 4):** {meta['gate_text']}  ",
        f"> **Verdict:** **{meta['verdict']}** ({meta['passed']}/{meta['total']} held-out meshes "
        f"satisfy the gate) | **Mode:** `{meta['mode']}` | **Views per mesh:** `{meta['views']}` | "
        f"**Rays:** `{meta['rays']}` | **Seed:** `{meta['seed']}`  ",
        f"> **Parameters:** k_mesh={meta['k_mesh']}, k={meta['k']}, eps={meta['eps']:g}, "
        f"few_shot={meta['few_shot']}  ",
        f"> **Detail:** {meta['detail']}",
        "",
        "---",
        "",
        "## 1. Descriptors and distances",
        "",
        descriptor_md,
        "---",
        "",
        "## 2. Per-fold results",
        "",
        "Each fold: target = held-out mesh, pool = the other four LOMO meshes. Zero-shot uses no "
        "labels of the target. Few-shot arms add m measured views of the target to the index; "
        "their ids are in the tool's `shot_view_ids`.",
        "",
        "### 2a. Zero-shot (gated)",
        "",
        MAIN_HEAD,
        MAIN_SEP,
    ]
    for f in folds:
        zs = arm(f, "zero_shot")
        status = "PASS" if gate_row({"eta_pooled": zs.get("eta_pooled"),
                                     "cost_ratio": zs.get("cost_ratio")}) else "FAIL"
        out.append(f"| `{f['held_out_mesh']}` | " + " | ".join(metric_cells(zs, "zero_shot"))
                   + f" | {status} |")
    out += ["", "### 2b. Zero-shot diagnostics", "",
            "| Held-Out Mesh | mean cost reduction % | rejected fallbacks | own-winner matches |",
            "|:---|---:|---:|---:|"]
    for f in folds:
        zs = arm(f, "zero_shot")
        out.append(f"| `{f['held_out_mesh']}` | {float(need(zs, 'mean_cost_reduction_pct', 'zero_shot')):.4f} | "
                   f"{_gen(need(zs, 'rejected_fallbacks', 'zero_shot'))} | "
                   f"{_gen(need(zs, 'own_winner_matches', 'zero_shot'))} |")

    out += ["", "### 2c. Few-shot arms (not gated) with their zero-shot pair on the same views", "",
            "Rejected bins: when the voted bin has a non-finite measured cost on the target, the "
            "fold falls back to the SAH cost (eta = 0) and counts it in `rejected_fallbacks` (see 2b). "
            "Idea 17 would have propagated the inf instead.", ""]
    for name in few_shot_arms:
        out += [f"#### {name}", "", "| Held-Out Mesh | Arm | Views | eta (pooled) | Mean eta | "
                "Median eta | Cost Ratio | SAH Ratio | Regr % | Status |",
                "|:---|:---|---:|---:|---:|---:|---:|---:|---:|:---:|"]
        for f in folds:
            fs = arm(f, name)
            pair = need(fs, "zero_shot_same_views", name)
            out.append(f"| `{f['held_out_mesh']}` | {name} | " + " | ".join(metric_cells(fs, name))
                       + " | not gated |")
            out.append(f"| `{f['held_out_mesh']}` | zero_shot_same_views | "
                       + " | ".join(metric_cells(pair, f"{name}.zero_shot_same_views")) + " | not gated |")
        out.append("")
    out += ["### 2d. Upper reference (self) and baseline (training-majority constant bin)", "",
            "| Held-Out Mesh | Arm | Views | eta (pooled) | Mean eta | Median eta | Cost Ratio | "
            "SAH Ratio | Regr % | Status |",
            "|:---|:---|---:|---:|---:|---:|---:|---:|---:|:---:|"]
    for f in folds:
        out.append(f"| `{f['held_out_mesh']}` | self | " + " | ".join(metric_cells(arm(f, "self"), "self"))
                   + " | not gated |")
    for f in folds:
        c = arm(f, "constant")
        out.append(f"| `{f['held_out_mesh']}` | constant (bin {_gen(need(c, 'bin', 'constant'))}) | "
                   + " | ".join(metric_cells(c, "constant")) + " | not gated |")
    out += ["", "---", "",
            "## 3. Which meshes each fold borrowed from", "",
            "`silhouette_cosine` is the occupancy-similarity proxy (plan section 7): the cosine "
            "between target and pool silhouette signatures. Transfer is expected to be weakest "
            "where it is low.", "",
            "| Held-Out Mesh | Pool | selected_meshes | mesh_distances | mesh_weights | "
            "borrowed_from | silhouette_cosine |",
            "|:---|:---|:---|:---|:---|:---|---:|"]
    for f in folds:
        cells = [_cell(_gen(need(f, k, f["held_out_mesh"]))) for k in
                 ("selected_meshes", "mesh_distances", "mesh_weights", "borrowed_from")]
        out.append(f"| `{f['held_out_mesh']}` | {_cell(', '.join(f['pool_meshes']))} | " + " | ".join(cells)
                   + f" | {_cell(_gen(need(f, 'silhouette_cosine', f['held_out_mesh'])))} |")
    out += ["", "---", "", "## 4. Comparison with idea 17 (cited, not rerun)", ""]
    if idea17 is None:
        out.append(f"Not available: `{idea17_path}` is absent, so no comparison is made.")
    else:
        zs_rows = [arm(f, "zero_shot") for f in folds]
        ours = {k: mean_of([need(z, k, "zero_shot") for z in zs_rows])
                for k in ("mean_eta", "eta_pooled", "cost_ratio", "sah_ratio", "regression_pct")}
        out += ["Source: `playground/17_cross_mesh_generalization/reports/verdict.json` key_metrics. "
                "Idea 17 is a ResMLP trained on the other four meshes; idea 31 is zero-shot kNN "
                "lookup. Both use the same LOMO folds and datasets.", "",
                "**Gate difference (not the same gate):** idea 17 decides one run-level row "
                "(mean LOMO mean eta >= 0.20). Idea 31 decides per held-out mesh: pooled eta >= 0.20 "
                "AND cost ratio <= 1.05 on every fold (plan Stage 0 Item 1). The numbers below are "
                "comparable; the verdicts are not.", "",
                "| Quantity | Idea 17 (ResMLP, LOMO) | Idea 31 zero-shot kNN (mean over folds) |",
                "|:---|---:|---:|"]
        pairs = [("mean eta", "lomo_mean_eta", "mean_eta"), ("eta (pooled)", "lomo_eta_pooled", "eta_pooled"),
                 ("cost ratio", "lomo_cost_ratio", "cost_ratio"), ("SAH ratio", "lomo_sah_ratio", "sah_ratio"),
                 ("regression %", "lomo_regression_pct", "regression_pct")]
        for label, key17, key31 in pairs:
            out.append(f"| {label} | {_gen(idea17.get(key17))} | {ours[key31]:.4f} |")
    out += ["", "---", "", "## 5. Dragon tessellation sanity (not gated)", "",
            f"Target `{dragon['target']}`, pool {', '.join('`' + p + '`' for p in dragon['pool'])}, "
            f"k_mesh={dragon['k_mesh']}. Same-shape tessellations are near-duplicates, so this is a "
            "sanity check of the transfer path only, never a LOMO fold.", "",
            "| Arm | Views | eta (pooled) | Mean eta | Median eta | Cost Ratio | SAH Ratio | "
            "Regr % | Status |",
            "|:---|---:|---:|---:|---:|---:|---:|---:|:---:|"]
    dsum = dragon["summary"]
    for name in ("zero_shot", "self"):
        out.append(f"| {name} | " + " | ".join(metric_cells(arm(dsum, name), name)) + " | not gated |")
    out += ["", "---", "", f"**Conclusion:** {conclusion}", ""]
    return "\n".join(out)

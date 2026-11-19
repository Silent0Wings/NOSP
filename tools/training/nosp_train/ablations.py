"""
Ablation Study Matrix Runner and Formatter
(tools/training/nosp_train/ablations.py)

Sweeps three Model 1 design choices on the real config-driven pipeline:
  1. Coordinate Representation: Fourier Harmonics (L = 0, 2, 4, 6); L = 0 is the
     raw MLP via `encoding.ablation` (encoding-ablation-hook)
  2. Training Loss Formulation: hard_ce vs expected_cost vs multi_task
     (hard CE + expected cost)
  3. Training Viewpoint Count: N = 256, 1024, 2048 and the full training split

Every (experiment, seed) row is one run of `nosp_train.train.run` with
`model1.TrainingSession` on the dataset named by the base config. Its metrics are
`model1.evaluate` on the TEST split, using the best-validation checkpoint. The run
directory holds the config echo, the dataset sha256 and summary.json (with the
ablation settings and test metrics), so every number regenerates from it.

There is no simulated or dry-run metric path. `AblationRunner.plan` resolves the
configs without training or writing anything; a missing dataset or missing torch
raises instead of producing numbers.

Eta is not reported here: the eta gate is computed by the C++
measured-prediction-evaluator (nosp_pred_eval) from an exported predictions CSV.

Exports structured comparison tables and provenance to
.ignore/benchmark_results/ablation_study.md.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from dataset_preprocessor import normalize_poses
from nosp_train import model1
from nosp_train import train as train_runner
from nosp_train.experiment import CheckpointStore, ExperimentConfig, resolve_repo_path

try:
    import torch
except ImportError:  # pragma: no cover - exercised only in torch-free envs
    torch = None

# tools/training/nosp_train/ablations.py -> repo root (three levels up from the module).
REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_BASE_CONFIG = REPO_ROOT / "tools" / "training" / "configs" / "model1_generalizer.yaml"
DEFAULT_OUT_DIR = ".ignore/training_runs/ablation_study"
DEFAULT_REPORT_PATH = REPO_ROOT / ".ignore" / "benchmark_results" / "ablation_study.md"
DEFAULT_SEEDS: Tuple[int, ...] = (1337,)


class AblationDimension(str, Enum):
    FOURIER_ENCODING = "Coordinate Representation (Fourier Harmonics)"
    LOSS_FORMULATION = "Optimization Objective (Loss Formulation)"
    VIEWPOINT_DENSITY = "Dataset Density Scaling (Viewpoint Count)"


@dataclass
class AblationConfig:
    exp_id: str
    dimension: AblationDimension
    variation_name: str
    # Defaults equal the base config (configs/model1_generalizer.yaml).
    fourier_bands: int = 6             # encoding.L; 0 = raw MLP (encoding.ablation)
    loss_kind: str = "expected_cost"   # model1 loss.kind
    sample_count: int = 0              # training viewpoints; 0 = the full training split


@dataclass
class AblationMetricResult:
    exp_id: str
    dimension: str
    variation_name: str
    seed: int
    train_samples: int
    test_samples: int
    axis_accuracy: float
    tie_aware_axis_accuracy: float
    offset_mae: float
    expected_cost_ratio: float
    oracle_cost_ratio: float
    # NaN when the evaluator did not report them (no SAH reference on the split).
    cost_ratio_sah: float = math.nan
    regret_vs_best_constant: float = math.nan
    depth_mae: float = math.nan
    mode_accuracy: float = math.nan
    best_epoch: int = 0
    epochs_run: int = 0
    train_time_sec: float = 0.0
    config_sha256: Optional[str] = None
    dataset_sha256: Optional[str] = None
    run_dir: str = ""


def get_default_ablation_matrix() -> List[AblationConfig]:
    """
    Produce the canonical 11-point ablation study matrix.

    The old "hybrid curriculum" loss has no counterpart in the config schema
    (`loss.kind` has no warmup stage), so the hybrid row is `multi_task`, the
    composite of hard CE and expected cost.
    """
    matrix: List[AblationConfig] = []

    # 1. Fourier Harmonic Variations
    matrix.extend([
        AblationConfig("EXP-ENC-0", AblationDimension.FOURIER_ENCODING, "Raw MLP (L=0)", fourier_bands=0),
        AblationConfig("EXP-ENC-2", AblationDimension.FOURIER_ENCODING, "Fourier Harmonics (L=2)", fourier_bands=2),
        AblationConfig("EXP-ENC-4", AblationDimension.FOURIER_ENCODING, "Fourier Harmonics (L=4)", fourier_bands=4),
        AblationConfig("EXP-ENC-6", AblationDimension.FOURIER_ENCODING, "Fourier Harmonics (L=6) [Base config]"),
    ])

    # 2. Loss Formulations
    matrix.extend([
        AblationConfig("EXP-LOSS-HARD", AblationDimension.LOSS_FORMULATION, "Hard CE (hard_ce)", loss_kind="hard_ce"),
        AblationConfig("EXP-LOSS-COST", AblationDimension.LOSS_FORMULATION, "Expected Cost (expected_cost) [Base config]",
                       loss_kind="expected_cost"),
        AblationConfig("EXP-LOSS-MULTI", AblationDimension.LOSS_FORMULATION, "Hard CE + Expected Cost (multi_task)",
                       loss_kind="multi_task"),
    ])

    # 3. Viewpoint Density Curve (N must not exceed the training split)
    matrix.extend([
        AblationConfig("EXP-DEN-256", AblationDimension.VIEWPOINT_DENSITY, "N = 256 Viewpoints", sample_count=256),
        AblationConfig("EXP-DEN-1024", AblationDimension.VIEWPOINT_DENSITY, "N = 1024 Viewpoints", sample_count=1024),
        AblationConfig("EXP-DEN-2048", AblationDimension.VIEWPOINT_DENSITY, "N = 2048 Viewpoints", sample_count=2048),
        AblationConfig("EXP-DEN-FULL", AblationDimension.VIEWPOINT_DENSITY, "Full Training Split [Base config]"),
    ])

    return matrix


def resolve_config(base: ExperimentConfig, ablation: AblationConfig, seed: int,
                   out_dir: str) -> ExperimentConfig:
    """Base config with one ablation's settings applied, validated by ExperimentConfig."""
    raw = base.to_dict()
    raw["name"] = f"{base.name}_{ablation.exp_id.lower()}_s{int(seed)}"
    raw["seed"] = int(seed)
    # encoding.ablation switches the Fourier lift off (plain MLP); L = 0 does the same.
    raw["encoding"]["L"] = int(ablation.fourier_bands)
    raw["encoding"]["ablation"] = ablation.fourier_bands == 0
    raw["model"]["fourier_L"] = int(ablation.fourier_bands)
    raw["loss"]["kind"] = ablation.loss_kind
    raw["logging"]["out_dir"] = out_dir
    return ExperimentConfig.from_dict(raw)


def cap_train_split(bundle: "model1.DataBundle", sample_count: int, seed: int) -> int:
    """
    Restrict the training split to a seeded random subset of `sample_count` views
    (0 = keep the whole split). The validation and test splits are untouched.
    Returns the training size actually used.
    """
    train_idx = np.asarray(bundle.splits["train"], dtype=np.int64)
    if sample_count <= 0:
        return int(train_idx.size)
    if sample_count > train_idx.size:
        raise ValueError(
            f"N={sample_count} exceeds the training split ({train_idx.size} views)")

    prepared = bundle.prepared
    rng = np.random.default_rng(int(seed))
    keep = np.sort(rng.choice(train_idx, size=sample_count, replace=False))
    # Same construction as model1.build_data, restricted to the kept indices.
    poses = normalize_poses(prepared.records, prepared.stats)
    costs = np.asarray(prepared.records["costVector"], dtype=np.float32)
    bundle.splits["train"] = keep
    bundle.datasets["train"] = model1.NospSplitDataset(
        prepared.records, poses, costs, bundle.t_grid, keep, prepared.soft_labels)
    return int(keep.size)


def _mean_std(values: Sequence[float]) -> Tuple[float, float]:
    finite = [float(v) for v in values if not math.isnan(float(v))]
    if not finite:
        return math.nan, math.nan
    arr = np.asarray(finite, dtype=np.float64)
    if arr.size < 2:
        return float(arr.mean()), math.nan
    return float(arr.mean()), float(arr.std(ddof=1))


def _cell(values: Sequence[float], scale: float = 1.0, fmt: str = "{:.4f}") -> str:
    mean, std = _mean_std([float(v) * scale for v in values])
    if math.isnan(mean):
        return "n/a"
    if math.isnan(std):
        return fmt.format(mean) + " (std n/a)"
    return f"{fmt.format(mean)} +- {fmt.format(std)}"


class AblationRunner:
    """
    Executes the ablation matrix on the real training pipeline and collects the
    measured test-split metrics, one run per (experiment, seed).
    """

    def __init__(self, matrix: Optional[List[AblationConfig]] = None) -> None:
        self.matrix = matrix or get_default_ablation_matrix()

    def plan(self, base_config: Path = DEFAULT_BASE_CONFIG,
             seeds: Sequence[int] = DEFAULT_SEEDS,
             out_dir: str = DEFAULT_OUT_DIR) -> List[Tuple[AblationConfig, ExperimentConfig]]:
        """Resolve every (ablation, seed) config without training or writing anything."""
        base = ExperimentConfig.load_yaml(base_config)
        return [(cfg, resolve_config(base, cfg, seed, out_dir))
                for cfg in self.matrix for seed in seeds]

    def run_single(self, ablation: AblationConfig, base_config: Path = DEFAULT_BASE_CONFIG,
                   seed: int = 1337, out_dir: str = DEFAULT_OUT_DIR) -> AblationMetricResult:
        if not model1.TORCH_AVAILABLE or torch is None:
            raise RuntimeError("torch is required for ablation runs; there is no simulated fallback")

        base = ExperimentConfig.load_yaml(base_config)
        cfg = resolve_config(base, ablation, seed, out_dir)
        dataset = resolve_repo_path(cfg.section("data")["dataset"])
        if not dataset.is_file():
            raise FileNotFoundError(f"ablation dataset not found: {dataset}")

        start_time = time.perf_counter()
        bundle = model1.build_data(cfg)
        train_samples = cap_train_split(bundle, ablation.sample_count, cfg.seed)
        session = model1.TrainingSession(cfg, bundle=bundle)
        summary = train_runner.run(cfg, epoch_fn=session.epoch_fn, payload_fn=session.payload_fn)

        # Test metrics come from the best-validation checkpoint, the same weights
        # the run reports as its best epoch, not from the last-epoch live model.
        run_dir = train_runner.RunDirectory(Path(summary["run_dir"]))
        arrays, _meta = CheckpointStore(run_dir.checkpoints_dir).load("best")
        session.model.load_state_dict({k: torch.from_numpy(v) for k, v in arrays.items()})
        test = session.evaluate_test()
        duration = time.perf_counter() - start_time

        # Record the ablation settings beside the run, since the config echo cannot
        # carry them (ExperimentConfig rejects unknown keys).
        run_dir.write_summary({
            **summary,
            "ablation": {
                "exp_id": ablation.exp_id,
                "variation_name": ablation.variation_name,
                "seed": int(seed),
                "train_samples": train_samples,
                "test_metrics": test,
            },
        })

        nan = math.nan
        return AblationMetricResult(
            exp_id=ablation.exp_id,
            dimension=ablation.dimension.value,
            variation_name=ablation.variation_name,
            seed=int(seed),
            train_samples=train_samples,
            test_samples=int(test["samples"]),
            axis_accuracy=float(test["axis_accuracy"]),
            tie_aware_axis_accuracy=float(test["tie_aware_axis_accuracy"]),
            offset_mae=float(test["offset_mae"]),
            expected_cost_ratio=float(test["expected_cost_ratio"]),
            oracle_cost_ratio=float(test["oracle_cost_ratio"]),
            cost_ratio_sah=float(test.get("cost_ratio_sah", nan)),
            regret_vs_best_constant=float(test.get("regret_vs_best_constant", nan)),
            depth_mae=float(test.get("depth_mae", nan)),
            mode_accuracy=float(test.get("mode_accuracy", nan)),
            best_epoch=int(summary.get("best_epoch", 0)),
            epochs_run=int(summary.get("epochs_run", 0)),
            train_time_sec=duration,
            config_sha256=summary.get("config_sha256"),
            dataset_sha256=(summary.get("dataset_manifest") or {}).get("sha256"),
            run_dir=str(run_dir.path),
        )

    def run_all(self, base_config: Path = DEFAULT_BASE_CONFIG,
                seeds: Sequence[int] = DEFAULT_SEEDS,
                out_dir: str = DEFAULT_OUT_DIR) -> List[AblationMetricResult]:
        return [self.run_single(cfg, base_config, seed, out_dir)
                for cfg in self.matrix for seed in seeds]

    @staticmethod
    def format_markdown_table(results: List[AblationMetricResult]) -> str:
        lines: List[str] = [
            "# NOSP Model 1 Parametric Ablation Study Matrix",
            "",
            "> MEASURED: each value comes from a completed training run (`nosp_train.train` + "
            "`model1.evaluate` on the TEST split, best-validation checkpoint). Cells are mean +- "
            "sample std over seeds; a single seed shows `std n/a`.",
            "",
        ]

        # Group by dimension, keeping experiment order of first appearance
        dimensions: Dict[str, Dict[str, List[AblationMetricResult]]] = {}
        for r in results:
            dimensions.setdefault(r.dimension, {}).setdefault(r.exp_id, []).append(r)

        for dim_name, by_exp in dimensions.items():
            lines.append(f"### {dim_name}")
            lines.append("")
            lines.append("| Experiment ID | Variation Name | Seeds | Axis Acc (%) | Tie-aware Acc (%) | "
                         "Offset MAE | E[C]/C_best | Oracle E[C]/C_best | C/C_SAH | Regret vs Best Constant |")
            lines.append("|---|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|")

            for exp_id, group in by_exp.items():
                lines.append(
                    f"| `{exp_id}` | {group[0].variation_name} | {len(group)} | "
                    f"{_cell([r.axis_accuracy for r in group], 100.0, '{:.2f}')} | "
                    f"{_cell([r.tie_aware_axis_accuracy for r in group], 100.0, '{:.2f}')} | "
                    f"{_cell([r.offset_mae for r in group])} | "
                    f"{_cell([r.expected_cost_ratio for r in group], fmt='{:.5f}')} | "
                    f"{_cell([r.oracle_cost_ratio for r in group], fmt='{:.5f}')} | "
                    f"{_cell([r.cost_ratio_sah for r in group], fmt='{:.5f}')} | "
                    f"{_cell([r.regret_vs_best_constant for r in group], fmt='{:+.5f}')} |"
                )
            lines.append("")

        lines.append("### Provenance (every row regenerates from its run directory)")
        lines.append("")
        lines.append("| Experiment ID | Seed | Train N | Test N | Best Epoch | Epochs | "
                     "Config SHA-256 | Dataset SHA-256 | Run Directory |")
        lines.append("|---|:---:|:---:|:---:|:---:|:---:|---|---|---|")
        for r in results:
            lines.append(
                f"| `{r.exp_id}` | {r.seed} | {r.train_samples} | {r.test_samples} | {r.best_epoch} | "
                f"{r.epochs_run} | `{r.config_sha256}` | `{r.dataset_sha256}` | `{r.run_dir}` |"
            )
        lines.append("")

        return "\n".join(lines)

    @classmethod
    def export_report(cls, results: List[AblationMetricResult], report_path: Path) -> None:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        md = cls.format_markdown_table(results)
        report_path.write_text(md, encoding="utf-8")


def run_ablation_matrix(base_config: Path = DEFAULT_BASE_CONFIG,
                        seeds: Sequence[int] = DEFAULT_SEEDS,
                        out_dir: str = DEFAULT_OUT_DIR,
                        report_path: Path = DEFAULT_REPORT_PATH) -> List[AblationMetricResult]:
    """Run the full matrix on the real pipeline and export the measured report (nosp_train.eval façade)."""
    runner = AblationRunner()
    results = runner.run_all(base_config, seeds, out_dir)
    AblationRunner.export_report(results, report_path)
    return results

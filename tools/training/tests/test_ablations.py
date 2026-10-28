"""
Unit tests for Parametric Ablation Study Matrix
(tools/training/tests/test_ablations.py)

No test here trains a model: the matrix, config resolution, plan output and the
report formatter are checked directly. The formatter is fed hand-built result rows
on purpose, to check the layout and labelling only, not any metric value.
"""

from __future__ import annotations

import inspect
import math
import sys
from pathlib import Path

import pytest

TESTS_DIR = Path(__file__).resolve().parent
TRAINING_DIR = TESTS_DIR.parent
REPO_ROOT = TRAINING_DIR.parent.parent

for p in (str(TRAINING_DIR), str(REPO_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from nosp_train.ablations import (
    AblationDimension,
    AblationMetricResult,
    AblationRunner,
    DEFAULT_BASE_CONFIG,
    get_default_ablation_matrix,
    resolve_config,
)
from nosp_train.experiment import ExperimentConfig


def _result(exp_id: str, seed: int, axis: float, dimension: AblationDimension) -> AblationMetricResult:
    return AblationMetricResult(
        exp_id=exp_id,
        dimension=dimension.value,
        variation_name=f"variation {exp_id}",
        seed=seed,
        train_samples=1000,
        test_samples=200,
        axis_accuracy=axis,
        tie_aware_axis_accuracy=axis,
        offset_mae=0.03,
        expected_cost_ratio=1.001,
        oracle_cost_ratio=1.0,
        config_sha256="deadbeef",
        dataset_sha256="cafe",
        run_dir="runs/x",
    )


def test_default_matrix_generation():
    matrix = get_default_ablation_matrix()
    assert len(matrix) == 11

    dims = {cfg.dimension for cfg in matrix}
    assert AblationDimension.FOURIER_ENCODING in dims
    assert AblationDimension.LOSS_FORMULATION in dims
    assert AblationDimension.VIEWPOINT_DENSITY in dims

    # Every loss variation must be a real model1 loss kind.
    from nosp_train.experiment import LOSS_KINDS
    assert {cfg.loss_kind for cfg in matrix} <= set(LOSS_KINDS)


def test_resolve_config_applies_encoding_and_loss():
    base = ExperimentConfig.load_yaml(DEFAULT_BASE_CONFIG)
    matrix = {cfg.exp_id: cfg for cfg in get_default_ablation_matrix()}

    raw = resolve_config(base, matrix["EXP-ENC-0"], seed=7, out_dir="runs/x")
    assert raw.section("encoding")["ablation"] is True
    assert raw.section("encoding")["L"] == 0
    assert raw.section("model")["fourier_L"] == 0
    assert raw.seed == 7

    fourier = resolve_config(base, matrix["EXP-ENC-4"], seed=7, out_dir="runs/x")
    assert fourier.section("encoding")["ablation"] is False
    assert fourier.section("encoding")["L"] == 4
    assert fourier.section("model")["fourier_L"] == 4

    multi = resolve_config(base, matrix["EXP-LOSS-MULTI"], seed=7, out_dir="runs/x")
    assert multi.section("loss")["kind"] == "multi_task"


def test_plan_resolves_every_run_without_training(tmp_path: Path):
    runner = AblationRunner()
    plan = runner.plan(DEFAULT_BASE_CONFIG, seeds=(1337, 2024), out_dir=str(tmp_path))
    assert len(plan) == len(runner.matrix) * 2
    assert all(isinstance(cfg, ExperimentConfig) for _, cfg in plan)
    # Planning writes nothing into the output directory.
    assert list(tmp_path.iterdir()) == []


def test_no_simulated_metric_path():
    # The dry-run formulas were removed: no run entry point accepts a dry_run flag.
    for fn in (AblationRunner.run_single, AblationRunner.run_all):
        assert "dry_run" not in inspect.signature(fn).parameters


def test_run_single_refuses_missing_dataset(tmp_path: Path):
    base_yaml = tmp_path / "base.yaml"
    base_yaml.write_text(
        "name: t\n"
        "data:\n"
        "  dataset: does/not/exist.nospds\n"
        "logging:\n"
        f"  out_dir: {tmp_path.as_posix()}/runs\n",
        encoding="utf-8",
    )
    runner = AblationRunner()
    # Without torch this raises RuntimeError; with torch it raises FileNotFoundError.
    with pytest.raises((RuntimeError, FileNotFoundError)):
        runner.run_single(runner.matrix[0], base_config=base_yaml, out_dir=str(tmp_path))


def test_markdown_is_labelled_measured_with_provenance(tmp_path: Path):
    results = [
        _result("EXP-ENC-6", 1337, 0.95, AblationDimension.FOURIER_ENCODING),
        _result("EXP-ENC-6", 2024, 0.94, AblationDimension.FOURIER_ENCODING),
        _result("EXP-LOSS-HARD", 1337, 0.96, AblationDimension.LOSS_FORMULATION),
    ]
    md = AblationRunner.format_markdown_table(results)
    assert "# NOSP Model 1 Parametric Ablation Study Matrix" in md
    assert "MEASURED" in md
    assert "EXP-ENC-6" in md
    assert "EXP-LOSS-HARD" in md
    assert "### Provenance" in md
    assert "Key Scientific Takeaways" not in md

    # Two seeds show a mean +- std cell; one seed shows the std as n/a.
    assert "+-" in md
    assert "std n/a" in md

    report_file = tmp_path / "ablation_test_report.md"
    AblationRunner.export_report(results, report_file)
    assert report_file.exists()
    assert report_file.stat().st_size > 500


def test_missing_metric_is_nan_not_zero():
    r = _result("EXP-DEN-FULL", 1337, 0.9, AblationDimension.VIEWPOINT_DENSITY)
    assert math.isnan(r.cost_ratio_sah)
    assert math.isnan(r.regret_vs_best_constant)

"""
Unit tests for Parametric Ablation Study Matrix
(tools/training/tests/test_ablations.py)
"""

from __future__ import annotations

import sys
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
TRAINING_DIR = TESTS_DIR.parent
REPO_ROOT = TRAINING_DIR.parent.parent

for p in (str(TRAINING_DIR), str(REPO_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from nosp_train.ablations import (
    AblationDimension,
    AblationRunner,
    get_default_ablation_matrix,
)


def test_default_matrix_generation():
    matrix = get_default_ablation_matrix()
    assert len(matrix) == 10

    dims = {cfg.dimension for cfg in matrix}
    assert AblationDimension.FOURIER_ENCODING in dims
    assert AblationDimension.LOSS_FORMULATION in dims
    assert AblationDimension.VIEWPOINT_DENSITY in dims


def test_ablation_single_dry_run():
    runner = AblationRunner()
    cfg = runner.matrix[0]
    result = runner.run_single(cfg, dry_run=True)

    assert result.exp_id == cfg.exp_id
    assert 0.0 <= result.axis_accuracy <= 1.0
    assert 0.0 <= result.offset_mae <= 1.0
    assert 0.0 <= result.mean_eta <= 1.0
    assert result.train_time_sec > 0.0


def test_ablation_all_dry_run_and_markdown(tmp_path: Path):
    runner = AblationRunner()
    results = runner.run_all(dry_run=True)
    assert len(results) == len(runner.matrix)

    md = runner.format_markdown_table(results)
    assert "# NOSP Model 1 Parametric Ablation Study Matrix" in md
    assert "EXP-ENC-0" in md
    assert "EXP-LOSS-HYBRID" in md
    assert "EXP-DEN-4096" in md
    assert "Key Scientific Takeaways" in md

    report_file = tmp_path / "ablation_test_report.md"
    runner.export_report(results, report_file)
    assert report_file.exists()
    assert report_file.stat().st_size > 500

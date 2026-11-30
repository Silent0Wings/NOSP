"""Idea 231 - the network training script: job keys, the seeded held split, the two loss terms on hand-made numbers, the
mask grow, and the no-CUDA exit (4). No training runs here, no GPU is used and nothing is written except a job file in
pytest's temporary folder."""
import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import train_net as TN  # noqa: E402  (numpy at import; torch is imported inside the functions)


def _job(tmp_path):
    """A complete job of the plan's keys. The paths do not exist: the checks run before any file is read."""
    return {
        "truth_dir_train": str(tmp_path / "truth_train"),
        "truth_dir_calib": str(tmp_path / "truth_calib"),
        "cells_json": str(tmp_path / "cells.json"),
        "ladder": [0.03, 0.04, 0.05],
        "level_db": 30.0,
        "slack_db": 0.25,
        "eps": 0.0,
        "seed": 23108,
        "net": {"hidden": [64, 32], "pos_weight": 20, "level_weight": 0.5, "level_over": 0.9, "target_ring": 1,
                "learning_rate": 0.002, "weight_decay": 0.0001, "max_steps": 4000, "patience": 300,
                "held_share": 0.15},
        "out_dir": str(tmp_path / "out"),
        "result": str(tmp_path / "result.json"),
    }


def test_check_job_accepts_the_full_job(tmp_path):
    TN.check_job(_job(tmp_path))


@pytest.mark.parametrize("key", ["truth_dir_train", "cells_json", "seed", "result"])
def test_check_job_refuses_a_missing_top_key(tmp_path, key):
    job = _job(tmp_path)
    del job[key]
    with pytest.raises(TN.JobError):
        TN.check_job(job)


@pytest.mark.parametrize("key", ["hidden", "pos_weight", "held_share", "patience"])
def test_check_job_refuses_a_missing_net_key(tmp_path, key):
    job = _job(tmp_path)
    del job["net"][key]
    with pytest.raises(TN.JobError):
        TN.check_job(job)


def test_check_job_refuses_other_than_two_hidden_layers(tmp_path):
    job = _job(tmp_path)
    job["net"]["hidden"] = [64, 32, 16]
    with pytest.raises(TN.JobError):
        TN.check_job(job)


def test_check_job_refuses_a_held_share_of_zero(tmp_path):
    job = _job(tmp_path)
    job["net"]["held_share"] = 0.0
    with pytest.raises(TN.JobError):
        TN.check_job(job)


def test_split_held_rows_counts_and_partition():
    pytest.importorskip("torch")
    fit, held = TN.split_held_rows(384, 0.15, 23108)
    assert held.size == round(0.15 * 384) == 58
    assert fit.size == 384 - 58
    assert np.array_equal(np.sort(np.concatenate([fit, held])), np.arange(384))
    assert np.all(np.diff(fit) > 0) and np.all(np.diff(held) > 0)


def test_split_held_rows_has_at_least_one_held_view():
    pytest.importorskip("torch")
    fit, held = TN.split_held_rows(5, 0.15, 1)
    assert held.size == 1 and fit.size == 4


def test_split_held_rows_is_seeded():
    pytest.importorskip("torch")
    a = TN.split_held_rows(100, 0.15, 7)
    b = TN.split_held_rows(100, 0.15, 7)
    c = TN.split_held_rows(100, 0.15, 8)
    assert np.array_equal(a[1], b[1])
    assert not np.array_equal(a[1], c[1])


def test_split_held_rows_refuses_too_few_views():
    pytest.importorskip("torch")
    with pytest.raises(TN.JobError):
        TN.split_held_rows(1, 0.15, 1)


def test_level_loss_is_one_sided_with_hand_numbers():
    torch = pytest.importorskip("torch")
    pred = torch.tensor([1.0, 0.0])
    target = torch.tensor([0.0, 1.0])
    # e = [1, -1]: the looser stop costs 0.9, the tighter one 0.1; mean 0.5
    assert math.isclose(float(TN.level_loss(pred, target, 0.9)), 0.5, rel_tol=1e-6)
    only_loose = TN.level_loss(torch.tensor([1.0]), torch.tensor([0.0]), 0.9)
    only_tight = TN.level_loss(torch.tensor([0.0]), torch.tensor([1.0]), 0.9)
    assert math.isclose(float(only_loose), 0.9, rel_tol=1e-6)
    assert math.isclose(float(only_tight), 0.1, rel_tol=1e-6)


def test_loss_terms_bce_weights_only_needed_cells():
    torch = pytest.importorskip("torch")
    zero = torch.zeros(1, 1)
    kw = {"pos_weight": 20.0, "level_weight": 0.5, "level_over": 0.9}
    lvl_ok = torch.tensor([0.3])
    # logit 0 against a 0 target: plain log 2 (no pos_weight)
    _, bce0, _ = TN.loss_terms(zero, lvl_ok, torch.zeros(1, 1), lvl_ok, **kw)
    assert math.isclose(float(bce0), math.log(2.0), rel_tol=1e-6)
    # logit 0 against a 1 target: 20 times log 2 (pos_weight on the needed cell)
    _, bce1, _ = TN.loss_terms(zero, lvl_ok, torch.ones(1, 1), lvl_ok, **kw)
    assert math.isclose(float(bce1), 20.0 * math.log(2.0), rel_tol=1e-6)


def test_loss_terms_total_adds_half_the_level_loss():
    torch = pytest.importorskip("torch")
    zero = torch.zeros(1, 1)
    total, bce, lvl = TN.loss_terms(zero, torch.tensor([1.0]), torch.ones(1, 1), torch.tensor([0.0]),
                                    pos_weight=20.0, level_weight=0.5, level_over=0.9)
    assert math.isclose(float(lvl), 0.9, rel_tol=1e-6)
    assert math.isclose(float(total), float(bce) + 0.5 * 0.9, rel_tol=1e-6)


def test_mask_targets_grow_by_one_ring():
    # a line of three cells: 0 - 1 - 2; the needed cell 0 grows to cells 0 and 1 with one ring
    nbr_start = np.array([0, 1, 3, 4], np.int64)
    nbr = np.array([1, 0, 2, 1], np.int64)
    need = np.array([[True, False, False]])
    out = TN.mask_targets(need, nbr_start, nbr, 1)
    assert out.dtype == np.float32
    assert out.tolist() == [[1.0, 1.0, 0.0]]


def test_standardise_stats_sets_a_constant_deviation_to_one():
    feats = np.array([[1.0, 5.0], [3.0, 5.0]], np.float32)
    mean, std = TN.standardise_stats(feats)
    assert mean.dtype == np.float32 and std.dtype == np.float32
    assert np.allclose(mean, [2.0, 5.0])
    assert np.allclose(std, [1.0, 1.0])


def test_no_cuda_exits_4_and_writes_nothing(tmp_path, monkeypatch, capsys):
    torch = pytest.importorskip("torch")
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    monkeypatch.setenv("NOSP_ALLOW_CPU_TRAIN", "1")
    monkeypatch.setenv("NOSP_TRAIN_DEVICE", "cpu")
    job_path = tmp_path / "job.json"
    job_path.write_text(json.dumps(_job(tmp_path)), encoding="utf-8")
    assert TN.main(["--job", str(job_path)]) == 4
    assert "CUDA is not available" in capsys.readouterr().out
    assert not (tmp_path / "result.json").exists()
    assert not (tmp_path / "out").exists()


def test_bad_job_exits_2(tmp_path):
    job = _job(tmp_path)
    del job["net"]["patience"]
    job_path = tmp_path / "job.json"
    job_path.write_text(json.dumps(job), encoding="utf-8")
    assert TN.main(["--job", str(job_path)]) == 2

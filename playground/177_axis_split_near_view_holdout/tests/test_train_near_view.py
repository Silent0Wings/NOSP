"""
Idea 177: the early-stop rule, the device rule, and a seconds-long GPU smoke of the training entry.

The smoke trains 3 epochs on a tiny synthetic tensor ON CUDA to prove the entry runs there; it is skipped when
CUDA is missing and it never trains on the CPU. Its costs are test fixtures and reach no flow.

  tools/training/.venv/Scripts/python.exe -B -m pytest playground/177_axis_split_near_view_holdout/tests -p no:cacheprovider
"""
from __future__ import annotations

import importlib.util
import math
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import train_near_view as T  # noqa: E402

RULE = T.StopRule(min_epochs=60, window=5, patience=30, max_epochs=200)
CONFIG = IDEA / "configs" / "model1_near_view.yaml"


def feed(rule, values):
    stop = T.SmoothedEarlyStop(rule)
    kept = []
    for v in values:
        if stop.update(v):
            kept.append(len(stop.values))
        if stop.stopped:
            break
    return stop, kept


# -- the early-stop rule ------------------------------------------------------------------------------------

def test_idea_22s_fault_cannot_happen_an_early_lucky_epoch_is_never_kept():
    """Idea 22, seed 7: the best single validation value was epoch 1 and the run stopped at epoch 31 with those
    weights. Here epoch 1 is the lowest value of the whole run and it still cannot be kept."""
    values = [0.5] + [1.0 + 0.001 * (i % 7) for i in range(199)]
    stop, kept = feed(RULE, values)
    assert stop.best_epoch >= RULE.min_epochs
    assert min(kept) >= RULE.min_epochs
    assert stop.stop_epoch >= RULE.min_epochs + RULE.patience


def test_a_plain_patience_stop_would_have_kept_epoch_one():
    """The same values under idea 22's rule (no minimum, window 1): the fault, for contrast."""
    values = [0.5] + [1.0] * 60
    stop, _ = feed(T.StopRule(min_epochs=1, window=1, patience=30, max_epochs=200), values)
    assert stop.best_epoch == 1 and stop.stop_epoch == 31


def test_no_stop_before_the_minimum_plus_patience():
    stop, _ = feed(RULE, [1.0] * 200)
    assert stop.stop_epoch == RULE.min_epochs + RULE.patience  # first eligible epoch is the best, then 30 stale ones
    assert stop.best_epoch == RULE.min_epochs


def test_the_signal_is_the_mean_of_the_window_not_one_value():
    """One lucky epoch inside a bad stretch loses to a steadily good stretch."""
    values = [2.0] * 59 + [1.0] * 5 + [2.0] * 4 + [0.2] + [2.0] * 4 + [1.1] * 40
    stop = T.SmoothedEarlyStop(RULE)
    for v in values:
        stop.update(v)
    assert stop.best_epoch == 64  # the window of five 1.0 values (epochs 60..64), not the single 0.2 at epoch 69
    assert stop.best == pytest.approx(1.0)
    assert stop.smoothed[68] == pytest.approx((2.0 * 4 + 0.2) / 5)


def test_smoothed_values_need_a_full_window():
    stop = T.SmoothedEarlyStop(T.StopRule(min_epochs=1, window=3, patience=5, max_epochs=10))
    assert stop.update(1.0) is False and stop.update(1.0) is False
    assert stop.smoothed[:2] == [None, None]
    assert stop.update(1.0) is True and stop.best_epoch == 3


def test_improvement_resets_the_patience():
    values = [1.0] * 60 + [1.0] * 29 + [0.5] * 5 + [1.0] * 100
    stop, _ = feed(RULE, values)
    assert stop.best_epoch == 94  # the window of five 0.5 values
    assert stop.stop_epoch == 94 + RULE.patience


def test_it_stops_at_the_maximum_and_then_changes_nothing():
    rule = T.StopRule(min_epochs=2, window=2, patience=50, max_epochs=6)
    stop = T.SmoothedEarlyStop(rule)
    for v in [5.0, 4.0, 3.0, 2.0, 1.0, 0.9]:
        stop.update(v)
    assert stop.stopped and stop.stop_epoch == 6 and stop.best_epoch == 6
    before = stop.describe()
    assert stop.update(0.0) is False  # the fixed-epochs arm goes on training; the early stop is frozen
    assert stop.describe() == before and len(stop.values) == 6


def test_non_finite_values_are_never_the_best():
    rule = T.StopRule(min_epochs=1, window=1, patience=3, max_epochs=10)
    stop, kept = feed(rule, [float("nan"), float("inf"), float("nan")])
    assert kept == [] and stop.best_epoch == 0 and stop.stopped


def test_rules_that_could_keep_nothing_are_refused():
    assert T.StopRule(60, 5, 30, 200).problems() == []
    assert T.StopRule(min_epochs=60, window=5, patience=30, max_epochs=40).problems()
    assert T.StopRule(min_epochs=0, window=5, patience=30, max_epochs=40).problems()
    assert T.StopRule(min_epochs=2, window=0, patience=30, max_epochs=40).problems()
    assert T.StopRule(min_epochs=2, window=2, patience=0, max_epochs=40).problems()
    with pytest.raises(ValueError):
        T.SmoothedEarlyStop(T.StopRule(min_epochs=60, window=5, patience=30, max_epochs=40))


def test_the_rule_comes_from_the_config_and_quick_overrides_it():
    optim = {"epochs": 200, "patience": 30, "min_epochs": 60, "smooth_window": 5}
    assert T.stop_rule_from(optim) == RULE
    assert T.stop_rule_from(optim, {"min_epochs": 2, "window": 2, "patience": 2, "max_epochs": 3}) == T.StopRule(2, 2, 2, 3)
    assert T.stop_rule_from(optim, {"max_epochs": None}) == RULE


def test_the_idea_config_holds_the_fixed_rule():
    config = T.load_config(CONFIG)
    assert T.stop_rule_from(config["optim"]) == RULE
    m, e, l = config["model"], config["encoding"], config["loss"]
    assert (m["hidden_width"], m["depth"], e["L"], l["kind"]) == (128, 4, 4, "expected_cost")  # idea 22's values
    assert T.fourier_bands(config) == 4


def test_only_idea_22s_objective_is_accepted(tmp_path):
    text = CONFIG.read_text(encoding="utf-8")
    bad = tmp_path / "bad.yaml"
    bad.write_text(text.replace("kind: expected_cost", "kind: hard_ce"), encoding="utf-8")
    with pytest.raises(ValueError, match="expected_cost"):
        T.load_config(bad)


# -- the three pieces written out here stay equal to the originals in tools/training -----------------------------
# (the trainer does not import nosp_train.model1 / experiment / model1_cli; these tests do, to pin the copies)

def test_the_yaml_is_a_valid_shared_experiment_config_and_the_model_is_idea_22s():
    torch = pytest.importorskip("torch")
    from nosp_train import model1 as M1  # type: ignore
    from nosp_train.experiment import ExperimentConfig  # type: ignore

    shared = ExperimentConfig.load_yaml(CONFIG)
    config = T.load_config(CONFIG)
    torch.manual_seed(5)
    theirs = M1.model_from_config(shared)
    torch.manual_seed(5)
    ours = T.build_model(config)
    a, b = theirs.state_dict(), ours.state_dict()
    assert list(a) == list(b)
    assert all(torch.equal(a[k], b[k]) for k in a)  # same layers, same order of random draws
    pose = torch.zeros(3, 7)
    assert all(torch.equal(x, y) for x, y in zip(theirs.forward_with_mode(pose), ours.forward_with_mode(pose)))
    for section in ("model", "loss", "encoding", "data"):
        assert {k: shared.section(section)[k] for k in config[section]} == config[section]


def test_the_objective_is_what_model1_compute_loss_computes_for_expected_cost():
    torch = pytest.importorskip("torch")
    from nosp_train import model1 as M1  # type: ignore

    config = T.load_config(CONFIG)
    gen = torch.Generator().manual_seed(11)  # test fixture
    n = 16
    costs = 1.0 + torch.rand(n, 153, generator=gen)
    costs[:, :4] = float("inf")  # rejected candidates, as real cost vectors have
    batch = {"costs": costs, "axis": torch.randint(0, 3, (n,), generator=gen),
             "offset": torch.rand(n, 1, generator=gen), "best_cost": costs[:, 4:].min(dim=1).values,
             "depth": torch.where(torch.rand(n, generator=gen) > 0.5, torch.rand(n, generator=gen), torch.full((n,), float("nan"))),
             "mode": torch.randint(0, 4, (n,), generator=gen)}
    outputs = (torch.randn(n, 3, generator=gen), torch.rand(n, 1, generator=gen), torch.rand(n, 1, generator=gen),
               torch.randn(n, 4, generator=gen))
    ours = T.batch_loss(config, outputs, batch)
    theirs, _ = M1.compute_loss("expected_cost", outputs[0], outputs[1], batch, torch.linspace(0, 1, 51),
                                tau=float(config["loss"]["tau"]), lambda_offset=float(config["loss"]["lambda_offset"]),
                                depth=outputs[2], mode_logits=outputs[3])
    assert torch.equal(ours, theirs)


def test_the_split_mode_label_is_model1s():
    pytest.importorskip("torch")
    from nosp_train import model1 as M1  # type: ignore

    records = np.zeros(6, dtype=[("bestAxis", "<u4"), ("headroomPct", "<f4"), ("viewDepthHeadroomPct", "<f4")])
    records["bestAxis"] = [0, 1, 2, 0, 1, 2]
    records["headroomPct"] = [1.0, 2.0, 3.0, np.nan, 2.0, 2.0]
    records["viewDepthHeadroomPct"] = [2.0, 2.0, np.nan, 5.0, 1.0, 2.5]
    ours = T.view_depth_mode_label(records)
    assert ours.tolist() == [3, 1, 2, 0, 1, 3]
    assert (ours == M1.view_depth_mode_label(records)).all() and T.VIEW_DEPTH_MODE == M1.VIEW_DEPTH_MODE


def test_the_export_contract_is_model1_clis():
    pytest.importorskip("torch")
    from nosp_train import model1_cli as CLI  # type: ignore

    assert T.EXPORT_INPUT_NAME == CLI.EXPORT_INPUT_NAME and T.EXPORT_OUTPUT_NAMES == tuple(CLI.EXPORT_OUTPUT_NAMES)
    assert T.ONNX_OPSET_VERSION == CLI.ONNX_OPSET_VERSION and T.POSE_FEATURES_7 == CLI.POSE_FEATURES_7


# -- the device rule ----------------------------------------------------------------------------------------

def test_a_cpu_device_record_is_refused():
    with pytest.raises(T.CpuTrainingRefused):
        T.require_cuda({"device": "cpu", "cpu_fallback": True})
    with pytest.raises(T.CpuTrainingRefused):
        T.require_cuda({"device": "cuda", "cpu_fallback": True})
    with pytest.raises(T.CpuTrainingRefused):
        T.require_cuda(None)
    assert T.require_cuda({"device": "cuda", "cpu_fallback": False})["device"] == "cuda"


def test_the_cpu_switches_are_refused():
    T.refuse_cpu_env({})
    T.refuse_cpu_env({"NOSP_ALLOW_CPU_TRAIN": "0"})
    with pytest.raises(T.CpuTrainingRefused):
        T.refuse_cpu_env({"NOSP_ALLOW_CPU_TRAIN": "1"})
    with pytest.raises(T.CpuTrainingRefused):
        T.refuse_cpu_env({"NOSP_TRAIN_DEVICE": "CPU"})
    with pytest.raises(T.CpuTrainingRefused):
        T.training_device({"NOSP_ALLOW_CPU_TRAIN": "1"})


def test_the_training_entry_refuses_a_cpu_record_before_any_work():
    pytest.importorskip("torch")
    with pytest.raises(T.CpuTrainingRefused):
        T.train_one_seed({}, [0], [1], None, T.StopRule(2, 2, 2, 3), 1, {"device": "cpu", "cpu_fallback": True})


def test_the_command_line_exits_7_when_the_cpu_switch_is_set(monkeypatch, tmp_path):
    monkeypatch.setenv("NOSP_ALLOW_CPU_TRAIN", "1")
    code = T.main(["--dataset", str(tmp_path / "none.nospds"), "--split", str(tmp_path / "none.json"),
                   "--config", str(IDEA / "configs" / "model1_near_view.yaml"), "--seeds", "1", "--out-dir", str(tmp_path)])
    assert code == T.EXIT_CPU_REFUSED
    assert not list(tmp_path.iterdir())  # nothing was written, nothing was trained


# -- the step time behind the full-run estimate -----------------------------------------------------------------

def test_steps_per_epoch_counts_the_last_short_batch():
    assert T.steps_per_epoch(4920, 64) == 77 and T.steps_per_epoch(64, 64) == 1 and T.steps_per_epoch(65, 64) == 2
    assert T.steps_per_epoch(270, 64) == 5 and T.steps_per_epoch(0, 64) == 1


def test_the_steady_step_time_leaves_out_each_seeds_first_epoch():
    runs = [{"epochs_run": 3, "seconds": 0.9, "train_views": 270, "steps_per_epoch": 5, "epoch_seconds": [0.8, 0.05, 0.05]},
            {"epochs_run": 3, "seconds": 0.5, "train_views": 270, "steps_per_epoch": 5, "epoch_seconds": [0.4, 0.04, 0.06]}]
    got = T.steady_step_seconds(runs, 64)
    assert got["basis"] == "steady" and got["epochs_used"] == 4
    assert got["step_seconds"] == pytest.approx(0.01)  # the median of 0.05, 0.05, 0.04, 0.06 over 5 steps


def test_the_steady_step_time_falls_back_to_the_fastest_whole_seed_and_says_so():
    runs = [{"epochs_run": 3, "seconds": 0.9, "train_views": 270}, {"epochs_run": 3, "seconds": 0.3, "train_views": 270}]
    got = T.steady_step_seconds(runs, 64)
    assert got["basis"] == "whole_run_upper" and got["step_seconds"] == pytest.approx(0.3 / 15)
    one_epoch = [{"epochs_run": 1, "seconds": 0.5, "train_views": 64, "epoch_seconds": [0.5]}]
    assert T.steady_step_seconds(one_epoch, 64)["basis"] == "whole_run_upper"
    with pytest.raises(ValueError):
        T.steady_step_seconds([], 64)


def test_the_loop_keeps_the_data_on_the_device_and_slices_one_gather_per_epoch():
    """Static: no per-step gather from the whole dataset, no data loader, nothing moved from the host in the loop."""
    text = (IDEA / "scripts" / "train_near_view.py").read_text(encoding="utf-8")
    loop = text[text.index("for epoch in range(1, rule.max_epochs + 1):"):text.index("seconds = GT.synced_clock(dev.type) - t0")]
    assert "shuffled = {k: v[order] for k, v in data.items()}" in loop
    assert "v[start:start + batch_size] for k, v in shuffled.items()" in loop
    assert "DataLoader" not in text and ".cpu()" not in loop and "np." not in loop and "torch.as_tensor" not in loop
    assert set(T.LOSS_KEYS) < set(T.BATCH_KEYS) and "axis" not in T.LOSS_KEYS


# -- the GPU smoke ------------------------------------------------------------------------------------------

def _tiny_arrays(count: int = 96):
    gen = np.random.default_rng(3)  # test fixture
    costs = (1.0 + gen.random((count, 153))).astype(np.float32)
    best = costs.argmin(axis=1)
    return {"pose": gen.normal(size=(count, 7)).astype(np.float32), "costs": costs,
            "axis": (best // 51).astype(np.int64), "offset": ((best % 51) / 50.0).astype(np.float32).reshape(-1, 1),
            "best_cost": costs.min(axis=1), "depth": np.full(count, np.nan, np.float32),
            "mode": (best // 51).astype(np.int64), "t_grid": np.linspace(0.0, 1.0, 51, dtype=np.float32)}


def test_gpu_smoke_three_epochs_on_cuda():
    torch = pytest.importorskip("torch")
    if not torch.cuda.is_available():
        pytest.skip("no CUDA: the smoke never trains on the CPU")
    device = T.training_device({})
    assert device["device"] == "cuda" and not device["cpu_fallback"]
    config = T.load_config(CONFIG)
    lines = []
    got = T.train_one_seed(_tiny_arrays(), list(range(72)), list(range(72, 96)), config, T.StopRule(2, 2, 2, 3), 1337,
                           device, fixed_arm=True, log=lines.append)
    assert got["device"] == "cuda" and got["epochs_run"] == 3 and len(lines) == 3
    assert 2 <= got["stop"]["best_epoch"] <= 3
    assert all(math.isfinite(h["train_loss"]) and math.isfinite(h["val_expected_cost_ratio"]) for h in got["history"])
    assert got["history"][0]["val_smoothed"] is None  # no full window yet
    assert set(got["state_early"]) == set(got["state_fixed"])
    assert all(v.device.type == "cpu" for v in got["state_early"].values())  # handed back on the host for export
    assert got["parameters"] > 10000 and got["model"]["fourier_bands"] == 4
    assert got["steps_per_epoch"] == 2 and got["batch_size"] == 64 and len(got["epoch_seconds"]) == 3
    assert all(sec > 0 for sec in got["epoch_seconds"]) and sum(got["epoch_seconds"]) <= got["seconds"] + 0.05


def test_gpu_smoke_exports_a_bound_graph(tmp_path):
    torch = pytest.importorskip("torch")
    if not torch.cuda.is_available() or importlib.util.find_spec("onnx") is None:
        pytest.skip("no CUDA or no onnx")
    pytest.importorskip("onnxruntime")
    from dataset_preprocessor import NormalizationStats  # type: ignore
    import infer_time as I

    config = T.load_config(CONFIG)
    arrays = _tiny_arrays()
    got = T.train_one_seed(arrays, list(range(72)), list(range(72, 96)), config, T.StopRule(2, 2, 2, 3), 7,
                           T.training_device({}), fixed_arm=False, log=lambda _text: None)
    assert got["state_fixed"] is None
    fake_dataset = tmp_path / "fixture.nospds"
    fake_dataset.write_bytes(b"test fixture, not a dataset")
    stats = NormalizationStats(center=np.zeros(3), radius=1.0)
    path = tmp_path / "model_early.onnx"
    sha = T.export_arm(got["state_early"], got["model"], path, fake_dataset, stats, {"nosp.idea177_arm": "early"})
    assert path.is_file() and len(sha) == 64
    session = I.open_session(path)
    outs = dict(zip([I.AXIS_OUTPUT, I.OFFSET_OUTPUT],
                    session.run([I.AXIS_OUTPUT, I.OFFSET_OUTPUT], {I.INPUT_NAME: arrays["pose"][:5]})))
    rows = I.decode_rows(outs, [10, 11, 12, 13, 14])
    assert [r[0] for r in rows] == [10, 11, 12, 13, 14] and all(r[2] in (0, 1, 2) and 0.0 <= r[3] <= 1.0 for r in rows)
    timing = I.time_single_calls(path, arrays["pose"][:8], calls=20, warmup=2)
    assert timing["calls"] == 20 and timing["median_ms"] > 0 and timing["device"] == "cpu"

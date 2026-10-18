"""
dataset-fingerprint-chain (plan_dataset_fingerprint_chain.md §5).

  U  repo_path_cwd_independent       -- one resolver for loader + manifest
  U  manifest_records_crc_and_provenance
  N  training_refuses_missing_dataset -- no unbound run directory is ever created
  N  export_refuses_mismatch          -- THE M2 failure: trained on A, graded on B -> exit 4
  N  export_refuses_unbound_run       -- run with no dataset hash -> exit 4
  N  eval_refuses_missing / mismatched fingerprint -> exit 4
  G  forensic_flag_never_passes       -- --allow-unbound-forensics -> exit 6, never 0/1
  I  full_chain_on_real_datagen       -- datagen -> train -> export -> nosp_eval == MATCH
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

TESTS_DIR = Path(__file__).resolve().parent
TRAINING_DIR = TESTS_DIR.parent
REPO_ROOT = TRAINING_DIR.parent.parent
for _p in (str(TRAINING_DIR), str(REPO_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nosp_schema import (  # noqa: E402
    DATASET_RECORD_DTYPE,
    load_nosp_dataset,
    write_nosp_dataset,
)
from nosp_train.experiment import (  # noqa: E402
    ExperimentConfig,
    dataset_manifest,
    resolve_repo_path,
    sha256_file,
)

BIN = REPO_ROOT / "build" / "bin"


def _exe(name: str) -> Path | None:
    for cand in (BIN / f"{name}.exe", BIN / name):
        if cand.is_file():
            return cand
    return None


def _orbit_dataset(path: Path, n: int = 40, seed: int = 7) -> Path:
    """A schema-valid dataset with plausible orbit poses and finite costs."""
    rng = np.random.default_rng(seed)
    recs = np.zeros(n, dtype=DATASET_RECORD_DTYPE)
    golden = np.pi * (3.0 - np.sqrt(5.0))
    for i in range(n):
        y = 1.0 - 2.0 * (i + 0.5) / n
        r = np.sqrt(1.0 - y * y)
        recs["pose"]["posX"][i] = 5.0 * r * np.cos(golden * i)
        recs["pose"]["posY"][i] = 5.0 * y
        recs["pose"]["posZ"][i] = 5.0 * r * np.sin(golden * i)
    recs["pose"]["rotW"] = 1.0
    recs["pose"]["fov"] = 45.0
    recs["pose"]["viewpointId"] = np.arange(n, dtype=np.uint32)
    costs = rng.uniform(90.0, 110.0, size=(n, 153)).astype(np.float32)
    recs["costVector"] = costs
    best = costs.argmin(axis=1)
    recs["bestAxis"] = (best // 51).astype(np.uint32)
    recs["bestT"] = ((best % 51) / 50.0).astype(np.float32)
    recs["bestCost"] = costs.min(axis=1)
    recs["sahCost"] = 100.0
    recs["headroomPct"] = (100.0 - recs["bestCost"]) / 100.0 * 100.0
    path.parent.mkdir(parents=True, exist_ok=True)
    write_nosp_dataset(path, recs)
    return path


# --- U -------------------------------------------------------------------------

def test_repo_path_cwd_independent(tmp_path):
    rel = Path("build") / "_fingerprint_chain_test" / "fixture.nospds"
    target = REPO_ROOT / rel
    _orbit_dataset(target, n=12)
    old = os.getcwd()
    try:
        os.chdir(TRAINING_DIR)
        from_training = dataset_manifest(str(rel))
        os.chdir(REPO_ROOT)
        from_root = dataset_manifest(str(rel))
    finally:
        os.chdir(old)
        target.unlink(missing_ok=True)
        try:
            target.parent.rmdir()
        except OSError:
            pass
    assert from_training["exists"] is True  # the 2026-10-02 bug recorded False here
    assert from_root["exists"] is True
    assert from_training["sha256"] == from_root["sha256"]
    assert Path(from_training["resolved_path"]) == Path(from_root["resolved_path"])


def test_resolve_repo_path_absolute_untouched(tmp_path):
    p = tmp_path / "x.nospds"
    assert resolve_repo_path(p) == p


def test_manifest_records_crc_and_provenance(tmp_path):
    ds = _orbit_dataset(tmp_path / "d.nospds", n=8)
    header, _ = load_nosp_dataset(ds)
    info = dataset_manifest(ds)
    assert info["crc32"] == f"0x{header.payload_crc32:08X}"
    assert info["provenance"] == {"present": False}

    side = Path(str(ds) + ".provenance.json")
    side.write_text(json.dumps({"mesh_sha256": "m" * 64, "scene_geometry_sha256": "g" * 64,
                                "scene_source": "file", "triangle_count": 4968}),
                    encoding="utf-8")
    info2 = dataset_manifest(ds)
    assert info2["provenance"]["present"] is True
    assert info2["provenance"]["mesh_sha256"] == "m" * 64
    assert info2["provenance"]["sha256"] == sha256_file(side)


# --- N: training -----------------------------------------------------------------

def test_training_refuses_missing_dataset(tmp_path):
    from nosp_train import train as train_mod
    cfg = ExperimentConfig.from_dict({
        "name": "unbound",
        "data": {"dataset": str(tmp_path / "does_not_exist.nospds")},
        "optim": {"epochs": 1},
        "logging": {"out_dir": str(tmp_path / "runs")},
    })
    with pytest.raises(FileNotFoundError, match="refusing to train an unbound run"):
        train_mod.run(cfg, epoch_fn=lambda e, c: {}, payload_fn=lambda: {})
    runs = tmp_path / "runs"
    assert not runs.exists() or not any(runs.iterdir())


# --- N: export ---------------------------------------------------------------------

def _fake_run(tmp_path: Path, name: str, dataset_sha: str | None) -> Path:
    run = tmp_path / "runs" / name
    (run / "checkpoints").mkdir(parents=True)
    manifest = {"dataset": ({"exists": True, "sha256": dataset_sha} if dataset_sha
                            else {"exists": False})}
    (run / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return run


def _export(argv):
    pytest.importorskip("torch")
    import export_predictions
    return export_predictions.main(argv)


def test_export_refuses_mismatch(tmp_path):
    """The exact M2 failure: a checkpoint trained on dataset A graded on dataset B."""
    ds_b = _orbit_dataset(tmp_path / "b.nospds", n=40, seed=2)
    run = _fake_run(tmp_path, "trained_on_a", "a" * 64)
    out = tmp_path / "out"
    rc = _export(["--dataset", str(ds_b), "--run-interleaved", str(run),
                  "--run-cap", str(run), "--outdir", str(out)])
    assert rc == 4
    assert not out.exists() or not list(out.glob("*.csv"))


def test_export_refuses_unbound_run(tmp_path):
    ds = _orbit_dataset(tmp_path / "d.nospds", n=40)
    run = _fake_run(tmp_path, "unbound", None)
    rc = _export(["--dataset", str(ds), "--run-interleaved", str(run),
                  "--run-cap", str(run), "--outdir", str(tmp_path / "out")])
    assert rc == 4


# --- N/G: nosp_eval ----------------------------------------------------------------

def _weighted_run(tmp_path: Path, name: str, dataset_sha: str | None, seed: int) -> Path:
    """A fake run with a real best.npz: a freshly initialized Model 1 (seeded)."""
    torch = pytest.importorskip("torch")
    from nosp_train.experiment import CheckpointStore
    from nosp_train.model1 import model_from_config
    run = _fake_run(tmp_path, name, dataset_sha)
    torch.manual_seed(seed)
    model = model_from_config(ExperimentConfig.load_yaml(TRAINING_DIR / "configs" / "model1_generalizer.yaml"))
    CheckpointStore(run / "checkpoints").save("best", model.state_dict())
    return run


def _rows(csv_path: Path):
    rows = [line.split(",") for line in csv_path.read_text(encoding="utf-8").splitlines()
            if line and not line.startswith("#")]
    return (np.array([int(r[0]) for r in rows]), np.array([int(r[1]) for r in rows]),
            np.array([float(r[2]) for r in rows]))


def test_export_ensemble_averages_softmax_and_offset(tmp_path):
    """idea 24: K members -> axis = argmax(mean softmax), offset = mean offset."""
    pytest.importorskip("torch")
    import export_predictions as ep
    import dataset_preprocessor as dp
    from nosp_train.model1 import model_from_config
    ds = _orbit_dataset(tmp_path / "d.nospds", n=80)
    sha = sha256_file(ds)
    members = [_weighted_run(tmp_path, f"m{s}", sha, seed=s) for s in (1, 2, 3)]
    out = tmp_path / "ens"
    rc = _export(["--dataset", str(ds), "--run-interleaved", ",".join(map(str, members)),
                  "--run-cap", ",".join(map(str, members)), "--outdir", str(out)])
    assert rc == 0

    # Independent recomputation through the same preprocessing the exporter uses.
    cfg = ExperimentConfig.load_yaml(ep.DEFAULT_CONFIG)
    _header, records = dp.read_dataset(ds)
    stats = dp.compute_norm_stats(records, distance_multiplier=float(cfg.section("data")["distance_multiplier"]))
    poses = dp.normalize_poses(records, stats)
    test = np.asarray(dp.make_splits(records, strategy="interleaved", stats=stats,
                                     cap_threshold=float(cfg.section("split")["cap_threshold"])).test)
    model = model_from_config(cfg)
    probs, offs, single_axes = [], [], []
    for run in members:
        arrays, _meta = ep.load_best_state(run)
        ep.load_state_strict_compat(model, arrays, run)
        p, o = ep.run_probabilities(model, poses[test], 512)
        probs.append(p)
        offs.append(o)
        single_axes.append(p.argmax(axis=1))
    want_axis = np.mean(probs, axis=0).argmax(axis=1)
    want_off = np.mean(offs, axis=0)

    view_ids, axes, offsets = _rows(out / "m2_predictions_interleaved.csv")
    assert np.array_equal(view_ids, np.asarray(records["pose"]["viewpointId"])[test])
    assert np.array_equal(axes, want_axis)
    assert np.allclose(offsets, want_off, atol=1e-6)  # CSV keeps 6 decimals
    # Not vacuous: the members disagree somewhere, and the offsets differ.
    assert any(not np.array_equal(single_axes[0], a) for a in single_axes[1:]) or \
        not np.allclose(offs[0], offs[1], atol=1e-6)
    text = (out / "m2_predictions_interleaved.csv").read_text(encoding="utf-8")
    assert "ensemble_members=3" in text and "binding=MATCH" in text


def test_export_ensemble_refuses_one_unbound_member(tmp_path):
    ds = _orbit_dataset(tmp_path / "d.nospds", n=40)
    good = _weighted_run(tmp_path, "good", sha256_file(ds), seed=1)
    bad = _weighted_run(tmp_path, "bad", None, seed=2)
    out = tmp_path / "out"
    rc = _export(["--dataset", str(ds), "--run-interleaved", f"{good},{bad}",
                  "--run-cap", f"{good},{bad}", "--outdir", str(out)])
    assert rc == 4
    assert not out.exists() or not list(out.glob("*.csv"))


def _eval(dataset: Path, csv_text: str, tmp_path: Path, *extra: str):
    exe = _exe("nosp_eval")
    if exe is None:
        pytest.skip("nosp_eval not built (build/bin)")
    csv = tmp_path / "pred.csv"
    csv.write_text(csv_text, encoding="utf-8")
    report = tmp_path / "report.md"
    proc = subprocess.run([str(exe), "--dataset", str(dataset), "--predictions", str(csv),
                           "--out", str(report), *extra],
                          capture_output=True, text=True, timeout=120)
    return proc.returncode, (report.read_text(encoding="utf-8") if report.exists() else ""), proc


ROWS = "5,0,0.50\n15,1,0.30\n25,2,0.70\n35,0,0.20\n"


def test_eval_refuses_missing_fingerprint(tmp_path):
    ds = _orbit_dataset(tmp_path / "d.nospds")
    rc, report, _ = _eval(ds, "# legacy csv, no fingerprints\n" + ROWS, tmp_path)
    assert rc == 4
    assert "FINGERPRINT UNBOUND" in report


def test_eval_refuses_mismatched_fingerprint(tmp_path):
    ds = _orbit_dataset(tmp_path / "d.nospds")
    sha = sha256_file(ds)
    csv = f"# train_dataset_sha256={'a' * 64} eval_dataset_sha256={sha} binding=FORENSIC\n" + ROWS
    rc, report, _ = _eval(ds, csv, tmp_path)
    assert rc == 4
    assert "MISMATCH" in report


def test_eval_accepts_matching_fingerprint(tmp_path):
    ds = _orbit_dataset(tmp_path / "d.nospds")
    sha = sha256_file(ds)
    csv = f"# train_dataset_sha256={sha} eval_dataset_sha256={sha} binding=MATCH\n" + ROWS
    rc, report, proc = _eval(ds, csv, tmp_path)
    assert rc in (0, 1), proc.stderr  # a real gate verdict, whichever it is
    assert "**MATCH**" in report
    assert "FORENSIC" not in report
    # headroom-ceiling-precheck: eval_report_has_baseline_rows
    assert "## Baselines on the same views" in report
    for row in ("**model predictions**", "oracle (per-view best cell)",
                "best constant cell", "random finite cell", "| SAH | 1.00000"):
        assert row in report, row


def test_model_below_constant_is_flagged(tmp_path):
    """Predictions on the WORST finite cell of every view must read 'WORSE'."""
    ds = _orbit_dataset(tmp_path / "d.nospds")
    _, recs = load_nosp_dataset(ds)
    rows = []
    for vid in (5, 15, 25, 35):
        cv = np.asarray(recs["costVector"][vid], dtype=np.float64)
        worst = int(np.argmax(np.where(np.isfinite(cv), cv, -np.inf)))
        rows.append(f"{vid},{worst // 51},{(worst % 51) / 50.0:.2f}")
    sha = sha256_file(ds)
    csv = f"# train_dataset_sha256={sha} eval_dataset_sha256={sha} binding=MATCH\n" + "\n".join(rows) + "\n"
    rc, report, _ = _eval(ds, csv, tmp_path)
    assert rc in (0, 1)
    assert "**Model vs best constant cell:** WORSE" in report


def test_forensic_flag_never_passes(tmp_path):
    ds = _orbit_dataset(tmp_path / "d.nospds")
    rc, report, _ = _eval(ds, ROWS, tmp_path, "--allow-unbound-forensics")
    assert rc == 6
    assert "FORENSIC RUN - NOT A GATE RESULT" in report


# --- I: the whole chain on real collector output ---------------------------------------

def test_full_chain_on_real_datagen(tmp_path):
    torch = pytest.importorskip("torch")  # noqa: F841
    datagen, nosp_eval = _exe("nosp_datagen"), _exe("nosp_eval")
    if datagen is None or nosp_eval is None:
        pytest.skip("nosp_datagen / nosp_eval not built (build/bin)")

    ds = tmp_path / "bunny40.nospds"
    proc = subprocess.run([str(datagen), "--views", "40", "--rays", "16", "--threads", "0",
                           "--out", str(ds)], cwd=str(REPO_ROOT),
                          capture_output=True, text=True, timeout=900)
    assert proc.returncode == 0, proc.stderr

    from nosp_train import train as train_mod
    cfg = ExperimentConfig.load_yaml(TRAINING_DIR / "configs" / "model1_generalizer.yaml")
    cfg.raw["data"]["dataset"] = str(ds)
    cfg.raw["optim"]["epochs"] = 1
    cfg.raw["logging"]["out_dir"] = str(tmp_path / "runs")
    summary = train_mod.run(cfg)
    run_dir = Path(summary["run_dir"])
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["dataset"]["exists"] is True
    assert manifest["dataset"]["sha256"] == sha256_file(ds)
    assert manifest["dataset"]["provenance"]["present"] is True

    import export_predictions
    out = tmp_path / "pred"
    rc = export_predictions.main(["--dataset", str(ds), "--run-interleaved", str(run_dir),
                                  "--run-cap", str(run_dir), "--outdir", str(out)])
    assert rc == 0
    csv = out / "m2_predictions_interleaved.csv"
    assert "binding=MATCH" in csv.read_text(encoding="utf-8")

    report = tmp_path / "gate.md"
    proc = subprocess.run([str(nosp_eval), "--dataset", str(ds), "--predictions", str(csv),
                           "--out", str(report)], capture_output=True, text=True, timeout=120)
    assert proc.returncode in (0, 1), proc.stderr
    assert "**MATCH**" in report.read_text(encoding="utf-8")

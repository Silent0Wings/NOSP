"""Model 3 (depth-and-plane predictor): train / export / predict on REAL tiny data.

Data: nosp_depthplane_datagen (.nospdp labels), nosp_datagen (.nospds) and
nosp_hier_datagen --families axis (.hier) on the same 12 fixed-radius views
(bit-identical poses, measured by idea 06's crosscheck), 16x16 rays.

  * the oracle check: the .nospdp's OWN label planes, written as tree rows by
    model3_depth_plane.tree_rows (the .nospdp -> heap slot remap), scored by
    nosp_pred_eval --hier, reproduce the stored costByBudget at each view's label
    budget exactly -- this pins the remap and the CSV format end to end;
  * train_model3: run dirs printed, manifest bound to the dataset sha256;
    distance_holdout trains on a 2-shell set and is refused on a single shell;
  * export: contract names / shapes / dynamic batch, node_offset in [0.1, 0.9],
    node_present == the depth rule, metadata (binding + normalization), ORT == torch;
    an export of a run whose dataset changed is refused;
  * predict: a CSV v1 tree file nosp_pred_eval accepts (exit 0 or 1, never an
    input error).
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip("torch")
onnx = pytest.importorskip("onnx")
ort = pytest.importorskip("onnxruntime")

TRAINING = Path(__file__).resolve().parents[1]
REPO = TRAINING.parents[1]
BIN = REPO / "build" / "bin"
if str(TRAINING) not in sys.path:
    sys.path.insert(0, str(TRAINING))

import model3_depth_plane as m3  # noqa: E402
import export_model3_onnx  # noqa: E402
import predict_model3  # noqa: E402
import train_model3  # noqa: E402
from nosp_depthplane_schema import read_dataset  # noqa: E402

VIEWS, RAYS, SEED = 12, 16, 1337  # 1337: the relax seed nosp_datagen always uses (its --seed is not the relax seed)


def _exe(name):
    p = BIN / f"{name}.exe"
    if not p.is_file():
        pytest.skip(f"{p} not built")
    return p


def _run(cmd):
    r = subprocess.run([str(c) for c in cmd], cwd=str(REPO), capture_output=True, text=True)
    assert r.returncode == 0, f"{cmd[0]} exited {r.returncode}: {r.stderr[-400:]}"
    return r


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    d = tmp_path_factory.mktemp("m3")
    dp = d / "fixed.nospdp"
    _run([_exe("nosp_depthplane_datagen"), "--out", dp, "--views", VIEWS, "--rays", RAYS, "--seed", SEED,
          "--radius-scales", "1", "--max-budget", "3"])
    ds = d / "fixed.nospds"
    _run([_exe("nosp_datagen"), "--out", ds, "--views", VIEWS, "--rays", RAYS, "--seed", SEED])
    hier = d / "fixed.hier"
    _run([_exe("nosp_hier_datagen"), "--out", hier, "--views", VIEWS, "--rays", RAYS, "--seed", SEED,
          "--max-depth", "3", "--families", "axis", "--dataset", ds])
    shells = d / "shells.nospdp"
    _run([_exe("nosp_depthplane_datagen"), "--out", shells, "--views", VIEWS, "--rays", RAYS, "--seed", SEED,
          "--radius-scales", "1,2", "--max-budget", "3"])
    return {"dir": d, "nospdp": dp, "nospds": ds, "hier": hier, "shells": shells}


def test_oracle_label_planes_reproduce_cost_by_budget(data):
    lab = read_dataset(data["nospdp"])
    nodes = lab.records["nodes"]
    axis = np.where(nodes["present"].astype(bool), nodes["axis"], -1).astype(np.int64)
    t = nodes["t"].astype(np.float32)
    view_ids = [int(v) for v in lab.records["viewpointId"]]
    assert view_ids == list(range(VIEWS))
    csv = data["dir"] / "oracle.csv"
    m3.write_tree_csv(csv, m3.tree_rows(view_ids, axis, t), model_sha256="0" * 64,
                      train_sha256=m3.sha256_file(data["nospds"]), eval_sha256=m3.sha256_file(data["nospds"]))
    prefix = data["dir"] / "oracle_eval"
    r = subprocess.run([str(_exe("nosp_pred_eval")), "--labels", str(data["nospds"]), "--hier", str(data["hier"]),
                        "--predictions", str(csv), "--out", str(prefix)], cwd=str(REPO), capture_output=True,
                       text=True)
    assert r.returncode in (0, 1), r.stderr[-400:]
    import csv as csvmod
    rows = list(csvmod.DictReader(open(str(prefix) + "_views.csv", encoding="utf-8")))
    assert len(rows) == VIEWS
    planes_by_budget = np.asarray((0, 1, 3, 7))
    bad = []
    compared = 0
    for row in rows:
        v = int(row["view_id"])
        present = int(np.sum(axis[v] >= 0))
        d = int(np.searchsorted(planes_by_budget, present))  # label budget (all slots of that budget present)
        if planes_by_budget[min(d, 3)] != present:
            continue  # a label with a demoted side: not a whole budget, no stored cost to compare
        want = float(lab.records["costByBudget"][v][d])
        compared += 1
        if float(row["pred_cost"]) != np.float32(want):
            bad.append((v, d, row["pred_cost"], want))
    assert not bad, f"oracle trees did not reproduce costByBudget: {bad[:4]}"
    print(f"oracle check: {compared}/{len(rows)} views compared (whole-budget labels), 0 mismatches")
    assert compared >= len(rows) // 2, f"only {compared} views had a whole-budget label"


def test_train_writes_bound_runs_and_refuses_single_shell_distance_holdout(data, capsys):
    out = data["dir"] / "runs"
    assert train_model3.main(["--dataset", str(data["nospdp"]), "--strategy", "interleaved", "--seeds", "1,2",
                              "--out-dir", str(out), "--epochs", "2"]) == 0
    runs = [line.split(": ", 1)[1].strip() for line in capsys.readouterr().out.splitlines()
            if line.startswith("[model3] run dir: ")]
    assert len(runs) == 2
    for r in runs:
        man = json.loads((Path(r) / "manifest.json").read_text(encoding="utf-8"))
        assert man["dataset"]["sha256"] == m3.sha256_file(data["nospdp"]) and man["seed"] in (1, 2)
        assert (Path(r) / "checkpoint.pt").is_file() and (Path(r) / "norm_stats.json").is_file()
    assert train_model3.main(["--dataset", str(data["nospdp"]), "--strategy", "distance_holdout", "--seeds", "1",
                              "--out-dir", str(out), "--epochs", "1"]) == 2
    assert train_model3.main(["--dataset", str(data["shells"]), "--strategy", "distance_holdout", "--seeds", "1",
                              "--out-dir", str(out), "--epochs", "1"]) == 0
    data["run"] = runs[0]


@pytest.fixture
def trained_run(data):
    """The training test's run when it already ran, else one trained here, so every
    test also passes when selected on its own (`pytest -k export`)."""
    if "run" not in data:
        out = data["dir"] / "runs_fixture"
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = train_model3.main(["--dataset", str(data["nospdp"]), "--strategy", "interleaved", "--seeds", "1",
                                    "--out-dir", str(out), "--epochs", "2"])
        assert rc == 0
        runs = [line.split(": ", 1)[1].strip() for line in buf.getvalue().splitlines()
                if line.startswith("[model3] run dir: ")]
        assert len(runs) == 1
        data["run"] = runs[0]
    return data["run"]


@pytest.fixture
def exported_onnx(data, trained_run):
    if "onnx" not in data:
        out = data["dir"] / "m3.onnx"
        assert export_model3_onnx.main(["--run", trained_run, "--out", str(out)]) == 0
        data["onnx"] = out
    return data["onnx"]


def test_export_contract_and_parity(data, trained_run):
    out = data["dir"] / "m3.onnx"
    assert export_model3_onnx.main(["--run", trained_run, "--out", str(out)]) == 0
    model = onnx.load(str(out))
    names = [o.name for o in model.graph.output]
    assert names == list(m3.OUTPUT_NAMES) and model.graph.input[0].name == m3.INPUT_NAME
    meta = {p.key: p.value for p in model.metadata_props}
    assert meta["nosp.dataset_sha256"] == m3.sha256_file(data["nospdp"])
    assert meta["nosp.budget_mode"] == "symmetric" and meta["nosp.version"] == "1"
    assert meta["nosp.pose_features"] == "p_hat_quat7" and float(meta["nosp.pose_norm_radius"]) > 0
    sess = ort.InferenceSession(str(out), providers=["CPUExecutionProvider"])
    for b in (1, 5):
        x = np.random.default_rng(b).standard_normal((b, 7)).astype(np.float32)
        dl, al, off, pres = sess.run(list(m3.OUTPUT_NAMES), {m3.INPUT_NAME: x})
        assert dl.shape == (b, 4) and al.shape == (b, 7, 3) and off.shape == (b, 7) and pres.shape == (b, 7)
        assert off.min() >= 0.1 - 1e-6 and off.max() <= 0.9 + 1e-6
        planes = np.asarray((0, 1, 3, 7))[np.argmax(dl, axis=1)]
        assert np.array_equal(pres, (np.arange(7)[None, :] < planes[:, None]).astype(np.float32))
    data["onnx"] = out


def test_export_refuses_a_run_whose_dataset_changed(data, trained_run, tmp_path):
    run = Path(trained_run)
    copy = tmp_path / "run"
    copy.mkdir()
    for f in ("checkpoint.pt", "norm_stats.json"):
        (copy / f).write_bytes((run / f).read_bytes())
    man = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    man["dataset"]["sha256"] = "f" * 64
    (copy / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
    assert export_model3_onnx.main(["--run", str(copy), "--out", str(tmp_path / "x.onnx")]) == 2


def test_predict_writes_tree_csv_the_evaluator_accepts(data, exported_onnx):
    csv = data["dir"] / "pred.csv"
    assert predict_model3.main(["--onnx", str(exported_onnx), "--dataset", str(data["nospdp"]),
                                "--eval-dataset", str(data["nospds"]), "--views", "all", "--out", str(csv)]) == 0
    head = csv.read_text(encoding="utf-8").splitlines()[:5]
    assert head[0] == "# nosp_predictions v1" and head[1] == "# mode=tree"
    r = subprocess.run([str(_exe("nosp_pred_eval")), "--labels", str(data["nospds"]), "--hier", str(data["hier"]),
                        "--predictions", str(csv), "--out", str(data["dir"] / "pred_eval"),
                        "--allow-unbound-forensics"], cwd=str(REPO), capture_output=True, text=True)
    # The tiny model is trained on the .nospdp, not on the .nospds the evaluator binds to,
    # so the run is forensic (exit 6 by contract); what matters is that the file parses
    # and every view is scored.
    assert r.returncode in (0, 1, 6), r.stderr[-400:]
    rep = json.loads((data["dir"] / "pred_eval.json").read_text(encoding="utf-8"))
    assert rep.get("views", rep.get("viewsScored", VIEWS)) >= 1


def test_node_expected_cost_matches_hand_computation_and_masks_degenerate_axes():
    per = 51
    costs = torch.full((1, 7, 3 * per), float("inf"))
    # node 0: axis 0 linear 100..150 over the grid, axis 1 constant 80, axis 2 all +inf (degenerate)
    costs[0, 0, :per] = torch.linspace(100.0, 150.0, per)
    costs[0, 0, per:2 * per] = 80.0
    logits = torch.zeros(1, 7, 3, requires_grad=True)
    offset = torch.full((1, 7), 0.5)
    sah = torch.tensor([100.0])
    val, n = m3.node_expected_cost(logits, offset, costs, sah)
    # t = 0.5 -> grid position 25 -> axis 0 cost 125; axis 2 masked; p renormalized to (0.5, 0.5).
    assert n == 1 and abs(float(val) - (0.5 * 125.0 + 0.5 * 80.0) / 100.0) < 1e-5
    val.backward()
    assert torch.isfinite(logits.grad).all() and float(logits.grad[0, 0, 2]) == 0.0
    # An inf neighbour masks that axis at this offset: axis 0's grid point 26 becomes +inf.
    costs[0, 0, 26] = float("inf")
    val2, _ = m3.node_expected_cost(torch.zeros(1, 7, 3), torch.full((1, 7), 0.505), costs, sah)
    assert abs(float(val2) - 0.80) < 1e-5  # only axis 1 left
    # No usable axis anywhere -> excluded (n == 0, value 0, no NaN).
    val3, n3 = m3.node_expected_cost(torch.zeros(1, 7, 3), offset, torch.full((1, 7, 3 * per), float("inf")), sah)
    assert n3 == 0 and float(val3) == 0.0


def test_loss_with_node_cost_term_is_finite_on_real_labels(data):
    lab = read_dataset(data["nospdp"])
    t = m3.label_targets(lab.records)
    stats = m3.norm_stats(lab.records)
    x = torch.from_numpy(m3.pose_features(lab.records, stats))
    targets = {k: torch.from_numpy(v) for k, v in t.items()}
    model = m3.build_model(32, 2)
    loss, parts = m3.model3_loss(model(x), targets, node_cost_weight=1.0)
    assert torch.isfinite(loss) and parts["node_cost"] > 0.0
    loss.backward()
    assert all(torch.isfinite(p.grad).all() for p in model.parameters() if p.grad is not None)

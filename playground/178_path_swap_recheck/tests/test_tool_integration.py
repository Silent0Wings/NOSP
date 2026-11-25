"""Idea 178: the measuring tool against real files of the swap scheduler, on a 320-triangle sphere (a few seconds).

Correctness only: the files have the right shape, the label tool accepts the load times this tool writes, the
re-solved oracle equals the stored one, and the pooled gain from the dump is the tool's own gate1 number. Nothing
here is a measurement: 2 repeats, no quiet machine, numbers thrown away. Skipped when the tools are not built.
"""
import json
import math
import subprocess

import pytest

import conftest  # noqa: F401
from conftest import BIN
import recheck_math as rm

SWAP = BIN / "nosp_swap_scheduler.exe"
COST = BIN / "nosp_x178_swap_cost.exe"
pytestmark = pytest.mark.skipif(not (SWAP.is_file() and COST.is_file()), reason="the tools are not built")

FRAMES, SEGMENTS, K, HELDOUT = 48, 8, 3, 3


def icosphere_obj(path, levels=2):
    t = (1.0 + math.sqrt(5.0)) / 2.0
    verts = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
             (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    faces = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6),
             (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10),
             (8, 6, 7), (9, 8, 1)]

    def unit(v):
        n = math.sqrt(sum(x * x for x in v))
        return tuple(x / n for x in v)

    verts = [unit(v) for v in verts]
    for _ in range(levels):
        cache, out = {}, []

        def mid(a, b):
            key = (min(a, b), max(a, b))
            if key not in cache:
                verts.append(unit(tuple((verts[a][i] + verts[b][i]) / 2.0 for i in range(3))))
                cache[key] = len(verts) - 1
            return cache[key]

        for a, b, c in faces:
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            out += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        faces = out
    lines = [f"v {x:.9g} {y * 0.6:.9g} {z * 1.4:.9g}" for x, y, z in verts]      # an ellipsoid: views differ
    lines += [f"f {a + 1} {b + 1} {c + 1}" for a, b, c in faces]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(faces)


def run(*cmd, ok=(0,)):
    proc = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, timeout=120)
    assert proc.returncode in ok, f"{cmd}\n{proc.stdout}\n{proc.stderr}"
    return proc


@pytest.fixture(scope="module")
def cell(tmp_path_factory):
    root = tmp_path_factory.mktemp("x178")
    obj = root / "sphere.obj"
    assert icosphere_obj(obj) == 320
    poses = root / "great_circle.csv"
    run(SWAP, "write-path", "--kind", "great_circle", "--mesh", obj, "--frames", FRAMES, "--out", poses)
    build = root / "build"
    run(SWAP, "build", "--poses", poses, "--mesh", obj, "--out", build, "--segments", SEGMENTS, "--rays", 16,
        "--k", K, "--threads", 2)
    measure = root / "measure"
    run(COST, "measure", "--bucket", build / "bucket.nospswb", "--out", measure, "--reps", 2, "--ray-work", 1,
        "--gpu", 1, "--poses", poses, "--mesh", obj, "--allow-battery")
    return {"root": root, "obj": obj, "poses": poses, "bucket": build / "bucket.nospswb", "measure": measure,
            "provenance": json.loads((build / "provenance.json").read_text(encoding="utf-8"))}


def test_measure_writes_every_file_with_the_expected_shape(cell):
    m = cell["measure"]
    doc = json.loads((m / "measure.json").read_text(encoding="utf-8"))
    assert doc["K"] == K and doc["N"] == SEGMENTS and doc["reps"] == 2 and doc["frames"] == FRAMES
    assert doc["ray_work_measured"] is True and doc["gpu_measured"] is True and doc["gl_renderer"]
    assert doc["rays_per_frame"] == 16 * 16 and doc["threads"] == 1

    work = rm.read_csv(m / "ray_work.csv")
    assert len(work) == (K + 1) * SEGMENTS
    assert sum(int(r["frames"]) for r in work if r["tree"] == "0") == FRAMES
    assert [r["role"] for r in work if r["segment"] == "0"] == ["schedulable"] * K + ["whole_path"]
    assert all(float(r["cost_units"]) > 0 and float(r["median_ms"]) > 0 for r in work)
    assert len(rm.read_csv(m / "ray_work_reps.csv")) == (K + 1) * 2

    swap = rm.read_csv(m / "swap_cost.csv")
    assert [int(r["bytes"]) for r in swap] == [int(e["bytes"]) for e in cell["provenance"]["entries"]]
    for r in swap:
        assert int(r["bytes"]) == 24 + 32 * int(r["nodes"]) + 4 * int(r["prims"])     # the serialized tree's size
        assert float(r["warm_median_ms"]) > 0 and float(r["gpu_upload_median_ms"]) > 0
        if doc["cold_available"]:
            assert float(r["cold_median_ms"]) > 0


def test_the_cost_units_are_the_bucket_builders_own(cell):
    """Per tree, the summed cost units over the path equal what the scheduler stores for the nominal run."""
    work = rm.read_csv(cell["measure"] / "ray_work.csv")
    label = cell["root"] / "label_for_costs"
    run(SWAP, "label", "--bucket", cell["bucket"], "--poses", cell["poses"], "--mesh", cell["obj"], "--out", label,
        "--runs", 0, "--val", 0, "--heldout", 1, "--lambda", 0, "--load-ms", cell["measure"] / "load_times_warm.csv")
    dump = cell["root"] / "costs.csv"
    run(COST, "dump", "--dataset", label / "schedule_lambda0.nospsws", "--out", dump)
    nominal = [r for r in rm.read_csv(dump) if r["regime"] == "R1NominalTrain"]
    assert len(nominal) == 1
    whole = sum(float(r["cost_units"]) for r in work if r["role"] == "whole_path")
    assert whole == pytest.approx(float(nominal[0]["whole_path_J"]), rel=1e-12)
    best = min(sum(float(r["cost_units"]) for r in work if r["tree"] == str(j)) for j in range(K))
    assert best == pytest.approx(float(nominal[0]["best_single_J"]), rel=1e-12)


@pytest.mark.parametrize("column", ["warm", "cold", "warm_gpu"])
def test_the_label_tool_accepts_the_load_times_and_the_dump_matches_gate1(cell, column):
    loads = cell["measure"] / f"load_times_{column}.csv"
    if not loads.is_file():
        pytest.skip(f"{column} loads were not measurable on this drive")
    assert len(rm.load_medians(rm.read_csv(loads))) == K + 1
    out = cell["root"] / f"label_{column}"
    datasets = []
    for lam in ("0", "0.5"):
        folder = out / f"lam{lam}"
        run(SWAP, "label", "--bucket", cell["bucket"], "--poses", cell["poses"], "--mesh", cell["obj"], "--out", folder,
            "--runs", 0, "--val", 0, "--heldout", HELDOUT, "--lambda", lam, "--store", "disk", "--load-ms", loads)
        summary = json.loads((folder / "label_summary.json").read_text(encoding="utf-8"))
        assert summary["load_timing"] == "pinned" and summary["built_runs"]["R2Test"] == HELDOUT
        assert summary["lambda_unit_cost_per_ms"] > 0
        found = sorted(folder.glob("schedule_lambda*.nospsws"))
        assert len(found) == 1
        datasets.append(found[0])
    run(SWAP, "gate1", "--dataset", *datasets, "--out", out, ok=(0, 4))
    gate1 = json.loads((out / "gate1.json").read_text(encoding="utf-8"))
    dump = out / "runs.csv"
    run(COST, "dump", "--dataset", *datasets, "--out", dump)          # refuses if a re-solved cost differs
    rows = rm.read_csv(dump)
    assert len(rows) == 2 * (2 + HELDOUT)                              # nominal + half-frame + held-out, per dataset
    for c in gate1["cells"]:
        if c["regime"] != "R2Test":
            continue
        runs = rm.held_out(rows, c["dataset"].replace("\\", "/").split("/")[-1])
        assert len(runs) == HELDOUT == c["runs"]
        assert rm.pooled_gain_pct(runs, "whole") == pytest.approx(100.0 * c["gain_vs_whole_path"], abs=1e-9)
        assert rm.pooled_gain_pct(runs, "best_single") == pytest.approx(100.0 * c["gain_vs_best_single"], abs=1e-9)
        for r in runs:
            assert r["lambda"] == pytest.approx(c["lambda"])
            assert r["ray"] == pytest.approx(r["oracle"] - r["lambda"] * r["swap_ms"])
            assert sum(r[f"to_{j}"] for j in range(rm.MAX_TREES)) == r["swaps"]
    free, priced = (rm.held_out(rows, d.name) for d in datasets)
    assert sum(r["oracle"] for r in priced) >= sum(r["oracle"] for r in free) - 1e-9    # a price never helps
    row = rm.cell_row("sphere", free_runs=free, measured_runs=priced, cost_units_per_ms=priced[0]["lambda"] or 1.0,
                      resamples=200, seed=178)
    assert row["measured_gain_vs_whole_pct"] <= row["free_gain_vs_whole_pct"] + 1e-9


def test_the_fit_and_the_spread_read_the_tools_files(cell):
    fit = rm.fit_ms_per_cost_unit(rm.read_csv(cell["measure"] / "ray_work.csv"))
    assert fit["cost_units_per_ms"] > 0 and fit["rows"] == (K + 1) * SEGMENTS
    assert rm.repeat_spread_pct(rm.read_csv(cell["measure"] / "ray_work_reps.csv")) >= 0.0
    assert rm.traced_free_swap_bound_pct(rm.read_csv(cell["measure"] / "ray_work.csv")) <= 100.0


def test_loads_only_needs_no_mesh_and_no_poses(cell):
    out = cell["root"] / "loads_only"
    run(COST, "measure", "--bucket", cell["bucket"], "--out", out, "--reps", 1, "--ray-work", 0, "--gpu", 0,
        "--allow-battery")
    assert (out / "load_times_warm.csv").is_file() and not (out / "ray_work.csv").exists()
    assert not (out / "load_times_warm_gpu.csv").exists()
    assert json.loads((out / "measure.json").read_text(encoding="utf-8"))["gpu_measured"] is False


def test_bad_input_is_refused_with_the_documented_exit_codes(cell, tmp_path):
    assert run(COST, ok=(2,)).returncode == 2
    assert run(COST, "measure", "--bucket", cell["bucket"], ok=(2,)).returncode == 2            # no --out
    assert run(COST, "measure", "--bucket", tmp_path / "none.nospswb", "--out", tmp_path, "--ray-work", 0,
               "--gpu", 0, "--allow-battery", ok=(2,)).returncode == 2
    assert run(COST, "measure", "--bucket", cell["bucket"], "--out", tmp_path, "--ray-work", 1, "--gpu", 0,
               "--allow-battery", ok=(2,)).returncode == 2                                        # ray work needs --poses
    other = tmp_path / "other.csv"                                                                # a different path
    run(SWAP, "write-path", "--kind", "helix", "--mesh", cell["obj"], "--frames", FRAMES, "--out", other)
    refused = run(COST, "measure", "--bucket", cell["bucket"], "--out", tmp_path, "--ray-work", 1, "--gpu", 0,
                  "--poses", other, "--mesh", cell["obj"], "--allow-battery", ok=(2,))
    assert "bucket refused" in refused.stderr
    assert run(COST, "dump", "--dataset", tmp_path / "none.nospsws", "--out", tmp_path / "x.csv", ok=(3,)).returncode == 3

"""
Produce a genuinely BOUND training run for tests (audit_20261006-182259, B4).

    python tools/training/make_bound_run_fixture.py --datagen build/bin/nosp_datagen.exe \
        --out build/fixtures/e09

Steps, all real code paths, nothing fabricated:
  1. `nosp_datagen` collects a small dataset on the canonical bunny
     (`<out>/bunny_fixture.nospds` + provenance sidecar);
  2. `nosp_train.train.run` trains Model 1 on it for a few epochs; the run's
     manifest.json records the dataset sha256 (dataset-fingerprint-chain);
  3. the produced run directory is moved to the fixed path `<out>/bound_run`, so
     a CTest can pass it to `nosp_ex_training_replay --run-dir`;
  4. `export_predictions.py` runs the run's best checkpoint on the held-out
     views of the split the run TRAINED with (config split.strategy) and the
     resulting `m2_predictions_<strategy>.csv` is placed inside the run
     directory (binding=MATCH: the same dataset hash), so E09's held-out radar
     has real predictions vs labels. The other split's CSV is discarded: its
     "test" views were training views for this run.

Exit codes: 0 ok, 2 datagen failed, 3 training failed / run not bound,
4 prediction export failed.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
for p in (str(HERE), str(REPO)):
    if p not in sys.path:
        sys.path.insert(0, p)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--datagen", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    # 400 views -> 40 interleaved held-out views on the radar; 12 epochs -> a
    # curve with a visible shape (was 40 / 3: a 3-point curve, no radar).
    ap.add_argument("--views", type=int, default=400)
    ap.add_argument("--epochs", type=int, default=12)
    args = ap.parse_args(argv)

    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    dataset = out / "bunny_fixture.nospds"
    proc = subprocess.run([str(args.datagen.resolve()), "--views", str(args.views), "--rays", "16",
                           "--threads", "0", "--out", str(dataset)],
                          cwd=str(REPO), capture_output=True, text=True)
    if proc.returncode != 0:
        print(proc.stderr, file=sys.stderr)
        print("make_bound_run_fixture: nosp_datagen failed", file=sys.stderr)
        return 2

    from nosp_train import train as train_mod
    from nosp_train.experiment import ExperimentConfig, sha256_file

    cfg = ExperimentConfig.load_yaml(HERE / "configs" / "model1_generalizer.yaml")
    cfg.raw["data"]["dataset"] = str(dataset)
    cfg.raw["optim"]["epochs"] = int(args.epochs)
    cfg.raw["logging"]["out_dir"] = str(out / "runs")
    try:
        summary = train_mod.run(cfg)
    except Exception as exc:  # noqa: BLE001 - report and fail loudly
        print(f"make_bound_run_fixture: training failed: {exc}", file=sys.stderr)
        return 3

    run_dir = Path(summary["run_dir"])
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("dataset", {}).get("sha256") != sha256_file(dataset):
        print("make_bound_run_fixture: the run's manifest does not record the dataset hash",
              file=sys.stderr)
        return 3

    bound = out / "bound_run"
    if bound.exists():
        shutil.rmtree(bound)
    shutil.move(str(run_dir), str(bound))
    print(f"bound run: {bound}")

    # 4. Held-out predictions for the split this run trained with.
    import export_predictions
    strategy = str(cfg.raw["split"]["strategy"])
    staging = out / "predictions_staging"
    if staging.exists():
        shutil.rmtree(staging)
    rc = export_predictions.main(["--dataset", str(dataset), "--run-interleaved", str(bound),
                                  "--run-cap", str(bound), "--outdir", str(staging),
                                  "--config", str(HERE / "configs" / "model1_generalizer.yaml")])
    produced = staging / f"m2_predictions_{strategy}.csv"
    if rc != 0 or not produced.is_file():
        print(f"make_bound_run_fixture: export_predictions failed (exit {rc})", file=sys.stderr)
        return 4
    shutil.move(str(produced), str(bound / produced.name))
    shutil.rmtree(staging)
    print(f"held-out predictions: {bound / produced.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

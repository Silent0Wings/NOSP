"""
Produce a genuinely BOUND training run for tests (audit_20261006-182259, B4).

    python tools/training/make_bound_run_fixture.py --datagen build/bin/nosp_datagen.exe \
        --out build/fixtures/e09

Reproduce a bound run from an EXISTING dataset, collecting nothing. The recorded
settings of the E09 demo run `model1_generalizer_20261018-004539` are 24 epochs on
m1_dataset_5000 (473/500 held-out correct); its original script is not in the repo:

    python tools/training/make_bound_run_fixture.py --dataset .ignore/benchmark_results/m1_dataset_5000.nospds \
        --no-datagen --epochs 24 --out build/fixtures/e09_demo

Steps, all real code paths, nothing fabricated:
  1. `nosp_datagen` collects a small dataset on the canonical bunny
     (`<out>/bunny_fixture.nospds` + provenance sidecar), 400 views at
     `--rays 64` by default. With `--no-datagen` this step is skipped and
     `--dataset` is trained on instead. Why 64 and not 16 (measured
     2026-10-28): at 16 rays the labels are noisy: tie-aware held-out
     accuracy 71 % at rays 16 vs 97 % at rays 64 on 2000 views; at 400 views
     exact accuracy 0.45 -> 0.575. Rays 64 costs only ~3 s more datagen at
     400 views. `--rays 16` restores the old fixture behaviour;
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

Exit codes: 0 ok, 2 bad arguments / datagen failed, 3 training failed / run not
bound, 4 prediction export failed.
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
    ap.add_argument("--datagen", type=Path,
                    help="nosp_datagen executable (required unless --no-datagen)")
    ap.add_argument("--no-datagen", action="store_true",
                    help="train on --dataset instead of collecting a new one")
    ap.add_argument("--dataset", type=Path,
                    help="existing .nospds to train on (requires --no-datagen)")
    ap.add_argument("--out", required=True, type=Path)
    # 400 views -> 40 interleaved held-out views on the radar; 12 epochs -> a
    # curve with a visible shape (was 40 / 3: a 3-point curve, no radar).
    # 64 rays, not 16: 16-ray labels were noisy (measured 2026-10-28, see the
    # module docstring). --views, --rays and the 12-epoch default apply only
    # to the datagen step.
    ap.add_argument("--views", type=int, default=400)
    ap.add_argument("--rays", type=int, default=64,
                    help="datagen rays per pixel (default 64; 16 = old fixture behaviour, noisy labels)")
    ap.add_argument("--epochs", type=int, default=None,
                    help="training epochs (datagen default 12; --no-datagen default: config optim.epochs)")
    args = ap.parse_args(argv)

    if args.no_datagen and args.dataset is None:
        ap.error("--no-datagen needs --dataset PATH")
    if args.dataset is not None and not args.no_datagen:
        ap.error("--dataset is only used with --no-datagen")
    if not args.no_datagen and args.datagen is None:
        ap.error("--datagen is required unless --no-datagen is given")

    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if args.no_datagen:
        dataset = args.dataset.resolve()
        if not dataset.is_file():
            print(f"make_bound_run_fixture: dataset not found: {dataset}", file=sys.stderr)
            return 2
    else:
        dataset = out / "bunny_fixture.nospds"
        proc = subprocess.run([str(args.datagen.resolve()), "--views", str(args.views), "--rays", str(args.rays),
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
    # Datagen mode keeps the 12-epoch fixture default; --no-datagen keeps the
    # config's optim.epochs (early-stopped) unless --epochs is given.
    epochs = args.epochs if args.epochs is not None else (None if args.no_datagen else 12)
    if epochs is not None:
        cfg.raw["optim"]["epochs"] = int(epochs)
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

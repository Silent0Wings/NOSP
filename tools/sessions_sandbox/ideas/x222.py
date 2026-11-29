"""Idea 222 on the user's statue: the small sine field (2 x 32) that the app's feature 222 reads.

Mirrors winning_ideas/222_sine_field_small_file/ (the 5448-byte file of idea 218's export, 2 x 32) and idea 218's small set
(playground/218_sine_field_timed/configs/timed.json, small_network): the three candidates (w0, lr), the epoch and patience
limits, the batch and chunk sizes and kappa. The training is idea 204's own function, called by path (sine_core.train_sine,
never copied or edited); the file is written with idea 218's own packing (export_sine.write_model, called by path).
Nothing is timed here: the file is the answer the app's feature 222 loads.

Stages (each has a time estimate in estimate.py and a time limit of twice that; the in-process stages are watched):
    rig     winner 183's rig stage (the field's frame, the training and held-out views), called as idea 183 does
    labels  winner 183's labels stage (exact per-unit pixel counts, the tool called by path)
    train   the 2 x 32 network on CUDA: the three candidates on seed 1337, the lowest best validation loss kept (idea 218's
            selection); the hide threshold set with idea 179's rule on the validation views
    check   the written file is read back and scored on the GPU; its scores are compared with the numpy forward pass of the
            same file (the largest difference at most 0.001, idea 218's parity tolerance)

Layout (the session folder, <m> = the mesh name; the model name is idea 218's export name, so the app reads it the same way):
    01_rig/<m>/rig.json, 05_views/<m>/train.csv, 05_views/<m>/held.csv   as idea 183
    08_export_small/models/<m>_seed1337.sine.x218    the model file (5448 bytes for 2 x 32): the file the app's feature 222 loads
    06_train/<m>/seed1337/train.json                  candidates, selection, threshold, epochs
    07_check/<m>/sine_check.txt                        the read-back check line

Training runs on the GPU only: field_train_gpu.resolve_cuda raises without CUDA, and the runner's own device check comes first.
Quick settings (--quick): 256 training views (idea 183's quick views) and 20 epochs at most: wiring only.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from . import x183 as X183
from .common import REPO, Stage, StageFailed, add_paths, mesh_name_of

SINE_DIR = REPO / "playground" / "204_sine_field_curved_occlusion" / "scripts"
EXPORT_DIR = REPO / "playground" / "218_sine_field_timed" / "scripts"
SEED = 1337
HIDDEN = (32, 32)
CANDIDATES = ((10.0, 3.0e-4), (30.0, 3.0e-4), (30.0, 1.0e-4))   # idea 218's small set: w0 10 at lr 3e-4; w0 30 at lr 3e-4 and 1e-4
MAX_EPOCHS, PATIENCE = 400, 20                                   # idea 218's small set
QUICK_MAX_EPOCHS, QUICK_PATIENCE = 20, 5
BATCH_VIEWS, CHUNK_VIEWS = 64, 32                                # idea 218's small set
KAPPA = 1.0                                                      # idea 218's small set
PARITY_MAX_ABS = 0.001                                           # idea 218's parity tolerance (the tool's FP32)
PARITY_VIEWS = 4


def settings(idea: str, quick: bool, seeds: Optional[Sequence[int]]) -> Dict[str, Any]:
    """Winner 183's field settings (the views, the frame) with idea 218's small network on top."""
    s = X183.settings(idea, quick, seeds)
    max_epochs, patience = (QUICK_MAX_EPOCHS, QUICK_PATIENCE) if quick else (MAX_EPOCHS, PATIENCE)
    s.update({"model": "sine field, 2 x 32 (idea 218's small set; three candidates on seed 1337)",
              "hidden": list(HIDDEN), "candidates": [{"w0": w, "lr": lr} for w, lr in CANDIDATES],
              "seeds": [SEED], "max_epochs": max_epochs, "patience": patience, "batch_views": BATCH_VIEWS,
              "chunk_views": CHUNK_VIEWS, "kappa": KAPPA, "parity_max_abs": PARITY_MAX_ABS,
              "base_idea": "218",
              "network_source": "playground/204_sine_field_curved_occlusion/scripts/sine_core.py (train_sine, by path)",
              "export_source": "playground/218_sine_field_timed/scripts/export_sine.py (write_model, unpack_model, forward, by path)"})
    return s


def expected_files(idea: str, sess) -> List[str]:
    """The files the app reads from this session (the runner lists the ones that exist in session.json)."""
    m = mesh_name_of(sess.mesh_src)
    return [f"01_rig/{m}/rig.json", f"05_views/{m}/train.csv", f"05_views/{m}/held.csv",
            f"08_export_small/models/{m}_seed{SEED}.sine.x218", f"06_train/{m}/seed{SEED}/train.json",
            f"07_check/{m}/sine_check.txt"]


def _model_path(sess, m: str):
    return sess.out / "08_export_small" / "models" / f"{m}_seed{SEED}.sine.x218"


def _load(sess, m: str) -> Tuple[Any, Dict[str, Any], np.ndarray, float, Any, np.ndarray, np.ndarray, np.ndarray,
                                 np.ndarray, np.ndarray]:
    """Winner 183's field code (read only) and the session's views and labels of this statue."""
    FC = X183._field()
    rig = X183._read_rig(sess)
    centre, unit = np.asarray(rig["rig_centre"], np.float64), float(rig["unit_radius"])
    eyes = FC.read_views_csv(sess.out / "05_views" / m / "train.csv")
    train = FC.read_labels(sess.out / "04_labels" / m / "train", eyes)
    xn = FC.normalized_points(train.points, centre, unit)
    omega, rho = FC.view_terms(train.eyes, centre, unit)
    anchors, val = FC.split_anchor_validation(len(train.eyes), int(sess.settings["validation_views"]), SEED)
    return FC, rig, centre, unit, train, xn, omega, rho, anchors, val


def _train(sess) -> None:
    """The 2 x 32 network: three candidates, the best validation loss kept, the threshold, the file."""
    m = mesh_name_of(sess.mesh_src)
    FC, rig, centre, unit, train, xn, omega, rho, anchors, val = _load(sess, m)
    add_paths(SINE_DIR, EXPORT_DIR)
    import sine_core as SC  # type: ignore  (idea 204, read only: hidden_targets, train_sine, score_cuda)
    import export_sine as ES  # type: ignore  (idea 218, read only: write_model, HEADER_BYTES, floats_for)
    import field_train_gpu as TG  # type: ignore  (idea 179, read only: resolve_cuda is CUDA or an error)
    dev = TG.resolve_cuda()   # CUDA or an error: the network never trains on the CPU (owner rule)
    y, c, _ = SC.hidden_targets(train.pixels[anchors], train.flags[anchors], KAPPA)
    yv, cv, _ = SC.hidden_targets(train.pixels[val], train.flags[val], KAPPA)
    tr = (omega[anchors], rho[anchors], y, c)
    va = (omega[val], rho[val], yv, cv)
    max_epochs, patience = int(sess.settings["max_epochs"]), int(sess.settings["patience"])
    runs: Dict[str, Tuple[Any, Any, Dict[str, Any]]] = {}
    for i, (w0, lr) in enumerate(CANDIDATES):
        key = f"w0_{w0:g}_lr_{lr:g}"
        sess.set_fraction(i / len(CANDIDATES))
        sess.log(f"candidate {key}: at most {max_epochs} epochs, patience {patience}")
        layers, planar, meta = SC.train_sine(xn, *tr, *va, hidden=HIDDEN, w0=w0, seed=SEED, lr=lr, max_epochs=max_epochs,
                                             patience=patience, batch_views=BATCH_VIEWS, device_info=dev,
                                             tag=f"[sine] {key}", log=sess.log, chunk_views=CHUNK_VIEWS)
        runs[key] = (layers, planar, meta)
        sess.log(f"candidate {key}: stopped by {meta['stopped_by']} after {meta['epochs_run']} epochs, best validation "
                 f"loss {meta['best_val_loss']:.6f}, {meta['seconds']:.1f} s")
    win = min(runs, key=lambda k: (runs[k][2]["best_val_loss"], k))
    layers, planar, meta = runs[win]
    w0 = float(meta["w0"])
    f_val = SC.score_cuda(layers, planar, xn, omega[val], rho[val], w0, dev).astype(np.float64)
    tau, tau_stats = FC.select_tau(list(f_val), [train.pixels[v].astype(np.float64) for v in val],
                                   float(sess.settings["budget_B"]), float(sess.settings["p95_cap"]),
                                   float(sess.settings["p99_cap"]))
    rho_a = rho[anchors]
    path = ES.write_model(_model_path(sess, m), layers, planar, w0, float(tau), float(rho_a.min()), float(rho_a.max()),
                          centre, unit, int(rig["units"]), FC.units_hash(train.points))
    expected = ES.HEADER_BYTES + 4 * ES.floats_for(HIDDEN[0])
    if path.stat().st_size != expected:
        raise StageFailed(f"the sine file is {path.stat().st_size} bytes, expected {expected} for 2 x 32")
    record = {"idea": "222", "mesh": m, "device": dev.get("device"), "device_name": dev.get("device_name"), "seed": SEED,
              "winner": win, "w0": w0, "lr": float(meta["lr"]), "hidden": list(HIDDEN), "tau": float(tau),
              "tau_stats": tau_stats, "planar": [float(planar[0]), float(planar[1])], "anchors": int(len(anchors)),
              "validation": int(len(val)), "file_bytes": int(path.stat().st_size),
              "candidates": {k: {f: v[2][f] for f in ("best_val_loss", "best_epoch", "epochs_run", "stopped_by", "seconds", "lr")}
                             for k, v in runs.items()}}
    d = sess.stage_dir(f"06_train/{m}/seed{SEED}")
    (d / "train.json").write_text(json.dumps(record, indent=1, default=str), encoding="utf-8")
    lines = [X183.tau_line(float(tau), len(val), float(sess.settings["budget_B"])),
             f"sine field 2 x 32 written: candidate {win} (lowest validation loss of {len(runs)}), {path.stat().st_size} bytes"]
    if meta["stopped_by"] != "patience":
        lines.append("note: the chosen run stopped at the epoch limit, not by patience (not converged by idea 218's guard)")
    sess.info["summary"] = lines
    sess.log(f"sine field written: {path.name}, {path.stat().st_size} bytes, candidate {win}, tau {tau:.4g}")


def _check(sess) -> None:
    """The written file read back: its scores on the GPU against the numpy forward pass of the same file."""
    m = mesh_name_of(sess.mesh_src)
    FC, rig, centre, unit, train, xn, omega, rho, anchors, val = _load(sess, m)
    add_paths(SINE_DIR, EXPORT_DIR)
    import sine_core as SC  # type: ignore
    import export_sine as ES  # type: ignore
    import field_train_gpu as TG  # type: ignore
    dev = TG.resolve_cuda()
    path = _model_path(sess, m)
    if not path.is_file():
        raise StageFailed(f"the sine file is missing: {path.name}")
    raw = path.read_bytes()
    model = ES.unpack_model(raw)
    layers = [(np.asarray(model["W0"], np.float32), np.asarray(model["B0"], np.float32)),
              (np.asarray(model["W1"], np.float32), np.asarray(model["B1"], np.float32)),
              (np.asarray(model["W2"], np.float32).reshape(1, -1), np.asarray(model["B2"], np.float32))]
    sub = val[:PARITY_VIEWS]
    ref = ES.forward(model, xn, omega[sub], rho[sub])
    got = SC.score_cuda(layers, (model["a"], model["b0"]), xn, omega[sub], rho[sub], model["w0"], dev).astype(np.float64)
    diff = float(np.max(np.abs(ref - got)))
    ok = diff <= PARITY_MAX_ABS
    text = (f"sine file check: {len(raw)} bytes (2 x 32), max abs score difference {diff:.6f} on {len(sub)} validation views "
            f"(tolerance {PARITY_MAX_ABS}): {'ok' if ok else 'FAILED'}")
    d = sess.stage_dir(f"07_check/{m}")
    (d / "sine_check.txt").write_text(text + "\n", encoding="utf-8")
    sess.info["summary"] = list(sess.info.get("summary", [])) + [text]
    sess.log(text)
    if not ok:
        raise StageFailed(text)


def stages(idea: str, s: Dict[str, Any]) -> List[Stage]:
    """Winner 183's rig and labels stages, then this idea's training and check (all in this process, so all watched)."""
    base = {st.name: st for st in X183.stages(idea, s)}
    return [base["rig"], base["labels"], Stage("train", _train, watch=True), Stage("check", _check, watch=True)]

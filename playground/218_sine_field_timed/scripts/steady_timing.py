"""
Idea 218: the PyTorch side table (reported only, never the gated number). Why it exists: idea 204's inference rows were
erratic (one camera: atlas 283 to 4827 microseconds across statues). The gated number is the native tool's frame time;
this table tests the three likely causes (plan section 5) with a steadier protocol:
    * every input is built and uploaded ONCE before the timing (no host work between passes: cause 1);
    * the tensors are contiguous and already transposed, with fixed shapes (cause 2);
    * FP32 through playground/_shared/gpu_train.numeric_mode;
    * a warm-up of continuous passes (2 seconds), then `rounds` groups of blocks in mirrored order
      (atlas, sine, sine, atlas), each block `passes` passes with a synchronise after every pass (cause 3);
    * per arm the median of the block medians (both blocks of a group are kept: 2 x rounds blocks per arm);
    * the spread (largest block median over the smallest) is printed; above 1.10 the row is marked "unsteady".
One camera and 16 cameras per call; GPU rows, and CPU rows (numpy, whole calls) with the same block order.

The atlas pass is idea 204's atlas_pass and the sine pass is idea 204's forward (sine_core.forward_torch and
f = a * eta + b0 - o), written here on pre-transposed contiguous tensors. The pure functions import nothing heavy;
torch is imported only inside gpu_rows.
"""
from __future__ import annotations

import statistics
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Sequence

import numpy as np

MIRROR = ("atlas", "sine", "sine", "atlas")       # one mirrored group of blocks
_SHARED = Path(__file__).resolve().parents[2] / "_shared"


def block_order(rounds: int) -> List[str]:
    """The arm of each block, in run order: `rounds` mirrored groups of (atlas, sine, sine, atlas)."""
    if int(rounds) < 1:
        raise ValueError("at least one round")
    return [arm for _ in range(int(rounds)) for arm in MIRROR]


def summarise(block_medians_s: Dict[str, Sequence[float]], cameras: int, unsteady_above: float) -> Dict[str, Dict[str, Any]]:
    """Per arm: microseconds per pass and per camera as the median of the block medians, the spread (largest block
    median over the smallest) and the steady flag. block_medians_s: arm -> the median pass time (seconds) of each block."""
    out: Dict[str, Dict[str, Any]] = {}
    for arm, blocks in block_medians_s.items():
        vals = [float(b) for b in blocks]
        if not vals:
            raise ValueError(f"arm {arm}: no blocks")
        mid = statistics.median(vals)
        spread = max(vals) / min(vals) if min(vals) > 0 else float("inf")
        out[arm] = {"us_per_pass": 1e6 * mid, "us_per_camera": 1e6 * mid / max(int(cameras), 1), "spread": spread,
                    "steady": bool(spread <= float(unsteady_above)), "blocks": len(vals)}
    return out


def run_blocks(passes: Dict[str, Callable[[], Any]], rounds: int, passes_per_block: int, warmup_seconds: float,
               clock: Callable[[], float] = time.perf_counter) -> Dict[str, List[float]]:
    """Times the arms in mirrored block order. passes: arm -> a call that runs ONE pass and returns when it is done
    (a GPU pass ends with a synchronise). Returns arm -> the median pass time (seconds) of each of its blocks."""
    if set(passes) != set(MIRROR):
        raise ValueError(f"the arms must be {sorted(set(MIRROR))}")
    if int(passes_per_block) < 1:
        raise ValueError("at least one pass per block")
    t_end = clock() + float(warmup_seconds)
    while clock() < t_end:                          # continuous passes of both arms: the device stays busy
        for call in passes.values():
            call()
    out: Dict[str, List[float]] = {arm: [] for arm in passes}
    for arm in block_order(rounds):
        call = passes[arm]
        times: List[float] = []
        for _ in range(int(passes_per_block)):
            t0 = clock()
            call()
            times.append(clock() - t0)
        out[arm].append(statistics.median(times))
    return out


def ratio_row(summary: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """sine over atlas of one table row, with the steady flag of both arms."""
    a, s = summary["atlas"], summary["sine"]
    return {"sine_over_atlas": (s["us_per_pass"] / a["us_per_pass"]) if a["us_per_pass"] > 0 else float("inf"),
            "steady": bool(a["steady"] and s["steady"])}


def _np_atlas_inputs(model: Any, FC: Any, eyes: np.ndarray, xn: np.ndarray) -> Dict[str, np.ndarray]:
    """Idea 204's atlas preparation (blend, phases), float32, contiguous, built once."""
    om, rh = FC.view_terms(eyes, model.centre, model.radius)
    w = model.weights_for(eyes)
    ph = FC.phase(model.rff, om, rh)
    cos_a, sin_a = FC.unit_table(xn, model.rff)
    c = np.ascontiguousarray
    return {"om": c(om, np.float32), "a": c(w[:, 0:1], np.float32), "b0": c(w[:, 1:2], np.float32),
            "alpha": c(w[:, 2:] * np.cos(ph), np.float32), "beta": c(w[:, 2:] * np.sin(ph), np.float32),
            "xnT": c(np.asarray(xn, np.float32).T), "cosT": c(cos_a.T, np.float32), "sinT": c(sin_a.T, np.float32)}


def _np_sine_inputs(layers: Any, planar: Sequence[float], w0: float, eyes: np.ndarray, xn: np.ndarray, model: Any,
                    FC: Any, SC: Any) -> Dict[str, Any]:
    """Idea 204's sine inputs (sine_core.build_inputs: cell centre, camera direction, rho - ln 6), built once."""
    om, rh = FC.view_terms(eyes, model.centre, model.radius)
    c = np.ascontiguousarray
    (W0, b0), (W1, b1), (W2, b2) = layers
    return {"X": c(SC.build_inputs(xn, om, rh), np.float32), "om": c(om, np.float32),
            "xnT": c(np.asarray(xn, np.float32).T), "W0T": c(np.asarray(W0, np.float32).T), "b0": c(b0, np.float32),
            "W1T": c(np.asarray(W1, np.float32).T), "b1": c(b1, np.float32),
            "W2T": c(np.asarray(W2, np.float32).T), "b2": c(b2, np.float32),
            "a": np.float32(planar[0]), "b": np.float32(planar[1]), "w0": float(w0)}


def atlas_pass_np(A: Dict[str, np.ndarray]) -> np.ndarray:
    """f (B, U) of the atlas: a * eta + b0 + alpha . cos - beta . sin (field_core.scores)."""
    return A["a"] * (A["om"] @ A["xnT"]) + A["b0"] + A["alpha"] @ A["cosT"] - A["beta"] @ A["sinT"]


def sine_pass_np(S: Dict[str, Any]) -> np.ndarray:
    """f (B, U) of the sine field: idea 204's forward pass and planar term, on the prepared arrays."""
    w0 = np.float32(S["w0"])
    h = np.sin(w0 * (S["X"] @ S["W0T"] + S["b0"]))
    h = np.sin(w0 * (h @ S["W1T"] + S["b1"]))
    o = (h @ S["W2T"] + S["b2"])[..., 0]
    return S["a"] * (S["om"] @ S["xnT"]) + S["b"] - o


def side_rows(model: Any, layers: Any, planar: Sequence[float], w0: float, eyes: np.ndarray, xn: np.ndarray,
              FC: Any, SC: Any, cfg: Dict[str, Any], device: str) -> List[Dict[str, Any]]:
    """The table rows of one statue on one device ("cuda" or "cpu"): one row per camera count and arm.
    cfg: configs/timed.json "side_table". The first `cameras` eyes are the cameras of a call."""
    rows: List[Dict[str, Any]] = []
    for cams in cfg["cameras"]:
        e = np.asarray(eyes, np.float64)[: int(cams)]
        if e.shape[0] != int(cams):
            raise ValueError(f"{cams} cameras asked, {e.shape[0]} views given")
        A = _np_atlas_inputs(model, FC, e, xn)
        S = _np_sine_inputs(layers, planar, w0, e, xn, model, FC, SC)
        if device == "cuda":
            blocks, parity = _gpu_blocks(A, S, cfg)
            rounds, per_block = int(cfg["rounds"]), int(cfg["passes_per_block"])
        else:
            rounds, per_block = int(cfg["cpu_rounds"]), int(cfg["cpu_passes_per_block"])
            blocks = run_blocks({"atlas": lambda: atlas_pass_np(A), "sine": lambda: sine_pass_np(S)}, rounds,
                                per_block, float(cfg["cpu_warmup_seconds"]))
            parity = None
        summ = summarise(blocks, int(cams), float(cfg["unsteady_above"]))
        for arm in ("atlas", "sine"):
            rows.append({"arm": arm, "device": device, "cameras_per_call": int(cams), "units": int(xn.shape[0]),
                         "rounds": rounds, "passes_per_block": per_block, **summ[arm],
                         "what_is_timed": "one pass + synchronise, inputs uploaded once before the timing" if device == "cuda"
                                          else "one numpy call (float32), inputs built once before the timing"})
        rows.append({"arm": "sine_over_atlas", "device": device, "cameras_per_call": int(cams), **ratio_row(summ),
                     "gpu_against_numpy_max_abs": parity})
    return rows


def _gpu_blocks(A: Dict[str, np.ndarray], S: Dict[str, Any], cfg: Dict[str, Any]):
    """The GPU blocks of one camera count. CUDA only (the caller checked the device). Also returns the largest
    difference of the two GPU passes against the same passes in numpy (a check that what is timed is the right pass)."""
    import torch  # noqa: WPS433  (CUDA only)

    if str(_SHARED) not in sys.path:
        sys.path.insert(0, str(_SHARED))
    import gpu_train as GT  # playground/_shared, read only

    dev = torch.device("cuda")
    with GT.numeric_mode("cuda", True), torch.no_grad():
        At = {k: torch.tensor(v, device=dev).contiguous() for k, v in A.items()}
        St = {k: torch.tensor(v, device=dev).contiguous() for k, v in S.items() if isinstance(v, np.ndarray)}
        a_s = torch.tensor(float(S["a"]), device=dev)
        b_s = torch.tensor(float(S["b"]), device=dev)
        w0 = float(S["w0"])
        torch.cuda.synchronize()

        def atlas_f() -> Any:
            return At["a"] * (At["om"] @ At["xnT"]) + At["b0"] + At["alpha"] @ At["cosT"] - At["beta"] @ At["sinT"]

        def sine_f() -> Any:
            h = torch.sin(w0 * (St["X"] @ St["W0T"] + St["b0"]))
            h = torch.sin(w0 * (h @ St["W1T"] + St["b1"]))
            o = (h @ St["W2T"] + St["b2"])[..., 0]
            return a_s * (St["om"] @ St["xnT"]) + b_s - o

        def atlas_pass() -> None:
            atlas_f()
            torch.cuda.synchronize()

        def sine_pass() -> None:
            sine_f()
            torch.cuda.synchronize()

        parity = max(float(np.max(np.abs(atlas_f().cpu().numpy() - atlas_pass_np(A)))),
                     float(np.max(np.abs(sine_f().cpu().numpy() - sine_pass_np(S)))))
        blocks = run_blocks({"atlas": atlas_pass, "sine": sine_pass}, int(cfg["rounds"]), int(cfg["passes_per_block"]),
                            float(cfg["warmup_seconds"]))
    return blocks, parity

"""
Idea 150 (idea 109 with its live network evaluated on the GPU): the gate sentence as PROPOSED, its GateSpec, the network's
features, weight file and CPU reference, the threshold, the keep rule (network AND frustum), the checks of the GPU's
answers, the frame cost, the room pre-check, the time-per-decision percentiles, the run estimate and the reader of the
tool's CSV files. Numbers in, numbers out; numpy only (and the shared gate_spec). Nothing here imports another idea or
torch: training and batched GPU inference live in train_net.py.
Plan: .ignore/implementation/plan_shadow_caster_gpu_network.md sections 2 and 3.

    GATE, DECLARED, GATE_SPEC       the gate sentence (plan section 2, verbatim, PROPOSED), its note and its GateSpec
    light_features                  the 5 network inputs per light pose, float32: the mirror of shaders/mlp.comp
    forward_numpy                   the CPU reference forward pass (float32), used to check the GPU answers on a sample
    write_weights, read_weights     the weight file the tool uploads to a GPU buffer (layout in cpp/src/x150_decide.hpp)
    choose_tau                      the largest tau that drops at most `budget` of the visible groups (calibration poses)
    net_keep                        the keep rule: keep_prob >= tau AND the light-frustum mask
    constant_probs                  the constant ablation: keep_prob 1 for a group visible from any training pose, else 0
    hidden_share, net_reasons       the holes; why a network decides nothing on a mesh and seed (INCOMPLETE)
    prob_difference, keep_mismatch  the GPU's keep_prob and keep list against the reference
    frame_cost                      per pose: GPU ns of the frame + CPU ns of the decision + CPU ns of the hand-off
    room_share, room_problems       the pre-check: 1 - oracle / frustum in frame cost; under 2 % ends the run INCOMPLETE
    read_decisions, percentiles     the per-round decision times of the tool and their p50 / p95 / p99
    stage_work, estimate_rows       network rows and seconds per stage, scaled from the quick run
    read_shadow_csv, header_problems, arm_series   the tool's CSV and its header, read and checked here
"""
from __future__ import annotations

import csv
import struct
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim. PROPOSED by the builder; the owner confirms it before the full run.
# One string, split across literals only for line length.
GATE = ("for every size tier of idea 95 where a mesh applies (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea "
        "109's held-out light poses (split_light_poses, seed 20261114, 64 directions at distance shells 1.25 and 1.75 times "
        "the mesh's bounding radius R about its rig centre, field of view 30 degrees), taking each mesh's worst of 3 seeds "
        "(a seed sets the network's initial weights and its calibration split): the median over the tier's meshes of the "
        "pooled sum over light poses of the frame cost of the shadow-map pass with the GPU keep network (per frame the "
        "light position is sent as one uniform; one compute pass per network layer evaluates the network from weights held "
        "in a GPU buffer; a cull compute pass keeps a group when its keep probability is at least tau AND its box meets the "
        "light frustum, and writes the kept groups as indirect draw commands; one indirect multi-draw reads the commands "
        "and their count from GPU buffers; nothing is read back to the CPU) / the same sum for light-frustum culling on the "
        "CPU (every group's box tested exactly against the light's view frustum at the pose, the kept groups merged into "
        "ranges, one multi-draw call; the usual engine technique for shadow casters) < 1, and the upper end of its 95 % "
        "bootstrap CI over whole light directions (10000 resamples, seed 20261109), resampled jointly across the tier's "
        "meshes, < 1; and the same two conditions against light-frustum culling on the GPU (the same cull compute pass and "
        "the same indirect multi-draw with the network switched off). The frame cost of a pose counts everything on every "
        "side: the GPU time of the frame (the network's compute passes, the cull pass and one depth-only pass of the kept "
        "groups from one resident vertex buffer) plus the CPU time of the decision (a CPU arm's planes, box tests and range "
        "merging) and the CPU time of the hand-off (issuing the uniforms, the dispatches and the draw call), all measured "
        "natively in the same rounds; the inference is inside the frame cost, and no ONNX Runtime and no Python runs in it. "
        "Per tier, a pooled A/A control (the whole mesh drawn from two uploads, in the same rounds) must have a CI "
        "half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, if "
        "the renderer is not the RTX 3080, if the context is below OpenGL 4.3, if a network changes nothing beyond the "
        "light frustum on a mesh and seed, if the GPU's keep probabilities differ from the CPU reference, or if the room "
        "pre-check (the frame cost of the exact visible groups, the oracle, against the CPU light frustum's, timed before "
        "the long stages) finds under 2 % of room in a tier, the verdict is INCOMPLETE. A PASS is unearned, and recorded "
        "with the PASS verdict kept, when a constant keep list (the groups visible from any training pose, tested against "
        "the light frustum on the GPU the same way) is at least as fast as the network. The light-visible groups the "
        "network drops on the held-out poses (holes), the kept shares, the time per decision (p50, p95, p99), the oracle, "
        "the network size ladder and the split of the frame cost are reported only, never a reason to stop the run.")
DECLARED = ("Gate PROPOSED 2026-11-18 by the builder from the owner's brief for todo gpu-infer-rerun-109 (the live network "
            "kept, evaluated on the GPU, its answer staying on the GPU, inference inside the gated time, a strong baseline, "
            "holes reported and not gated); NOT declared: the owner confirms it before the full run "
            "(plan_shadow_caster_gpu_network.md section 2)")

UNITS_EXPECTED = 3
ROOM_MIN = 0.02                # the pre-check: under 2 % of room for the exact visible set ends the run INCOMPLETE
FEATURES = 5
PROB_TOLERANCE = 1e-4          # the GPU's keep_prob may differ from the reference by float rounding only
STAGE_SECONDS_MAX = 1800.0     # rule 14: a network stage estimated over about 30 min is fixed before the run

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_frustum", "<", 1.0), Criterion("ci_upper_vs_frustum", "<", 1.0),
              Criterion("median_ratio_vs_frustum_gpu", "<", 1.0), Criterion("ci_upper_vs_frustum_gpu", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    # The gated arm draws what a trained network answers on the GPU; the weight files, their sha256 and the keep lists
    # that were drawn are recorded in the verdict's provenance.
    model_scored=True,
    baseline="the stronger of two live light-frustum cullings, both must be beaten: on the CPU (every group's box tested "
             "at the light pose, merged ranges, one multi-draw; arm frustum, idea 109's and idea 146's baseline) and on "
             "the GPU (the same cull compute pass and indirect multi-draw as the network arm, the network switched off; "
             "arm frustum_gpu); each with every cost of its own counted, in the same rounds on the same light poses",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's "
          "worst-seed pooled ratio (GPU keep network frame cost) / (light-frustum frame cost), once against the CPU "
          "frustum arm and once against the GPU frustum arm, frame cost = GPU time of the frame + CPU decision + CPU "
          "hand-off per frame, with a percentile CI from resampling the shared light direction ids jointly across the "
          "tier's meshes (idea 56's draws, 10000, seed 20261109); the tier's pooled A/A control (full_b / full, the same "
          "statistic) is read before the gate; the room pre-check, the constant keep list, the oracle, the holes, the "
          "time per decision and the size ladder are reported, never gated")

ARMS_FIXED: Tuple[str, ...] = ("full", "full_b", "frustum", "frustum_gpu", "oracle")
ROOM_ARMS: Tuple[str, ...] = ("full", "full_b", "frustum", "frustum_gpu", "oracle")
CONST_ARM = "const_gpu"
GPU_ARMS_FIXED: Tuple[str, ...] = ("frustum_gpu", CONST_ARM)


def net_arm(seed: Any) -> str:
    return f"net_seed{int(seed)}"


def arm_names(seeds: Sequence[Any]) -> List[str]:
    """Every arm of the draw stage, in the tool's order."""
    return [*ARMS_FIXED, *[net_arm(s) for s in seeds], CONST_ARM]


def text9(value: float) -> str:
    """A number as the flow hands it to the tool (9 significant digits, enough to round-trip a float32)."""
    return f"{float(value):.9g}"


def f32_of_text(value: float) -> np.float32:
    """The float32 the tool parses from text9(value)."""
    return np.float32(float(text9(value)))


# -- the network: features, the CPU reference, the weight file --------------------------------------------------------------

def light_features(lights: Any, rig: Sequence[float], radius: float) -> np.ndarray:
    """(V, 5) float32: unit(light - rig) (3), log(|light - rig| / radius), 1. Float32 throughout, the operations of
    shaders/mlp.comp and of the tool's LightFeatures (dist = max(|d|, 1e-12)). ValueError for a non-positive radius or a
    non-finite position."""
    if not float(radius) > 0.0:
        raise ValueError(f"radius must be positive, got {radius}")
    p = np.asarray(lights, np.float32).reshape(-1, 3)
    if not np.isfinite(p).all():
        raise ValueError("a light position is not finite")
    d = p - np.asarray(rig, np.float32).reshape(1, 3)
    dist = np.maximum(np.sqrt((d * d).sum(axis=1, dtype=np.float32)), np.float32(1e-12)).astype(np.float32)
    out = np.empty((p.shape[0], FEATURES), np.float32)
    out[:, :3] = d / dist[:, None]
    out[:, 3] = np.log(dist / np.float32(radius))
    out[:, 4] = 1.0
    return out


Layers = Sequence[Tuple[np.ndarray, np.ndarray]]


def _check_layers(layers: Layers) -> List[Tuple[np.ndarray, np.ndarray]]:
    out = [(np.asarray(w, np.float32), np.asarray(b, np.float32).reshape(-1)) for w, b in layers]
    if not 2 <= len(out) <= 16:
        raise ValueError(f"a network needs 2 to 16 layers, got {len(out)}")
    prev = FEATURES
    for i, (w, b) in enumerate(out):
        if w.ndim != 2 or w.shape[1] != prev or w.shape[0] != b.size or b.size == 0:
            raise ValueError(f"layer {i}: W {w.shape} and b {b.shape} do not chain from {prev} inputs")
        prev = w.shape[0]
    return out


def forward_numpy(layers: Layers, features: Any) -> np.ndarray:
    """(V, G) float32 keep_prob: the CPU reference of the compute shader (ReLU hidden layers, a sigmoid on the last),
    float32. Used on a sample of poses to check the batched GPU inference and the tool's GPU answers; never timed."""
    x = np.asarray(features, np.float32)
    ls = _check_layers(layers)
    for i, (w, b) in enumerate(ls):
        x = x @ w.T + b
        if i + 1 < len(ls):
            x = np.maximum(x, np.float32(0.0))
    with np.errstate(over="ignore"):
        return (np.float32(1.0) / (np.float32(1.0) + np.exp(-x))).astype(np.float32)


def write_weights(path: Any, layers: Layers) -> None:
    """The weight file (little endian): uint32 L, L pairs uint32 (in, out), then per layer W (out x in, row-major) and b,
    float32. The tool uploads the float block unchanged into one GPU buffer."""
    ls = _check_layers(layers)
    head = struct.pack("<I", len(ls)) + b"".join(struct.pack("<2I", w.shape[1], w.shape[0]) for w, _ in ls)
    body = b"".join(w.astype("<f4").tobytes() + b.astype("<f4").tobytes() for w, b in ls)
    Path(path).write_bytes(head + body)


def read_weights(path: Any) -> List[Tuple[np.ndarray, np.ndarray]]:
    """The weight file back as [(W (out, in), b (out,))], with the checks of the tool's ParseNet."""
    raw = Path(path).read_bytes()
    if len(raw) < 4:
        raise ValueError(f"{path}: shorter than its layer count")
    (count,) = struct.unpack_from("<I", raw, 0)
    if not 2 <= count <= 16 or len(raw) < 4 + 8 * count:
        raise ValueError(f"{path}: {count} layers or a short header")
    sizes = [struct.unpack_from("<2I", raw, 4 + 8 * i) for i in range(count)]
    at = 4 + 8 * count
    layers: List[Tuple[np.ndarray, np.ndarray]] = []
    for n_in, n_out in sizes:
        need = 4 * (n_in * n_out + n_out)
        if n_in == 0 or n_out == 0 or len(raw) < at + need:
            raise ValueError(f"{path}: a layer is empty or cut short")
        w = np.frombuffer(raw, "<f4", n_in * n_out, at).reshape(n_out, n_in).copy()
        b = np.frombuffer(raw, "<f4", n_out, at + 4 * n_in * n_out).copy()
        layers.append((w, b))
        at += need
    if at != len(raw):
        raise ValueError(f"{path}: {len(raw) - at} bytes after the last layer")
    return _check_layers(layers)


def parameter_count(layers: Layers) -> int:
    return int(sum(np.asarray(w).size + np.asarray(b).size for w, b in layers))


# -- the threshold and the keep rule -------------------------------------------------------------------------------------------

def hidden_share(kept: Any, visible: Any) -> float:
    """Pooled share of the visible groups that the kept set drops (the holes): dropped visible / all visible, over every
    light pose. 0.0 when no group is visible anywhere. The same definition as idea 109's hidden_share."""
    vis = np.asarray(visible, bool)
    k = np.asarray(kept, bool)
    if vis.shape != k.shape:
        raise ValueError(f"kept {k.shape} and visible {vis.shape} differ")
    total = int(np.count_nonzero(vis))
    return float(np.count_nonzero(vis & ~k)) / total if total else 0.0


def net_keep(prob: Any, tau: float, frustum: Any) -> np.ndarray:
    """(V, G) bool: the groups drawn = (keep_prob >= tau, as float32; a NaN is dropped) AND the light-frustum mask. No
    group outside the light frustum is ever drawn, whatever the network says (idea 109's first failure)."""
    p = np.asarray(prob, np.float32)
    fr = np.asarray(frustum, bool)
    if p.shape != fr.shape or p.ndim != 2:
        raise ValueError(f"keep_prob {p.shape} and frustum mask {fr.shape} differ")
    with np.errstate(invalid="ignore"):
        return (p >= np.float32(tau)) & fr


def choose_tau(prob: Any, visible: Any, frustum: Any, budget: float) -> float:
    """The largest tau (a float32 value that the tool parses back unchanged) whose keep list net_keep(prob, tau, frustum)
    drops at most `budget` of the visible groups, pooled over the calibration poses. Visible groups outside the frustum
    are holes at any tau and use up budget first. 0.0 (the network drops nothing) when no larger tau fits. Exact: the
    drop count only changes at the sorted keep_prob values of the visible groups inside the frustum."""
    if budget < 0.0:
        raise ValueError(f"budget must be >= 0, got {budget}")
    p = np.asarray(prob, np.float32)
    vis = np.asarray(visible, bool)
    fr = np.asarray(frustum, bool)
    if not (p.shape == vis.shape == fr.shape) or p.ndim != 2:
        raise ValueError(f"keep_prob {p.shape}, visible {vis.shape} and frustum {fr.shape} differ")
    total = int(np.count_nonzero(vis))
    if total == 0:
        return 0.0
    allowed = int(np.floor(budget * total + 1e-9)) - int(np.count_nonzero(vis & ~fr))
    inside = np.sort(p[vis & fr])
    if allowed < 0 or inside.size == 0 or not np.isfinite(inside).all():
        return 0.0
    if allowed >= inside.size:
        return 1.0
    # tau = the (allowed + 1)-th smallest value: exactly the values below it are dropped, at most `allowed` of them.
    tau = float(f32_of_text(float(inside[allowed])))
    while tau > 0.0 and int(np.count_nonzero(inside < np.float32(tau))) > allowed:   # text9 rounded up across a value
        tau = float(np.nextafter(np.float32(tau), np.float32(0.0)))
    return max(0.0, min(1.0, tau))


def constant_probs(visible_train: Any) -> np.ndarray:
    """(G,) float32: 1 for a group visible from any training pose, else 0. With tau 0.5 this is the constant keep list
    (the same groups for every light pose; the GPU cull pass still tests them against the frustum)."""
    vis = np.asarray(visible_train, bool)
    if vis.ndim != 2 or vis.shape[0] == 0:
        raise ValueError(f"visible must be a non-empty (P, G) array, got {vis.shape}")
    return vis.any(axis=0).astype(np.float32)


def net_reasons(kept: Any, frustum: Any) -> List[str]:
    """Why a network decides nothing on this mesh and seed ([] when it decides): the kept groups equal the light-frustum
    groups on every pose, or nothing is kept on any pose."""
    k = np.asarray(kept, bool)
    fr = np.asarray(frustum, bool)
    if k.shape != fr.shape or k.ndim != 2 or k.shape[0] == 0:
        raise ValueError(f"kept {k.shape} and frustum {fr.shape} must be the same non-empty (V, G)")
    reasons: List[str] = []
    if np.array_equal(k, fr):
        reasons.append("the network changes nothing beyond the light frustum (the same groups on every pose)")
    if not k.any():
        reasons.append("the network keeps no group on any pose")
    return reasons


# -- the GPU's answers against the reference ------------------------------------------------------------------------------------

def prob_difference(gpu_prob: Any, reference: Any) -> float:
    """The largest |GPU keep_prob - reference keep_prob|. ValueError on a shape mismatch; inf when either is not finite."""
    a = np.asarray(gpu_prob, np.float64)
    b = np.asarray(reference, np.float64)
    if a.shape != b.shape:
        raise ValueError(f"GPU keep_prob {a.shape} and reference {b.shape} differ")
    if not (np.isfinite(a).all() and np.isfinite(b).all()):
        return float("inf")
    return float(np.max(np.abs(a - b))) if a.size else 0.0


def keep_mismatch(kept: Any, expected: Any, reference_prob: Any, tau: float, band: float = PROB_TOLERANCE) -> Tuple[int, int]:
    """(clear, tied): the entries where the drawn keep list differs from the expected one, split into those whose
    reference keep_prob is farther than `band` from tau (clear: a real disagreement, or a box on a frustum plane) and
    those within the band (tied: float rounding at the threshold)."""
    k = np.asarray(kept, bool)
    e = np.asarray(expected, bool)
    p = np.asarray(reference_prob, np.float64)
    if not (k.shape == e.shape == p.shape):
        raise ValueError(f"kept {k.shape}, expected {e.shape} and keep_prob {p.shape} differ")
    differ = k != e
    tied = differ & (np.abs(p - float(tau)) <= band)
    return int(np.count_nonzero(differ & ~tied)), int(np.count_nonzero(tied))


# -- frame cost and the room pre-check -----------------------------------------------------------------------------------------

def frame_cost(gpu_ns: Any, pick_ns: Any, submit_ns: Any, arm: str = "") -> np.ndarray:
    """Per pose, ns per frame: the GPU time of the frame (for a GPU arm: its compute passes and its pass) + the CPU time
    of the decision (0 for a GPU arm: its decision is inside the GPU time and the hand-off) + the CPU time of the
    hand-off. Everything an arm does per frame is in it. ValueError on a shape mismatch, a negative or non-finite part,
    or a total that is not positive."""
    g = np.asarray(gpu_ns, np.float64)
    p = np.asarray(pick_ns, np.float64)
    s = np.asarray(submit_ns, np.float64)
    if not (g.shape == p.shape == s.shape):
        raise ValueError(f"arm {arm!r}: GPU {g.shape}, decision {p.shape} and hand-off {s.shape} differ")
    for name, part in (("GPU", g), ("decision", p), ("hand-off", s)):
        if not np.isfinite(part).all() or (part < 0.0).any():
            raise ValueError(f"arm {arm!r}: a {name} time is not finite and >= 0")
    total = g + p + s
    if not (total > 0.0).all():
        raise ValueError(f"arm {arm!r}: a frame cost is not positive")
    return total


def room_share(oracle_over_frustum: float) -> float:
    """The room a perfect per-pose answer has against the light frustum, in frame cost: 1 - (oracle / frustum)."""
    return float(1.0 - float(oracle_over_frustum))


def room_problems(rooms: Dict[str, float], minimum: float = ROOM_MIN) -> List[str]:
    """One line per tier whose room is under `minimum` or not finite ([] when every tier has room)."""
    out: List[str] = []
    for tier, room in rooms.items():
        if not np.isfinite(room):
            out.append(f"{tier}: the room is not finite")
        elif room < minimum:
            out.append(f"{tier}: the exact visible set is only {100.0 * room:.2f} % cheaper than the light frustum "
                       f"(under {100.0 * minimum:.0f} %)")
    return out


def pct_faster(ratio: float) -> str:
    """0.80 -> '20.0 % faster', 1.05 -> '5.0 % slower' (ratio = ours / baseline)."""
    if not np.isfinite(ratio):
        return "n/a"
    d = (1.0 - float(ratio)) * 100.0
    return f"{abs(d):.1f} % {'faster' if d >= 0 else 'slower'}"


# -- time per decision -------------------------------------------------------------------------------------------------------------

DECISION_COLUMNS = ["pose", "arm", "round", "decide_cpu_ns", "decide_gpu_ns"]


def read_decisions(path: Any) -> Dict[str, np.ndarray]:
    """{arm: (n,) float64}: the tool's per-round decision times, ns per decision = CPU part + GPU part (a CPU arm has no
    GPU part; a GPU arm's CPU part is the time of issuing its passes). ValueError when the columns are not
    DECISION_COLUMNS or a value is negative or not finite."""
    by: Dict[str, List[float]] = {}
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != DECISION_COLUMNS:
            raise ValueError(f"{path}: columns {reader.fieldnames}, expected {DECISION_COLUMNS}")
        for r in reader:
            value = float(r["decide_cpu_ns"]) + float(r["decide_gpu_ns"])
            if not np.isfinite(value) or value < 0.0:
                raise ValueError(f"{path}: a decision time is not finite and >= 0")
            by.setdefault(r["arm"], []).append(value)
    return {arm: np.asarray(v, np.float64) for arm, v in by.items()}


def percentiles(values: Any) -> Dict[str, float]:
    """{"p50", "p95", "p99", "n"} of a set of decision times (linear interpolation). ValueError for no value."""
    v = np.asarray(values, np.float64).reshape(-1)
    if v.size == 0:
        raise ValueError("no decision time")
    p50, p95, p99 = np.percentile(v, [50.0, 95.0, 99.0])
    return {"p50": float(p50), "p95": float(p95), "p99": float(p99), "n": int(v.size)}


# -- the run estimate (rule 14: network rows and seconds per stage, scaled from the quick run) ------------------------------------

NETWORK_STAGES: Tuple[str, ...] = ("train", "masks", "draw")
ESTIMATED_STAGES: Tuple[str, ...] = ("room", "labels", "train", "masks", "draw")


def stage_work(groups: Sequence[int], triangles: Sequence[int], *, train_poses: int, heldout_poses: int, seeds: int,
               ladder: int, max_steps: int, held_fraction: float, arms_room: int, arms_draw: int, rounds_room: int,
               rounds_draw: int, draws: int) -> Dict[str, Dict[str, float]]:
    """Per estimated stage: {"network_rows", "work"}. network_rows = network outputs evaluated (poses x groups x models
    [x steps]); work = the unit the stage's seconds scale with. Sizes are per mesh, summed over the meshes.
        labels   one occlusion query per pose and group (no network)                 work = (train + held-out poses) x G
        train    fit poses x G outputs x (seeds + ladder) models, up to max_steps     work = rows x max_steps (upper bound)
        masks    (calibration + held-out) poses x G x (seeds + ladder) models         work = rows
        draw     the tool's timed frames; a net arm evaluates G outputs per frame      work = poses x arms x rounds x draws x triangles
        room     as draw, the pre-check's arms and rounds (no network)
    """
    g = np.asarray(groups, np.float64)
    t = np.asarray(triangles, np.float64)
    if g.size == 0 or g.size != t.size:
        raise ValueError("one group count and one triangle count per mesh are needed")
    held = max(1, int(round(held_fraction * train_poses)))
    fit = train_poses - held
    models = seeds + ladder
    frames_draw = float(heldout_poses) * rounds_draw * draws
    train_rows = float(fit) * models * float(g.sum())
    mask_rows = float(held + heldout_poses) * models * float(g.sum())
    return {
        "room": {"network_rows": 0.0, "work": float(heldout_poses) * arms_room * rounds_room * draws * float(t.sum())},
        "labels": {"network_rows": 0.0, "work": float(train_poses + heldout_poses) * float(g.sum())},
        "train": {"network_rows": train_rows * max_steps, "work": train_rows * max_steps},
        "masks": {"network_rows": mask_rows, "work": mask_rows},
        "draw": {"network_rows": frames_draw * 2.0 * seeds * float(g.sum()),   # decision phase + frame phase, per net arm
                 "work": frames_draw * arms_draw * float(t.sum())},
    }


def estimate_rows(full_work: Dict[str, Dict[str, float]], quick_work: Optional[Dict[str, Dict[str, float]]],
                  quick_seconds: Optional[Dict[str, float]], devices: Dict[str, str]) -> List[Dict[str, Any]]:
    """One row per estimated stage: {"stage", "network_rows", "device", "seconds", "basis"}. seconds = the quick run's
    seconds of the stage x (this run's work / the quick run's work); None when there is no quick run to scale from. A
    quick run's fixed costs (start-up, uploads) are scaled too, so the estimate errs high."""
    rows: List[Dict[str, Any]] = []
    for stage in ESTIMATED_STAGES:
        seconds: Optional[float] = None
        basis = "no quick run to scale from"
        if quick_work and quick_seconds and stage in quick_work and stage in quick_seconds and quick_work[stage]["work"] > 0:
            seconds = float(quick_seconds[stage]) * full_work[stage]["work"] / quick_work[stage]["work"]
            basis = f"quick run: {float(quick_seconds[stage]):.1f} s for {quick_work[stage]['work']:.3g} work units"
        rows.append({"stage": stage, "network_rows": float(full_work[stage]["network_rows"]),
                     "device": devices.get(stage, "n/a"), "seconds": seconds, "basis": basis})
    return rows


NO_QUICK_RUN = ("NO COMPLETED QUICK RUN to scale the full estimate from: no full-run seconds are printed. "
                "Run run_all.bat --quick first (it times one real tier mesh and records its stage seconds).")


def quick_basis(stages: Dict[str, Any]) -> Tuple[Dict[str, Dict[str, float]], Dict[str, float]]:
    """(work, seconds) of a finished quick run, from its state.json stages. Every estimated stage must have recorded its
    seconds, and the estimate stage its work; the train work is the rows its training really ran (it may stop early).
    ValueError when the quick run has not got them: then the full run has no estimate and stops."""
    missing = [s for s in ESTIMATED_STAGES if "seconds" not in stages.get(s, {})]
    recorded = stages.get("estimate", {}).get("outputs", {}).get("estimate_work")
    if missing or not recorded:
        raise ValueError(f"the quick run lacks the stages {missing or ['estimate (work)']}")
    work = {k: dict(v) for k, v in recorded.items()}
    rows = stages.get("train", {}).get("outputs", {}).get("train_network_rows")
    if rows:
        work["train"]["work"] = float(rows)
    seconds = {s: float(stages[s]["seconds"]) for s in ESTIMATED_STAGES}
    if any((not np.isfinite(sec)) or sec < 0.0 for sec in seconds.values()):
        raise ValueError("the quick run recorded a stage with no valid seconds")
    return work, seconds


def planning_rows(full_work: Dict[str, Dict[str, float]], seconds: Dict[str, float],
                  devices: Dict[str, str]) -> List[Dict[str, Any]]:
    """One row per estimated stage from planned seconds (the quick run's sizes x the config's planning rates)."""
    return [{"stage": s, "network_rows": float(full_work[s]["network_rows"]), "device": devices.get(s, "n/a"),
             "seconds": float(seconds[s]), "basis": "planned from the quick sizes (planning rates; not measured yet)"}
            for s in ESTIMATED_STAGES]


def training_problems(models: Sequence[Dict[str, Any]], min_steps: int) -> List[str]:
    """Why a trained network is not trained: still at its initial weights (no improving step) or stopped too early."""
    out: List[str] = []
    for m in models:
        if int(m["best_step"]) <= 0:
            out.append(f"seed {m['seed']}: the network is still at its initial weights (no improving step)")
        if int(m["steps_run"]) < min_steps:
            out.append(f"seed {m['seed']}: {m['steps_run']} optimiser steps, fewer than {min_steps}")
    return out


def estimate_problems(rows: Sequence[Dict[str, Any]], limit: float = STAGE_SECONDS_MAX) -> List[str]:
    """One line per network stage with no estimate or an estimate over `limit` seconds ([] when the run may be queued)."""
    out: List[str] = []
    for r in rows:
        if r["stage"] not in NETWORK_STAGES:
            continue
        if r["seconds"] is None:
            out.append(f"{r['stage']}: no time estimate (run the quick run first)")
        elif r["seconds"] > limit:
            out.append(f"{r['stage']}: estimated {r['seconds'] / 60.0:.0f} min, over {limit / 60.0:.0f} min")
    return out


# -- the tool's CSV and header --------------------------------------------------------------------------------------------------

SHADOW_COLUMNS = ["pose", "arm", "casters", "kept_triangles", "draws", "gpu_ns_median", "gpu_ns_min", "pick_ns_median",
                  "submit_ns_median", "decide_ns_median"]
HEADER_KEYS = ["tool", "renderer", "vendor", "gl", "indirect_count", "power_start", "power_end", "allow_battery",
               "adjacent_same_mesh", "order_seed", "warmup", "repeats", "draws", "ns_per", "map", "fovy", "near", "far",
               "radius", "poses", "groups", "triangles", "discrete_exports"]
_INT_COLUMNS = ("pose", "casters", "kept_triangles", "draws")
_FLOAT_COLUMNS = ("gpu_ns_median", "gpu_ns_min", "pick_ns_median", "submit_ns_median", "decide_ns_median")


def read_shadow_csv(path: Any) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """(header, rows): the '# key=value' lines as a dict, then the typed rows of SHADOW_COLUMNS (every *_ns value is per
    frame). ValueError when the column line is not SHADOW_COLUMNS or a row does not parse."""
    header: Dict[str, str] = {}
    rows: List[Dict[str, Any]] = []
    cols: Optional[List[str]] = None
    with open(path, encoding="utf-8", newline="") as f:
        for raw in f:
            line = raw.strip()
            if not line:
                continue
            if line.startswith("#"):
                body = line[1:].strip()
                if "=" in body:
                    k, v = body.split("=", 1)
                    header[k.strip()] = v.strip()
                continue
            fields = line.split(",")
            if cols is None:
                if fields != SHADOW_COLUMNS:
                    raise ValueError(f"{path}: columns {fields}, expected {SHADOW_COLUMNS}")
                cols = fields
                continue
            if len(fields) != len(cols):
                raise ValueError(f"{path}: a row has {len(fields)} fields, expected {len(cols)}")
            r: Dict[str, Any] = dict(zip(cols, fields))
            for c in _INT_COLUMNS:
                r[c] = int(r[c])
            for c in _FLOAT_COLUMNS:
                r[c] = float(r[c])
            rows.append(r)
    if cols is None:
        raise ValueError(f"{path}: no column line")
    return header, rows


def header_problems(header: Dict[str, str], *, order_seed: int, warmup: int, repeats: int, draws: int,
                    allow_battery: bool) -> List[str]:
    """Problems in the tool's header ([] when it is what the flow asked for): every key present, the recipe values as
    configured, times per frame, a GL 4.3 context or later, no arm timed twice in a row, and AC power at the start and
    the end unless allow_battery."""
    problems = [f"missing header key {k}" for k in HEADER_KEYS if k not in header]
    if problems:
        return problems
    want = {"order_seed": order_seed, "warmup": warmup, "repeats": repeats, "draws": draws}
    for k, v in want.items():
        if header[k] != str(v):
            problems.append(f"{k} is {header[k]}, configured {v}")
    if header["ns_per"] != "frame":
        problems.append(f"the times are per {header['ns_per']}, expected per frame")
    try:
        major, minor = (int(x) for x in header["gl"].split(".")[:2])
    except ValueError:
        major, minor = 0, 0
    if (major, minor) < (4, 3):
        problems.append(f"the context is GL {header['gl']}, the compute passes need 4.3")
    if header["adjacent_same_mesh"] != "0":
        problems.append("the order rule did not hold (adjacent_same_mesh is not 0)")
    if not allow_battery and (header["power_start"] != "1" or header["power_end"] != "1"):
        problems.append(f"not on AC power (power_start={header['power_start']}, power_end={header['power_end']})")
    return problems


def arm_series(rows: Sequence[Dict[str, Any]], arm: str, n_poses: int, column: str) -> np.ndarray:
    """(n_poses,) float64: `column` of one arm, in pose order. ValueError unless every pose 0..n_poses-1 appears once."""
    by_pose = {int(r["pose"]): float(r[column]) for r in rows if r["arm"] == arm}
    count = sum(1 for r in rows if r["arm"] == arm)
    if count != n_poses or sorted(by_pose) != list(range(n_poses)):
        raise ValueError(f"arm {arm}: {count} rows, expected one for each of {n_poses} poses")
    return np.asarray([by_pose[p] for p in range(n_poses)], np.float64)

"""
Idea 111 (per-instance culling of many copies of one mesh, extends idea 37): the gate sentence, its note, its GateSpec, the
per-mesh instance scene (split_scene, from the mesh's own bounds and a per-mesh seed), the frustum planes, the sphere test,
the frustum labels, the threshold band, the per-view keep rule, the ablation probabilities (constant, distance), the
network-must-decide guards, the joint bootstrap and the CSV checks. Numbers in, numbers out; numpy only, no import of another
idea (only the engine's gate_spec).
Plan: .ignore/implementation/plan_instance_culling.md sections 2, 3 (REDESIGNED 2026-11-13, owner round 51).

    GATE, DECLARED, GATE_SPEC        the redesigned gate sentence (plan section 2, verbatim), its note and its GateSpec
    mesh_seed, split_scene           a per-mesh seed and the mesh's instance scene, placed from the mesh's bounds
    look_at, perspective             the view and projection matrices (math convention, column vectors)
    frustum_planes, pose_planes      six planes from the clip matrix, rows r3 +- r0, r3 +- r1, r3 +- r2, normalised
    sphere_visible                   the baseline test: every instance's bounding sphere against the six planes
    frustum_labels                   per pose, the 0/1 visibility label of every instance (frustum only)
    choose_band                      tau_lo and tau_hi from probabilities and labels
    keep_split, learned_draw         the per-instance rule of the network arm (draw, drop, or test)
    constant_keep, distance_keep     the two ablations that replace the network (reported, never gated)
    shared_view_order                the cap rows of one mesh must cover the shared directions (coverage check)
    network_guard, baseline_guard    the network-must-decide guard and the baseline-does-work guard (BLOCKED reasons)
    bootstrap_draws, wrong_drops     the joint direction resamples (idea 56's rule) and the wrong-drop count
    aa_ok                            the pooled A/A control check
    CSV_COLUMNS, parse_header, check_csv   the tool's CSV contract (PREFIX_instancing.csv) and its checks
"""
from __future__ import annotations

import math
import sys
import zlib
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). REDESIGNED 2026-11-13
# (owner round 51, item 5; wiring round 2026-11-13): tagged [ambigious] [need revision] for the owner to read before any run.
GATE = ("for every size tier of idea 95 (T100k, T250k, T500k) where the meshes apply, on idea 96's 9 merged meshes, each with "
        "its own instance scene (split_scene: 1024 instances placed from the mesh's own bounds, rig centre and unit radius, "
        "drawn from a per-mesh seed, so the 3 meshes of a tier are 3 different measurements), on idea 89's held-out far cap "
        "views (all of idea 96's cap_far_rows, three far shells per direction, pooled per direction before the joint CI), each "
        "mesh's network trained on idea 79's "
        "training poses, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views "
        "of the CPU time of the cull pass of the per-instance culling network (instances with keep_prob at or above tau_hi "
        "kept without a test, below tau_lo dropped without a test, the rest tested against the six frustum planes by their "
        "bounding spheres; the kept transforms written) / the same sum for the baseline (a CPU bounding-sphere test of every "
        "instance against the six frustum planes; the kept transforms written) < 1, and the upper end of its 95 % bootstrap "
        "CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Only the "
        "cull pass is timed: the instanced draw lies outside the timed region and is reported only. The network's inference is "
        "timed per view and reported beside the saving (inference_ns and gap_ns); a PASS whose inference exceeds the saving is "
        "marked unearned as a saving. Per tier, a pooled A/A control (the baseline timed twice) "
        "must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also "
        "INCOMPLETE if a tier has fewer than 3 meshes, the machine is not the RTX 3080 laptop on AC power, or the network's "
        "output is degenerate (the network-must-decide guard). Image quality, correctness (instances wrongly dropped, hole "
        "share, measurable only as the frustum-level wrong-drop share here), the instances drawn and the constant and distance "
        "ablations are reported only; an ablation at least as fast as the baseline is marked unearned.")
DECLARED = ("REDESIGNED 2026-11-13 (owner round 51, item 5), tagged [ambigious] [need revision]; the owner confirms it before "
            "any run (plan_instance_culling.md section 2)")

UNITS_EXPECTED = 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_baseline", "<", 1.0), Criterion("ci_upper_vs_baseline", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="a CPU bounding-sphere frustum test of every instance, the kept transforms written (the usual engine technique), "
             "timed in the same rounds on the same held-out far cap views; only the cull pass is timed",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (per-instance culling network's cull pass) / (sphere test of every instance), CPU time only, each mesh "
          "with its own instance scene, with a percentile CI from resampling the shared cap directions jointly across the "
          "tier's meshes (10000, seed 20261109); the tier's pooled A/A control (baseline_b / baseline, the same statistic) is "
          "read before the gate; the instances drawn, the tests run, the hole and wrong-drop shares and the constant and "
          "distance ablations are reported, never gated")

# -- constants shared with the C++ tool (passed on its command line by the flow; one source of truth) ----------------------

NEAR = 0.1
FAR = 500.0
ASPECT = 1.0
UP = (0.0, 1.0, 0.0)
# Bounding-sphere radius of the unit cube the scene stands for (sqrt(3) / 2 of a unit-edge cube), scaled per instance.
UNIT_RADIUS = math.sqrt(3.0) / 2.0
BUDGET_VISIBLE_LO = 0.001
BUDGET_HIDDEN_HI = 0.01
CONSTANT_KEEP = 0.5


# -- per-mesh instance scene (fixed seeds per mesh; repo rule 9) --------------------------------------------------------------

def mesh_seed(base: int, mesh: str) -> int:
    """A deterministic seed per mesh name: the base seed plus a CRC of the name. Different meshes get different scenes."""
    return int(base) + zlib.crc32(mesh.encode("utf-8")) % 1000003


def split_scene(rig_centre: Sequence[float], unit_radius: float, seed: int, count: int = 1024,
                extent_units: float = 4.0) -> Dict[str, np.ndarray]:
    """One mesh's instance scene, placed from the mesh's own bounds: centres within `extent_units` mesh radii of its rig
    centre horizontally and within half of that vertically; scale in [0.5, 1.5] mesh units; bounding-sphere radius
    UNIT_RADIUS x scale x unit_radius. Deterministic for a fixed seed. Returns float64 arrays: centres (count, 3), scale
    (count,), radius (count,)."""
    radius_unit = float(unit_radius)
    if not (np.isfinite(radius_unit) and radius_unit > 0.0):
        raise ValueError(f"unit_radius must be a positive number, got {unit_radius!r}")
    rig = np.asarray(rig_centre, np.float64).reshape(3)
    rng = np.random.default_rng(int(seed))
    offsets = np.empty((count, 3), np.float64)
    offsets[:, 0] = rng.uniform(-extent_units, extent_units, count)
    offsets[:, 1] = rng.uniform(-0.5 * extent_units, 0.5 * extent_units, count)
    offsets[:, 2] = rng.uniform(-extent_units, extent_units, count)
    centres = rig[None, :] + offsets * radius_unit
    scale = rng.uniform(0.5, 1.5, count)
    radius = UNIT_RADIUS * scale * radius_unit
    return {"centres": centres, "scale": scale, "radius": radius}


# -- matrices and frustum (math convention, column vectors, OpenGL depth range) --------------------------------------------

def look_at(eye: np.ndarray, target: np.ndarray, up: Sequence[float] = UP) -> np.ndarray:
    """The 4x4 view matrix (math convention): rows are the camera axes, the last column carries the translation."""
    eye = np.asarray(eye, np.float64)
    f = np.asarray(target, np.float64) - eye
    f = f / np.linalg.norm(f)
    s = np.cross(f, np.asarray(up, np.float64))
    s = s / np.linalg.norm(s)
    u = np.cross(s, f)
    m = np.eye(4)
    m[0, :3], m[1, :3], m[2, :3] = s, u, -f
    m[:3, 3] = -m[:3, :3] @ eye
    return m


def perspective(fovy_deg: float, aspect: float, near: float, far: float) -> np.ndarray:
    """The 4x4 projection matrix (math convention, clip z in -w..w as OpenGL)."""
    t = 1.0 / np.tan(np.radians(fovy_deg) / 2.0)
    m = np.zeros((4, 4))
    m[0, 0] = t / aspect
    m[1, 1] = t
    m[2, 2] = (far + near) / (near - far)
    m[2, 3] = 2.0 * far * near / (near - far)
    m[3, 2] = -1.0
    return m


def frustum_planes(clip: np.ndarray) -> np.ndarray:
    """Six planes (6, 4) from the clip matrix P @ V: rows r3 + r0, r3 - r0, r3 + r1, r3 - r1, r3 + r2, r3 - r2, each
    normalised on its xyz part. A point p is inside a plane when n . p + d >= 0."""
    m = np.asarray(clip, np.float64)
    planes = np.stack([m[3] + m[0], m[3] - m[0], m[3] + m[1], m[3] - m[1], m[3] + m[2], m[3] - m[2]])
    norms = np.linalg.norm(planes[:, :3], axis=1)
    if np.any(norms == 0.0):
        raise ValueError("degenerate frustum plane")
    return planes / norms[:, None]


def pose_planes(eye: Sequence[float], target: Sequence[float], fovy_deg: float, aspect: float = ASPECT, near: float = NEAR,
                far: float = FAR) -> np.ndarray:
    """The six frustum planes of one camera pose, built exactly as the C++ tool builds them."""
    return frustum_planes(perspective(float(fovy_deg), aspect, near, far) @ look_at(eye, target))


def sphere_visible(planes: np.ndarray, centres: np.ndarray, radii: np.ndarray) -> np.ndarray:
    """The baseline test: bool (I,) true when the bounding sphere is not wholly outside any plane."""
    d = np.asarray(centres, np.float64) @ planes[:, :3].T + planes[:, 3]  # (I, 6)
    return np.all(d >= -np.asarray(radii, np.float64)[:, None], axis=1)


def frustum_labels(eyes: np.ndarray, targets: np.ndarray, fovy: np.ndarray, centres: np.ndarray,
                   radii: np.ndarray) -> np.ndarray:
    """Visibility labels (poses, I) in {0, 1}: 1 when the instance's sphere passes the frustum test from the pose. Frustum
    only, no occlusion: the network and the baseline then decide the same question, so a wrong drop is the network's error."""
    eyes = np.asarray(eyes, np.float64)
    targets = np.asarray(targets, np.float64)
    fovy = np.asarray(fovy, np.float64)
    out = np.zeros((len(eyes), len(centres)), np.uint8)
    for v in range(len(eyes)):
        out[v] = sphere_visible(pose_planes(eyes[v], targets[v], fovy[v]), centres, radii)
    return out


# -- the threshold band (plan section 3) ------------------------------------------------------------------------------------

def choose_band(probs: np.ndarray, labels: np.ndarray, budget_visible_lo: float = BUDGET_VISIBLE_LO,
                budget_hidden_hi: float = BUDGET_HIDDEN_HI) -> Tuple[float, float]:
    """(tau_lo, tau_hi) from probabilities (poses, I) and visibility labels (poses, I) in {0, 1}.
    tau_lo: at most `budget_visible_lo` of the visible instances have keep_prob below it.
    tau_hi: at most `budget_hidden_hi` of the hidden instances have keep_prob above it.
    Raises ValueError when a class is empty or the band is inverted (tau_lo > tau_hi)."""
    p = np.asarray(probs, np.float64).ravel()
    y = np.asarray(labels).ravel() > 0.5
    if p.shape != y.shape:
        raise ValueError("probs and labels differ in size")
    vis, hid = p[y], p[~y]
    if vis.size == 0 or hid.size == 0:
        raise ValueError("calibration needs both visible and hidden instances")
    tau_lo = float(np.quantile(vis, budget_visible_lo, method="lower"))
    tau_hi = float(np.quantile(hid, 1.0 - budget_hidden_hi, method="higher"))
    if tau_lo > tau_hi:
        raise ValueError(f"band inverted: tau_lo {tau_lo} > tau_hi {tau_hi}")
    return tau_lo, tau_hi


# -- the per-view rule of the network arm (plan section 3) ------------------------------------------------------------------

def keep_split(keep_prob: np.ndarray, tau_lo: float, tau_hi: float) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(draw_now, drop, test) bool arrays: keep_prob at or above tau_hi is drawn without a test, below tau_lo is dropped
    without a test, the rest are tested. The three are disjoint and cover every instance."""
    p = np.asarray(keep_prob, np.float64)
    draw_now = p >= tau_hi
    drop = p < tau_lo
    test = ~(draw_now | drop)
    return draw_now, drop, test


def learned_draw(keep_prob: np.ndarray, planes: np.ndarray, centres: np.ndarray, radii: np.ndarray,
                 tau_lo: float, tau_hi: float) -> Tuple[np.ndarray, int]:
    """(drawn bool (I,), tests run) for the network arm of one view: draw_now is drawn, drop is not, the tested ones are drawn
    when their sphere passes the frustum test. The tested count is what the CPU pays for."""
    draw_now, _drop, test = keep_split(keep_prob, tau_lo, tau_hi)
    passed = np.zeros(test.shape, bool)
    if np.any(test):
        passed[test] = sphere_visible(planes, np.asarray(centres)[test], np.asarray(radii)[test])
    return draw_now | passed, int(np.count_nonzero(test))


def constant_keep(views: int, instances: int, value: float = CONSTANT_KEEP) -> np.ndarray:
    """Ablation: the network replaced by a constant. With the band (0, 1) of its arm every instance is tested, so the arm
    is the baseline's work plus the keep rule's overhead: a no-decision reference."""
    return np.full((views, instances), value, np.float32)


def distance_keep(eyes: np.ndarray, centres: np.ndarray) -> np.ndarray:
    """Ablation: the network replaced by a distance rule. Per view, keep = 1 - d / d_max, d the eye-to-centre distance and
    d_max the largest such distance of that view (near instances score high, far ones low). Band from calibration."""
    eyes = np.asarray(eyes, np.float64).reshape(-1, 3)
    c = np.asarray(centres, np.float64)
    d = np.linalg.norm(c[None, :, :] - eyes[:, None, :], axis=2)  # (views, I)
    dmax = np.maximum(d.max(axis=1, keepdims=True), 1e-12)
    return (1.0 - d / dmax).astype(np.float32)


# -- shared directions (the same cap directions for every mesh) -------------------------------------------------------------

def shared_view_order(mesh_direction_ids: Sequence[int], shared_direction_ids: Sequence[int]) -> List[int]:
    """Positions in one mesh's cap-view list, in the order of the shared directions. ValueError when the mesh lacks one."""
    pos = {int(d): k for k, d in enumerate(mesh_direction_ids)}
    missing = [int(d) for d in shared_direction_ids if int(d) not in pos]
    if missing:
        raise ValueError(f"the mesh lacks direction ids {missing[:5]}")
    return [pos[int(d)] for d in shared_direction_ids]


# -- network-must-decide guards (owner round 51, item 3) --------------------------------------------------------------------

def network_guard(probs: np.ndarray, tau_lo: float, tau_hi: float, drawn_learned: np.ndarray, tests_learned: np.ndarray,
                  instances: int) -> List[str]:
    """Reasons the learned arm made no real decision (empty when it did). The per-view columns are the tool's CSV columns
    instances_drawn and tests_run of the learned arm, one value per view.
    - the band collapsed (tau_lo >= tau_hi): nothing is ever tested, the network decides every instance alone;
    - the output is the same on every view;
    - it keeps or drops everything: on every view all instances or none are drawn without a test;
    - it made no choice: every instance is tested on every view, or no instance is tested on any view;
    A drawn count equal to the baseline's is not a fault (a correct network can draw the same set): no such rule."""
    reasons: List[str] = []
    p = np.asarray(probs, np.float64)
    if tau_lo >= tau_hi:
        reasons.append(f"band collapsed (tau_lo {tau_lo} >= tau_hi {tau_hi}), no instance is ever tested")
    if p.shape[0] > 1 and np.all(np.ptp(p, axis=0) == 0.0):
        reasons.append("the output is the same on every view")
    drawn = np.asarray(drawn_learned, np.int64)
    tests = np.asarray(tests_learned, np.int64)
    if np.all((drawn == 0) | (drawn == instances)):
        reasons.append("it keeps or drops everything on every view")
    if np.all(tests == instances):
        reasons.append("every instance is tested on every view (no decision)")
    if np.all(tests == 0):
        reasons.append("no instance is tested on any view (the network decides everything alone)")
    return reasons


def baseline_guard(drawn_baseline: np.ndarray, instances: int) -> List[str]:
    """Reasons the baseline does no work at the timed poses (empty when it culls something on some view)."""
    if np.all(np.asarray(drawn_baseline, np.int64) == instances):
        return ["the baseline culls nothing on every timed view, so the comparison measures no culling"]
    return []


# -- statistics ------------------------------------------------------------------------------------------------------------

def pooled_ratio(learned_sum: float, baseline_sum: float) -> float:
    """Pooled sum of the learned arm over the pooled sum of the baseline, both over the same views."""
    if not (np.isfinite(learned_sum) and np.isfinite(baseline_sum)) or baseline_sum <= 0.0:
        raise ValueError("pooled sums must be finite and the baseline positive")
    return float(learned_sum) / float(baseline_sum)


def split_bootstrap_draws(directions: int, resamples: int = 10000, seed: int = 20261109) -> np.ndarray:
    """(resamples, directions) direction positions drawn with replacement (the same rule as idea 56's split_bootstrap_draws,
    seed 20261109). The draws are shared by every mesh of a tier, so each resample resamples the directions jointly."""
    if directions < 1 or resamples < 1:
        raise ValueError(f"cannot bootstrap {directions} directions {resamples} times")
    return np.random.default_rng(seed).integers(0, directions, size=(resamples, directions))


def wrong_drops(keep_prob: np.ndarray, planes: np.ndarray, centres: np.ndarray, radii: np.ndarray, tau_lo: float,
                tau_hi: float) -> Tuple[int, int]:
    """(visible instances, visible instances the network arm drops) for one view. A drop is the keep rule's drop (keep_prob
    below tau_lo) or a tested instance whose sphere fails the test; a visible instance that is dropped is a wrong drop.
    Frustum-level only: the hole share on the image is not measured by this idea."""
    visible = sphere_visible(planes, centres, radii)
    drawn, _tests = learned_draw(keep_prob, planes, centres, radii, tau_lo, tau_hi)
    return int(np.count_nonzero(visible)), int(np.count_nonzero(visible & ~drawn))


def aa_ok(half_width: float, ratio: float, half_width_max: float = 0.005, ratio_max: float = 0.0025) -> bool:
    """The pooled A/A control: CI half-width at most 0.5 % and the ratio within 0.25 % of 1."""
    return bool(half_width <= half_width_max and abs(ratio - 1.0) <= ratio_max)


# -- the tool's CSV contract (PREFIX_instancing.csv, plan section 3) --------------------------------------------------------

CSV_COLUMNS = ("view", "arm", "instances_drawn", "tests_run", "cull_ns_median", "cull_ns_min")
HEADER_KEYS = ("ac_power", "cpu", "order_seed", "warmup", "repeats", "batch", "near", "far", "aspect", "instances", "views")


def parse_header(line: str) -> Dict[str, str]:
    """The tool's first line, '# key=value key=value ...', as a dict. Raises ValueError when a key is missing."""
    if not line.startswith("#"):
        raise ValueError("the tool's CSV must start with a '#' header line")
    out: Dict[str, str] = {}
    for tok in line[1:].split():
        if "=" not in tok:
            raise ValueError(f"header token {tok!r} is not key=value")
        k, v = tok.split("=", 1)
        out[k] = v
    missing = [k for k in HEADER_KEYS if k not in out]
    if missing:
        raise ValueError(f"header lacks {missing}")
    return out


def check_csv(header: Sequence[str], rows: Sequence[Mapping[str, str]], instances: Optional[int] = None) -> None:
    """Raises ValueError unless the header is CSV_COLUMNS, every row has finite positive times with cull_ns_min at most
    cull_ns_median, counts within 0..instances, and the baseline arms test every instance."""
    if tuple(header) != CSV_COLUMNS:
        raise ValueError(f"header {tuple(header)} is not {CSV_COLUMNS}")
    for r in rows:
        for col in ("cull_ns_median", "cull_ns_min"):
            v = float(r[col])
            if not np.isfinite(v) or v <= 0.0:
                raise ValueError(f"{col} is {v} in view {r['view']} arm {r['arm']}")
        if float(r["cull_ns_min"]) > float(r["cull_ns_median"]):
            raise ValueError(f"cull_ns_min above the median in view {r['view']} arm {r['arm']}")
        drawn, tests = int(r["instances_drawn"]), int(r["tests_run"])
        if drawn < 0 or tests < 0:
            raise ValueError(f"negative count in view {r['view']} arm {r['arm']}")
        if instances is not None:
            if drawn > instances or tests > instances:
                raise ValueError(f"count above {instances} in view {r['view']} arm {r['arm']}")
        if r["arm"].startswith("baseline") and instances is not None and tests != instances:
            raise ValueError(f"baseline arm {r['arm']} tested {tests} of {instances} in view {r['view']}")


# Rule-9 lint (random draws only inside split_*/train_* functions, 2026-11-14): the joint direction resamples, named as ideas 100 and 102 name theirs; the old name stays an alias.
bootstrap_draws = split_bootstrap_draws

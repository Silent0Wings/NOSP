"""Idea 179: the native tool on tiny cases (seconds). Skipped when the tool is not built.

    self-check        the tool's own synthetic check: GPU scores against the CPU reference, drawn sets, the zone cache,
                      the fallbacks, the stored mask, the table rule (0 failures)
    tiny end to end   a tiny OBJ written here -> the tool's labels -> a model written by scripts/field_core.py -> the tool
                      reads it and its GPU scores equal the CPU reference; a model for other units is refused
No timing, no flow, no real mesh."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import field_core as FC  # noqa: E402

TOOL = REPO / "build-variants" / "x179" / "bin" / "nosp_x179_curved_field.exe"
pytestmark = pytest.mark.skipif(not TOOL.is_file(), reason="build the tool first (cpp/build_tool.bat)")
ENV = dict(os.environ, NvOptimusEnablement="1", AmdPowerXpressRequestHighPerformance="1")


def _run(args, ok=(0,)):
    proc = subprocess.run([str(TOOL), *[str(a) for a in args]], capture_output=True, text=True, env=ENV, timeout=120)
    assert proc.returncode in ok, proc.stdout + proc.stderr
    return proc


def _kv(line: str):
    return dict(tok.split("=", 1) for tok in line.split()[1:] if "=" in tok)


def test_the_tools_self_check_reads_zero_failures():
    out = _run(["--mode", "selfcheck"]).stdout
    result = [ln for ln in out.splitlines() if ln.startswith("SELFCHECK_RESULT")]
    assert result == ["SELFCHECK_RESULT failures=0"], out
    names = {_kv(ln)["name"] for ln in out.splitlines() if ln.startswith("SELFCHECK name=")}
    for needed in ("gpu_vs_cpu_atlas", "gpu_vs_cpu_one_set", "gpu_vs_cpu_hyper", "zone_cache_rescorings",
                   "cached_nocache_cpu_compute_vertex_lists_equal", "vertex_pass_available", "fallback_outside_shells", "fallback_no_model",
                   "mask_pass_equals_bits", "table_key_rule", "blend_at_anchor"):
        assert needed in names, needed
    checks = [_kv(ln) for ln in out.splitlines() if ln.startswith("FIELD_CHECK")]
    assert len(checks) == 3 and all(c["ok"] == "1" and c["teeth"] == "1" and c["differing_units"] == "0" for c in checks)
    assert all(c["vertex_pass"] == "1" and c["vertex_pass_differing"] == "0" for c in checks)
    assert all(float(c["max_abs_err"]) <= 1e-3 for c in checks)


def _write_sphere_obj(path: Path, slices: int = 24, stacks: int = 12) -> None:
    lines = []
    for j in range(stacks + 1):
        th = np.pi * j / stacks
        for i in range(slices):
            ph = 2.0 * np.pi * i / slices
            lines.append(f"v {np.sin(th) * np.cos(ph):.6f} {np.cos(th):.6f} {np.sin(th) * np.sin(ph):.6f}")
    for j in range(stacks):
        for i in range(slices):
            a, b = j * slices + i + 1, j * slices + (i + 1) % slices + 1
            c, d = a + slices, b + slices
            if j != 0:
                lines.append(f"f {a} {b} {d}")
            if j != stacks - 1:
                lines.append(f"f {a} {d} {c}")
    path.write_text("\n".join(lines) + "\n", encoding="ascii")


def test_tiny_end_to_end_labels_then_a_python_model_scored_by_the_tool(tmp_path):
    obj = tmp_path / "sphere.obj"
    _write_sphere_obj(obj)
    common = ["--mesh", obj, "--cluster", 16, "--width", 256, "--height", 256]
    info = __import__("json").loads(_run(["--mode", "info", *common]).stdout.strip().splitlines()[-1])
    assert info["units"] > 8 and info["triangles"] == 24 * 12 * 2 - 2 * 24
    centre, radius = info["centre"], info["radius"]
    eyes = FC.split_shell_views(12, [3.0], centre, radius, 5)
    views = FC.write_views_csv(tmp_path / "views.csv", eyes, centre, 45.0)
    _run(["--mode", "labels", *common, "--poses", views, "--out", tmp_path / "lab"])
    lab = FC.read_labels(tmp_path / "lab", eyes)
    assert lab.pixels.shape == (12, info["units"]) and int(lab.units["tri_count"].sum()) == info["triangles"]
    # A convex mesh: a unit facing the camera has pixels; a unit with pixels is facing.
    assert lab.visible().any() and not (lab.visible() & ~lab.front_facing()).any()
    assert 0.2 < lab.visible().mean() < 0.7  # a third to a half of a sphere's units are seen from 3 radii

    rng = np.random.default_rng(3)
    rff = FC.train_sample_rff(32, 0.5, 0.5, 0.5, 2026)
    omega, rho = FC.view_terms(eyes, centre, radius)
    model = FC.FieldModel(FC.KIND_ATLAS, rff, 0.05, np.asarray(centre), float(radius), int(info["units"]),
                          FC.units_hash(lab.points), 0.25, float(rho.min()), float(rho.max()))
    model.anchors = eyes.astype(np.float32)
    model.weights = np.concatenate([np.ones((12, 1)), np.zeros((12, 1)), rng.normal(0, 0.2, (12, 32))], axis=1).astype(np.float32)
    path = FC.write_field(tmp_path / "atlas.x179f.bin", model)
    line = [ln for ln in _run(["--mode", "check", *common, "--poses", views, "--model", path]).stdout.splitlines()
            if ln.startswith("FIELD_CHECK")]
    assert len(line) == 1
    kv = _kv(line[0])
    assert kv["ok"] == "1" and kv["differing_units"] == "0" and kv["views"] == "12" and kv["fallback_views"] == "0"
    assert float(kv["max_abs_err"]) <= 1e-3 and kv["K"] == "12" and kv["D"] == "32"

    # A model made for other units is refused (the arm would fall back to the whole mesh).
    model.units_crc ^= 1
    other = FC.write_field(tmp_path / "other.x179f.bin", model)
    bad = _run(["--mode", "check", *common, "--poses", views, "--model", other], ok=(1,)).stdout
    assert "ok=0" in bad and "other units" in bad

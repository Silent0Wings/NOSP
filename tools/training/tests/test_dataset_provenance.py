"""
Tests for the dataset provenance sidecar Python mirror (nosp_schema.py).

Backlog `bunny-ground-truth-dataset` (plan_bunny_ground_truth_dataset.md §5):
  I  loader_reads_sidecar          -- C++-written sidecar loads; CRC == header CRC
  I  cxx_key_order_matches_mirror  -- the C++ key set/order is exactly PROVENANCE_KEYS
  N  loader_rejects_missing_sidecar / _crc_mismatch / _unknown_key / _missing_key /
     _incomplete_collection
  G  in_memory_scene_is_not_canonical
  G  canonical_dataset_is_bunny    -- the canonical artifact, when present, IS the bunny
                                      (absent -> skip; present-but-wrong -> FAIL)
"""

from __future__ import annotations

import json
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
    BUNNY_SHA256,
    BUNNY_TRIANGLE_COUNT,
    DATASET_RECORD_DTYPE,
    PROVENANCE_KEYS,
    PROVENANCE_KEYS_BY_VERSION,
    PROVENANCE_KEYS_V1,
    PROVENANCE_KEYS_V2,
    PROVENANCE_KEYS_V3,
    PROVENANCE_V3_DEFAULTS,
    pose_quat_convention,
    ProvenanceError,
    load_nosp_dataset,
    load_nosp_dataset_with_provenance,
    load_provenance,
    provenance_path,
    require_canonical_bunny,
    write_nosp_dataset,
)

DATAGEN_CANDIDATES = [
    REPO_ROOT / "build" / "bin" / "nosp_datagen.exe",
    REPO_ROOT / "build" / "bin" / "nosp_datagen",
]
CANONICAL_BUNNY_DATASET = REPO_ROOT / ".ignore" / "benchmark_results" / "bunny_dataset_5000.nospds"


def _datagen() -> Path | None:
    for c in DATAGEN_CANDIDATES:
        if c.is_file():
            return c
    return None


@pytest.fixture(scope="module")
def cxx_dataset(tmp_path_factory) -> Path:
    """A 2-view bunny dataset written by the real nosp_datagen CLI."""
    exe = _datagen()
    if exe is None:
        pytest.skip("nosp_datagen not built (build/bin); C++ parity tests need it")
    out = tmp_path_factory.mktemp("prov") / "cxx.nospds"
    proc = subprocess.run(
        [str(exe), "--views", "2", "--rays", "16", "--threads", "1", "--out", str(out)],
        cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=600)
    assert proc.returncode == 0, proc.stderr
    return out


def _fixture_dataset(tmp_path: Path, n: int = 3) -> Path:
    recs = np.zeros(n, dtype=DATASET_RECORD_DTYPE)
    recs["pose"]["viewpointId"] = np.arange(n, dtype=np.uint32)
    recs["bestT"] = 0.5
    path = tmp_path / "fixture.nospds"
    write_nosp_dataset(path, recs)
    return path


def _sidecar_for(path: Path, format_version: int = 1, **overrides) -> dict:
    """A minimal valid sidecar for `format_version` (1 or 2): exactly that
    version's closed key set, so it round-trips through load_provenance
    without spurious "unknown key" errors from the OTHER version's keys."""
    header, _ = load_nosp_dataset(path)
    prov = {k: 0 for k in PROVENANCE_KEYS_BY_VERSION[format_version]}
    prov.update({
        "format": "nosp-dataset-provenance",
        "format_version": format_version,
        "complete": True,
        "tool": "test",
        "build_git_commit": "unknown",
        "scene_source": "file",
        "mesh_path": "external/3d/bunny.obj.txt",
        "mesh_sha256": BUNNY_SHA256,
        "scene_geometry_sha256": "a" * 64,
        "triangle_count": BUNNY_TRIANGLE_COUNT,
        "record_count": header.record_count,
        "payload_crc32": f"0x{header.payload_crc32:08X}",
    })
    if format_version >= 2:
        prov.update({"radius_mode": "fixed", "radius_absolute": False,
                     "radius_scales_csv": "", "radius_min": 0.0, "radius_max": 0.0,
                     "radius_seed": 0})
    if format_version >= 3:
        prov.update(PROVENANCE_V3_DEFAULTS)
    prov.update(overrides)
    return prov


def _write_sidecar(path: Path, prov: dict) -> None:
    provenance_path(path).write_text(json.dumps(prov, indent=2), encoding="utf-8")


# --- C++ parity ---------------------------------------------------------------

def test_loader_reads_sidecar(cxx_dataset):
    header, records, prov = load_nosp_dataset_with_provenance(cxx_dataset)
    assert len(records) == 2
    assert prov["payload_crc32_int"] == header.payload_crc32
    assert prov["record_count"] == header.record_count
    require_canonical_bunny(prov)  # the CLI collects on the bunny by default
    assert prov["tool"] == "nosp_datagen"
    assert len(prov["scene_geometry_sha256"]) == 64


def test_cxx_key_order_matches_mirror(cxx_dataset):
    raw = json.loads(provenance_path(cxx_dataset).read_text(encoding="utf-8"))
    assert tuple(raw.keys()) == PROVENANCE_KEYS_V3  # nosp_datagen now writes v3
    assert PROVENANCE_KEYS == PROVENANCE_KEYS_V3     # the "current version" alias agrees
    assert raw["pose_quat_convention"] == "direction_yaw_pitch"  # owner decision 2026-10-15


def test_v1_sidecar_still_loads_as_fixed(tmp_path):
    # multi-distance-orbit-sampling.md §1.2: a v1 sidecar (no radius_* keys)
    # must still load; downstream code treats a missing radius_mode as fixed.
    path = _fixture_dataset(tmp_path)
    _write_sidecar(path, _sidecar_for(path, format_version=1))
    prov = load_provenance(path)
    assert prov["format_version"] == 1
    assert "radius_mode" not in prov
    assert prov.get("radius_mode", "fixed") == "fixed"


def test_v2_sidecar_with_radius_mode_loads(tmp_path):
    path = _fixture_dataset(tmp_path)
    _write_sidecar(path, _sidecar_for(path, format_version=2, radius_mode="shells",
                                      radius_scales_csv="0.5,1,2"))
    prov = load_provenance(path)
    assert prov["format_version"] == 2
    assert prov["radius_mode"] == "shells"
    assert prov["radius_scales_csv"] == "0.5,1,2"


def test_v1_sidecar_rejects_v2_keys(tmp_path):
    path = _fixture_dataset(tmp_path)
    prov = _sidecar_for(path, format_version=1)
    prov["radius_mode"] = "fixed"  # a v2-only key smuggled into a v1 file
    _write_sidecar(path, prov)
    with pytest.raises(ProvenanceError, match="unknown"):
        load_provenance(path)


# --- negative -----------------------------------------------------------------

def test_loader_rejects_missing_sidecar(tmp_path):
    path = _fixture_dataset(tmp_path)
    with pytest.raises(ProvenanceError, match="missing"):
        load_nosp_dataset_with_provenance(path)


def test_loader_rejects_crc_mismatch(tmp_path):
    path = _fixture_dataset(tmp_path)
    _write_sidecar(path, _sidecar_for(path, payload_crc32="0xDEADBEEF"))
    with pytest.raises(ProvenanceError, match="payload_crc32"):
        load_nosp_dataset_with_provenance(path)


def test_loader_rejects_unknown_key(tmp_path):
    path = _fixture_dataset(tmp_path)
    prov = _sidecar_for(path)
    prov["surprise"] = 1
    _write_sidecar(path, prov)
    with pytest.raises(ProvenanceError, match="unknown"):
        load_provenance(path)


def test_loader_rejects_missing_key(tmp_path):
    path = _fixture_dataset(tmp_path)
    prov = _sidecar_for(path)
    del prov["mesh_sha256"]
    _write_sidecar(path, prov)
    with pytest.raises(ProvenanceError, match="mesh_sha256"):
        load_provenance(path)


def test_loader_rejects_incomplete_collection(tmp_path):
    path = _fixture_dataset(tmp_path)
    _write_sidecar(path, _sidecar_for(path, complete=False))
    with pytest.raises(ProvenanceError, match="complete"):
        load_provenance(path)


def test_valid_fixture_sidecar_loads(tmp_path):
    path = _fixture_dataset(tmp_path)
    _write_sidecar(path, _sidecar_for(path))
    _, _, prov = load_nosp_dataset_with_provenance(path)
    require_canonical_bunny(prov)


# --- anti-gaming --------------------------------------------------------------

def test_in_memory_scene_is_not_canonical(tmp_path):
    path = _fixture_dataset(tmp_path)
    _write_sidecar(path, _sidecar_for(path, scene_source="in-memory", mesh_sha256=""))
    prov = load_provenance(path)
    with pytest.raises(ProvenanceError, match="in-memory"):
        require_canonical_bunny(prov)


def test_wrong_mesh_is_not_canonical(tmp_path):
    path = _fixture_dataset(tmp_path)
    _write_sidecar(path, _sidecar_for(path, mesh_sha256="0" * 64))
    with pytest.raises(ProvenanceError, match="not the canonical bunny"):
        require_canonical_bunny(load_provenance(path))


def test_canonical_dataset_is_bunny():
    if not CANONICAL_BUNNY_DATASET.is_file():
        pytest.skip(f"{CANONICAL_BUNNY_DATASET.name} not generated yet")
    header, _, prov = load_nosp_dataset_with_provenance(CANONICAL_BUNNY_DATASET)
    require_canonical_bunny(prov)
    assert header.record_count == 5000


# --- provenance v3 (provenance-v3-key-set, 2026-10-15) --------------------------

def test_v2_sidecar_reads_as_direction_yaw_pitch(tmp_path):
    path = _fixture_dataset(tmp_path)
    _write_sidecar(path, _sidecar_for(path, format_version=2))
    prov = load_provenance(path)
    assert prov["format_version"] == 2
    assert "pose_quat_convention" not in prov
    assert pose_quat_convention(prov) == "direction_yaw_pitch"


def test_v3_sidecar_with_basis_loads(tmp_path):
    path = _fixture_dataset(tmp_path)
    _write_sidecar(path, _sidecar_for(path, format_version=3, pose_quat_convention="basis",
                                      orbit_roll_deg=90.0))
    prov = load_provenance(path)
    assert prov["format_version"] == 3
    assert pose_quat_convention(prov) == "basis"


def test_v2_sidecar_rejects_v3_keys(tmp_path):
    path = _fixture_dataset(tmp_path)
    prov = _sidecar_for(path, format_version=2)
    prov["pose_quat_convention"] = "basis"  # a v3-only key smuggled into a v2 file
    _write_sidecar(path, prov)
    with pytest.raises(ProvenanceError):
        load_provenance(path)


def test_mixed_conventions_are_refused(tmp_path):
    from nosp_schema import require_single_pose_convention
    legacy = {"format_version": 2}
    basis = {"format_version": 3, "pose_quat_convention": "basis"}
    assert require_single_pose_convention([legacy, dict(legacy)]) == "direction_yaw_pitch"
    with pytest.raises(ProvenanceError, match="different pose quaternion conventions"):
        require_single_pose_convention([legacy, basis])


def test_prepare_refuses_unexpected_convention(tmp_path):
    from dataset_preprocessor import prepare
    path = _fixture_dataset(tmp_path)
    _write_sidecar(path, _sidecar_for(path, format_version=3, pose_quat_convention="basis"))
    with pytest.raises(ProvenanceError, match="pose_quat_convention"):
        prepare(path)


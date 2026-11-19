"""Tests of the scene layout (idea 166). Synthetic pools run in milliseconds; the real pool test reads idea 95's nine
merged meshes by path and checks their sha256 (about 10 s)."""
import copy

import numpy as np
import pytest

import scene_layout as L


def synthetic_pool():
    """Nine fake meshes with the same fields as the real pool (box of 2 r x 1 x 2 r, rig at its middle)."""
    pool = {}
    for k, name in enumerate(L.POOL):
        r = 1.0 + 0.25 * k
        pool[name] = {"path": f"fake/{name}.obj", "sha256": "0" * 64, "triangles": 100_000 + 1000 * k,
                      "rig_centre": [0.0, 0.5, 0.0], "unit_radius": 4.0,
                      "box_min": [-r, 0.0, -r], "box_max": [r, 1.0 + 0.1 * k, r], "radius": r * 1.2}
    return pool


@pytest.fixture(scope="module")
def pool():
    return synthetic_pool()


def test_sizes_are_10_40_160():
    assert [L.SIZES[s][0] for s in ("S10", "S40", "S160")] == [10, 40, 160]
    for name, (n, rows, cols) in L.SIZES.items():
        assert rows * cols == n


def test_layout_is_deterministic(pool):
    a = L.finish_layout(L.build_layout("S40", pool))
    b = L.finish_layout(L.build_layout("S40", pool))
    assert a == b


def test_seed_changes_the_layout(pool):
    a = L.build_layout("S10", pool, seed=1)
    b = L.build_layout("S10", pool, seed=2)
    assert [o["yaw"] for o in a["objects"]] != [o["yaw"] for o in b["objects"]]


@pytest.mark.parametrize("size", ["S10", "S40", "S160"])
def test_no_overlap_counts_and_balance(pool, size):
    lay = L.finish_layout(L.build_layout(size, pool))
    assert len(lay["objects"]) == L.SIZES[size][0]
    assert L.overlaps(lay["objects"], lay["gap"]) == []
    counts = list(lay["geometry_counts"].values())
    assert sum(counts) == L.SIZES[size][0]
    assert max(counts) - min(counts) <= 1
    assert L.check_layout(lay) == []


def test_triangle_total_is_the_sum_of_the_copies(pool):
    lay = L.build_layout("S10", pool)
    assert lay["triangles_total"] == sum(o["triangles"] for o in lay["objects"])


def test_transform_puts_the_rig_centre_on_the_sphere_centre(pool):
    lay = L.build_layout("S10", pool)
    for o in lay["objects"]:
        M = np.asarray(o["transform"])
        rig = np.asarray(lay["pool"][o["mesh"]]["rig_centre"] + [1.0])
        assert np.allclose((M @ rig)[:3], o["sphere"]["centre"], atol=1e-9)
        # a rotation about the up axis: orthonormal rows, the y axis kept
        assert np.allclose(M[:3, :3] @ M[:3, :3].T, np.eye(3), atol=1e-9)
        assert np.allclose(M[:3, 1], [0.0, 1.0, 0.0], atol=1e-9)


def test_lowest_point_is_on_the_ground(pool):
    lay = L.build_layout("S40", pool)
    for o in lay["objects"]:
        assert abs(o["box_world"]["min"][1]) < 1e-9


def test_grid_cells_match_object_ids(pool):
    lay = L.build_layout("S10", pool)
    for o in lay["objects"]:
        assert o["cell"] == [o["id"] // 5, o["id"] % 5]


def test_check_catches_a_moved_object(pool):
    lay = L.finish_layout(L.build_layout("S10", pool))
    bad = copy.deepcopy(lay)
    bad["objects"][0]["sphere"]["centre"][0] += 0.5
    bad["objects"][1]["sphere"]["centre"] = list(bad["objects"][0]["sphere"]["centre"])
    problems = L.check_layout(bad)
    assert any("sha256" in p for p in problems)
    assert any("overlap" in p for p in problems)


def test_write_and_read_round_trip(pool, tmp_path):
    lay = L.build_layout("S10", pool)
    sha = L.write_layout(lay, tmp_path / "scene.json")
    back = L.read_layout(tmp_path / "scene.json", expect_sha=sha)
    assert back["sha256"] == sha
    with pytest.raises(ValueError):
        L.read_layout(tmp_path / "scene.json", expect_sha="1" * 64)


def test_real_pool_matches_manifest_and_layout_is_sound():
    if not (L.REPO / L.MANIFEST).is_file():
        pytest.skip("idea 95's merged meshes are not present")
    pool = L.load_pool()
    assert sorted(pool) == sorted(L.POOL)
    assert sum(p["triangles"] for p in pool.values()) > 2_000_000
    lay = L.finish_layout(L.build_layout("S10", pool))
    assert L.check_layout(lay) == []
    assert 2_000_000 < lay["triangles_total"] < 2_700_000

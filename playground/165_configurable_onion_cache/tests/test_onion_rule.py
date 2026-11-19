"""Idea 165: the onion cache rule. Run: tools/training/.venv/Scripts/python.exe -m pytest playground/165_configurable_onion_cache/tests -q"""
import json
import math
import os
import sys

import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))

import onion_rule as R  # noqa: E402

RIG = np.zeros(3)
UNIT = 1.0


def rand_dir(rng):
    v = rng.normal(size=3)
    return v / np.linalg.norm(v)


def path_poses(rng, frames=64, amp_deg=4.0):
    """A camera path: a random base direction turned out and back about one axis (the held-view path shape)."""
    base = rand_dir(rng)
    axis = np.cross(base, rand_dir(rng))
    axis /= np.linalg.norm(axis)
    out = []
    for k in range(frames):
        off = math.radians(amp_deg * (1.0 - abs(2.0 * k / frames - 1.0)))
        c, s = math.cos(off), math.sin(off)
        d = base * c + np.cross(axis, base) * s + axis * np.dot(axis, base) * (1 - c)
        out.append(RIG + d * rng.uniform(2.0, 9.0) * UNIT)
    return out


def v2_reference(poses, zone_deg, spo):
    """Idea 149's V2 as written in its tool: one stored eye, reused while inside_ball, else a network run."""
    from onion_rule import inside_ball

    stored, runs, hits = None, 0, 0
    for e in poses:
        if stored is not None and inside_ball(e, stored, RIG, zone_deg, spo):
            hits += 1
        else:
            stored = e
            runs += 1
    return hits, runs


def test_single_anchor_is_149_v2():
    rng = np.random.default_rng(1)
    cfg = R.OnionConfig()  # K=1, zone 2, linear, per view: idea 149's V2
    for _ in range(20):
        poses = path_poses(rng)
        cache = R.OnionCache(cfg, RIG, UNIT)
        hits = runs = 0
        for f, e in enumerate(poses):
            out = cache.step(e, f)
            hits += int(out["hit"])
            runs += out["runs"]
        assert (hits, runs) == v2_reference(poses, 2.0, 2.0)


def naive_k_anchor(poses, K, zone, spo, store="ring"):
    """Reference for K anchors: linear scan in slot order, ring eviction (or LRU), inside_ball as in 149."""
    from onion_rule import inside_ball

    slots = [None] * K
    frame_of = [-1] * K
    used = [-1] * K
    nxt, clock, hits, runs = 0, 0, 0, 0
    for f, e in enumerate(poses):
        found = None
        for s in range(K):
            if slots[s] is not None and inside_ball(e, slots[s], RIG, zone, spo):
                found = s
                break
        clock += 1
        if found is None:
            runs += 1
            empties = [s for s in range(K) if slots[s] is None]
            if empties:
                s = empties[0]
            elif store == "ring":
                s = nxt
                nxt = (nxt + 1) % K
            else:
                s = int(np.argmin(used))
            slots[s] = e
            used[s] = clock
        else:
            hits += 1
            used[found] = clock
    return hits, runs


@pytest.mark.parametrize("K", [1, 4, 16])
@pytest.mark.parametrize("store", ["ring", "lru"])
def test_k_anchor_rule_matches_reference(K, store):
    rng = np.random.default_rng(7 + K)
    for _ in range(6):
        poses = path_poses(rng, frames=96)
        cfg = R.OnionConfig(K=K, zone_deg=2.0, store=store)
        cache = R.OnionCache(cfg, RIG, UNIT)
        hits = runs = 0
        for f, e in enumerate(poses):
            out = cache.step(e, f)
            hits += int(out["hit"])
            runs += out["runs"]
        assert (hits, runs) == naive_k_anchor(poses, K, 2.0, 2.0, store)


def test_more_anchors_never_hit_less_on_a_tour():
    rng = np.random.default_rng(3)
    poses = []
    for _ in range(12):
        poses += path_poses(rng, frames=32)
    hits = {}
    for K in (1, 4, 16):
        cache = R.OnionCache(R.OnionConfig(K=K, protocol="tour"), RIG, UNIT)
        hits[K] = sum(int(cache.step(e, f)["hit"]) for f, e in enumerate(poses))
    assert hits[1] <= hits[4] <= hits[16]


@pytest.mark.parametrize("zone", [1.0, 2.0, 4.0])
@pytest.mark.parametrize("spo", [1.0, 2.0])
@pytest.mark.parametrize("K", [1, 4, 16, 64])
def test_bucketed_lookup_equals_linear_on_random_poses(K, zone, spo):
    """The bucket lookup returns the same anchor (or miss) as the linear scan, on random poses that include
    poses near cell edges and shell edges, with anchors stored along the way."""
    rng = np.random.default_rng(1000 + K)
    lin = R.OnionCache(R.OnionConfig(K=K, zone_deg=zone, shells_per_octave=spo, search="linear"), RIG, UNIT)
    buc = R.OnionCache(R.OnionConfig(K=K, zone_deg=zone, shells_per_octave=spo, search="bucketed"), RIG, UNIT)
    n = 600 if K < 64 else 300
    for f in range(n):
        if f % 3 == 0:
            e = rand_dir(rng) * rng.uniform(1.2, 9.0)
        else:
            # poses within 2 degrees of an edge of the cube-map cells (the cell boundary sits where one axis ties)
            base = rand_dir(rng)
            ax = int(np.argmax(np.abs(base)))
            base[ax] = 0.0
            base /= np.linalg.norm(base)
            e = base * rng.uniform(1.2, 9.0) + rng.normal(scale=0.02, size=3)
        s_lin, l_lin, _ = lin.lookup(e, f)
        s_buc, l_buc, _ = buc.lookup(e, f)
        assert (s_lin, l_lin) == (s_buc, l_buc)
        if s_lin is None:
            lin.store(e, f)
            buc.store(e, f)
        else:
            lin.step(e, f)
            buc.step(e, f)


def test_bucketed_search_compares_fewer_candidates():
    rng = np.random.default_rng(5)
    poses = [rand_dir(rng) * rng.uniform(2, 9) for _ in range(400)]
    cost = {}
    for search in ("linear", "bucketed"):
        cache = R.OnionCache(R.OnionConfig(K=64, search=search), RIG, UNIT)
        cmp_total = 0
        for f, e in enumerate(poses):
            cmp_total += cache.step(e, f)["comparisons"]
        cost[search] = cmp_total
    assert cost["bucketed"] < cost["linear"]


def test_outer_layer_refreshes_by_age():
    cfg = R.OnionConfig(K=1, zone_deg=1.0, outer_zone_deg=4.0, outer_refresh=3)
    cache = R.OnionCache(cfg, RIG, UNIT)
    e0 = np.array([3.0, 0.0, 0.0])
    cache.step(e0, 0)
    near = np.array([3.0 * math.cos(math.radians(1.5)), 3.0 * math.sin(math.radians(1.5)), 0.0])
    assert cache.step(near, 1)["layer"] == "outer"  # outside the inner 1 degree, inside the outer 4
    assert cache.step(e0, 2)["layer"] == "inner"  # the stored list still serves its own position


def test_outer_layer_expires_after_refresh_frames():
    cfg = R.OnionConfig(K=1, zone_deg=1.0, outer_zone_deg=4.0, outer_refresh=2)
    cache = R.OnionCache(cfg, RIG, UNIT)
    cache.step(np.array([3.0, 0.0, 0.0]), 0)
    near = np.array([3.0 * math.cos(math.radians(1.5)), 3.0 * math.sin(math.radians(1.5)), 0.0])
    out = cache.step(near, 2)  # frame 2 - stored frame 0 = 2 >= refresh 2: no outer hit, a network run
    assert out["layer"] is None and out["runs"] == 1


def test_cell_adjacency_is_symmetric_and_connected():
    adj = R.cell_adjacency()
    for c in range(R.CELLS):
        assert adj[c], f"cell {c} has no neighbour"
        for d in adj[c]:
            assert c in adj[d]
    seen, todo = {0}, [0]
    while todo:
        c = todo.pop()
        for d in adj[c]:
            if d not in seen:
                seen.add(d)
                todo.append(d)
    assert len(seen) == R.CELLS


def test_cell_of_covers_24_cells():
    rng = np.random.default_rng(9)
    seen = {R.cell_of(rand_dir(rng)) for _ in range(5000)}
    assert seen == set(range(24))


def test_tour_order_is_a_seeded_permutation():
    ids = list(range(20))
    a = R.split_tour_order(ids, 11)
    assert sorted(a) == ids and a == R.split_tour_order(ids, 11) and a != R.split_tour_order(ids, 12)


def test_slerp_path_endpoints():
    a = np.array([3.0, 0.0, 0.0])
    b = np.array([0.0, 4.0, 0.0])
    p = R.slerp_path(a, b, RIG, 8)
    assert np.allclose(p[0], a) and np.allclose(p[-1], b) and len(p) == 8


def test_tuning_directions_avoid_held_out():
    rng = np.random.default_rng(2)
    held = np.array([rand_dir(rng) for _ in range(108)])
    tune = R.split_tuning_directions(held, 50, seed=165, min_sep_deg=5.0)
    assert tune.shape == (50, 3)
    cos5 = math.cos(math.radians(5.0))
    assert np.all(tune @ held.T < cos5)
    assert np.allclose(np.linalg.norm(tune, axis=1), 1.0)


def test_tuning_guard_refuses_held_out_views():
    g = R.HeldOutGuard([924, 925, 926])
    assert g.tuning_view(10) == 10
    with pytest.raises(PermissionError):
        g.tuning_view(925)


def test_frozen_settings_detect_change(tmp_path):
    p = tmp_path / "frozen.json"
    chosen = {"per_view": R.OnionConfig(K=16, zone_deg=2.0, search="bucketed").to_dict()}
    digest = R.freeze_settings(p, chosen, {"grid_points": 24})
    assert R.verify_frozen(p) == digest
    doc = json.loads(p.read_text(encoding="utf-8"))
    doc["settings"]["chosen"]["per_view"]["K"] = 64
    p.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(ValueError):
        R.verify_frozen(p)


def test_config_validation():
    with pytest.raises(ValueError):
        R.OnionConfig(K=0)
    with pytest.raises(ValueError):
        R.OnionConfig(K=257)
    with pytest.raises(ValueError):
        R.OnionConfig(zone_deg=2.0, outer_zone_deg=1.0, outer_refresh=4)
    with pytest.raises(ValueError):
        R.OnionConfig(outer_refresh=4)
    with pytest.raises(ValueError):
        R.OnionConfig(search="hash")
    with pytest.raises(ValueError):
        R.OnionConfig.from_dict({"K": 1, "zone": 2})


def test_grid_size():
    g = R.grid()
    assert len(g) == 2 * 4 * 3 * 2  # protocols x K x zones x searches

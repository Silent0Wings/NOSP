"""Idea 180: the two-layer cache rule. Fallback equals the winners, the cap is never exceeded, the prefetch works on
steady motion, and the switch-off, the split and the retired anchor behave as written."""
import importlib.util
import math
import os

import numpy as np
import pytest

import paths as PA
import two_layer_rule as R

HERE = os.path.dirname(os.path.abspath(__file__))
RIG = np.array([0.3, 0.1, -0.2])
UNIT = 1.0


def winners_rule():
    """Idea 165's onion_rule.py, loaded by path (read only): the winners' cache."""
    src = os.path.join(HERE, "..", "..", "165_configurable_onion_cache", "scripts", "onion_rule.py")
    spec = importlib.util.spec_from_file_location("x165_onion_rule", src)
    mod = importlib.util.module_from_spec(spec)
    import sys
    sys.modules["x165_onion_rule"] = mod
    spec.loader.exec_module(mod)
    return mod


def turn(speed_deg, frames, radius=5.0, start_deg=0.0):
    out = []
    for k in range(frames):
        a = math.radians(start_deg + speed_deg * k)
        out.append(RIG + radius * np.array([math.cos(a), 0.0, math.sin(a)]))
    return np.asarray(out)


def out_and_back(frames=64, amp=4.0, radius=5.0):
    return np.asarray([RIG + radius * np.array([math.cos(math.radians(PA.path_offset_deg(k, frames, amp))), 0.0,
                                                math.sin(math.radians(PA.path_offset_deg(k, frames, amp)))])
                       for k in range(frames)])


def mixed_paths(seed, n=12):
    rng = np.random.default_rng(seed)
    out = []
    for i in range(n):
        d = rng.normal(size=3)
        e0 = RIG + d / np.linalg.norm(d) * rng.uniform(3.0, 9.0)
        if i % 3 == 0:
            out.append(PA.split_momentum_walk(e0, RIG, 0.4, 64, (seed, i)))
        elif i % 3 == 1:
            out.append(PA.split_no_momentum_walk(e0, RIG, 0.02, 64, (seed, i)))
        else:
            out.append(PA.jumpy().sweep_path(e0, RIG, np.array([0.0, 1.0, 0.0]), 0.7, 64, 16, (seed, i, 0)))
    return out


@pytest.mark.parametrize("K,zone,store,arith", [(1, 2.0, "ring", "float64"), (4, 4.0, "ring", "float64"),
                                                (3, 1.0, "lru", "float64"), (1, 2.0, "ring", "float32")])
def test_layer_2_off_is_the_winners_rule_decision_for_decision(K, zone, store, arith):
    # float32 with K 4 and zone 4 is not compared with idea 165's Python rule: path 6 has a frame on a zone edge, where
    # that rule's np.dot is one float32 step off the tool. The tool decides there:
    # test_tool_rule_check.test_layer_2_off_on_an_edge_frame_is_the_tool.
    W = winners_rule()
    for path in mixed_paths(11):
        mine = R.TwoLayerCache(R.TwoLayerConfig(K=K, zone_deg=zone, store=store, mode="off"), RIG, UNIT, arith)
        theirs = W.OnionCache(W.OnionConfig(K=K, zone_deg=zone, store=store), RIG, UNIT, arith)
        f = 0
        for _ in range(2):
            for e in path:
                a, b = mine.step(e, f), theirs.step(e, f)
                assert (a["runs"], a["slot"], a["hit"], a["comparisons"]) == (b["runs"], b["slot"], b["hit"], b["comparisons"])
                assert a["prefetch_started"] == 0 and a["prefetch_work"] == 0.0
                f += 1


def test_float32_zone_test_is_idea_165s():
    W = winners_rule()
    rng = np.random.default_rng(2)
    for _ in range(300):
        a = RIG + rng.normal(size=3) * 4
        b = a + rng.normal(size=3) * 0.08
        assert R.inside_ball32(a, b, RIG, 2.0, 2.0) == W.inside_ball(a, b, RIG, 2.0, 2.0, "float32")
        assert R.inside_ball64(a, b, RIG, 2.0, 2.0) == W.inside_ball(a, b, RIG, 2.0, 2.0, "float64")


@pytest.mark.parametrize("mode", ["arc", "pf158"])
@pytest.mark.parametrize("split", [1, 2])
def test_cap_one_network_job_per_frame_and_never_beside_a_layer_1_run(mode, split):
    cfg = R.TwoLayerConfig(mode=mode, lead=4, split=split)
    for path in mixed_paths(23, 15):
        c = R.TwoLayerCache(cfg, RIG, UNIT)
        f = 0
        for _ in range(2):
            for e in path:
                r = c.step(e, f)
                f += 1
                assert r["runs"] in (0, 1) and r["prefetch_started"] in (0, 1)
                assert r["prefetch_work"] <= 1.0 / split + 1e-12
                if r["runs"] == 1:
                    assert r["prefetch_started"] == 0 and r["prefetch_work"] == 0.0
                assert r["runs"] + r["prefetch_work"] <= 1.0 + 1e-12


def test_constant_turn_prefetch_serves_every_zone_change_and_cuts_the_runs():
    path = turn(0.13, 200)
    base = R.run_passes(R.TwoLayerConfig(), RIG, UNIT, path, passes=1)
    two = R.run_passes(R.TwoLayerConfig(mode="arc"), RIG, UNIT, path, passes=1)
    assert two["runs"][0] == 1                      # only the first frame misses
    assert two["wasted"] == 0 and two["used"] == two["issued"] - two["unresolved"]
    total = two["runs"][0] + two["prefetch"][0]
    assert total < 0.62 * base["runs"][0]           # a zone ahead serves 1.9 degrees, a miss zone serves 1


def test_winner_160s_own_path_out_and_back_reuses_the_retired_anchor():
    path = out_and_back()
    base = R.run_passes(R.TwoLayerConfig(), RIG, UNIT, path)
    two = R.run_passes(R.TwoLayerConfig(mode="arc"), RIG, UNIT, path)
    no_keep = R.run_passes(R.TwoLayerConfig(mode="arc", keep_retired=False), RIG, UNIT, path)
    total = lambda r: sum(r["runs"]) + sum(r["prefetch"])  # noqa: E731
    assert total(base) == 13                        # 7 cold + 6 warm, as the winners' README records
    assert total(two) < total(no_keep) < total(base)
    assert total(two) <= 7


def test_a_step_wider_than_the_zone_never_prefetches_and_equals_the_winner():
    path = turn(2.5, 64)
    base = R.run_passes(R.TwoLayerConfig(), RIG, UNIT, path)
    two = R.run_passes(R.TwoLayerConfig(mode="arc"), RIG, UNIT, path)
    assert two["runs"] == base["runs"] and two["issued"] == 0


def test_no_momentum_walk_never_costs_more_than_one_job_per_frame():
    e0 = RIG + np.array([4.0, 1.0, 2.0])
    path = PA.split_no_momentum_walk(e0, RIG, 0.03, 240, (1, 2))
    two = R.run_passes(R.TwoLayerConfig(mode="arc"), RIG, UNIT, path, passes=1)
    assert two["runs"][0] + two["prefetch"][0] <= 240


def test_switch_off_sleeps_after_mostly_wasted_prefetches():
    # a camera that turns 0.6 degrees for 3 frames and then jumps far away, again and again: every prefetch is wasted
    eyes = []
    for j in range(60):
        eyes.extend(turn(0.45, 3, start_deg=j * 37.0))
    cfg = R.TwoLayerConfig(mode="arc", lead=2, min_outcomes=4, window=8, sleep_frames=50)
    c = R.TwoLayerCache(cfg, RIG, UNIT)
    started, slept_at = [], None
    for f, e in enumerate(eyes):
        started.append(c.step(e, f)["prefetch_started"])
        if slept_at is None and c.sleeps == 1:
            slept_at = f
    assert slept_at is not None and c.wasted >= 4
    assert sum(started[:slept_at]) == 4             # the 4th wasted prefetch (seen when the 5th would start) trips it
    assert sum(started[slept_at:slept_at + 51]) == 0
    assert sum(started[slept_at + 51:]) > 0         # it wakes up again
    never = R.TwoLayerCache(R.TwoLayerConfig(mode="arc", lead=2, min_outcomes=64, window=64), RIG, UNIT)
    assert sum(never.step(e, f)["prefetch_started"] for f, e in enumerate(eyes)) > sum(started)


def test_split_prefetch_is_usable_only_after_all_its_parts():
    path = turn(0.13, 80)
    cfg = R.TwoLayerConfig(mode="arc", lead=4, split=3)
    c = R.TwoLayerCache(cfg, RIG, UNIT)
    work = [c.step(e, f) for f, e in enumerate(path)]
    k = next(i for i, r in enumerate(work) if r["prefetch_started"])
    assert [round(r["prefetch_work"], 6) for r in work[k:k + 4]] == [round(1 / 3, 6)] * 3 + [0.0]
    assert sum(r["runs"] for r in work) == 1        # ready in time: lead 4 >= split 3
    assert abs(sum(r["prefetch_work"] for r in work) - sum(r["prefetch_started"] for r in work)) < 1e-9
    with pytest.raises(ValueError):
        R.TwoLayerConfig(mode="arc", lead=2, split=3)


def test_promotion_uses_the_winners_store_slot():
    path = turn(0.13, 120)
    c = R.TwoLayerCache(R.TwoLayerConfig(K=3, mode="arc"), RIG, UNIT)
    slots = []
    for f, e in enumerate(path):
        r = c.step(e, f)
        if r["spare_hit"]:
            slots.append(r["slot"])
    assert slots[:5] == [1, 2, 0, 1, 2]             # first the empty slots, then the ring


def test_pf158_mode_prefetches_the_point_three_steps_ahead():
    path = turn(0.2, 12)
    c = R.TwoLayerCache(R.TwoLayerConfig(mode="pf158"), RIG, UNIT)
    for f, e in enumerate(path):
        r = c.step(e, f)
        if r["prefetch_started"]:
            want = tuple(3.0 * (path[f] - path[f - 1]) + path[f])
            assert np.allclose(c.spare, want)
            assert f == 3                           # 0.6 + 0.6 degrees ahead leaves the 1 degree ball first at frame 3
            break
    else:
        raise AssertionError("no prefetch started")


def test_config_rejects_bad_values_and_round_trips():
    for bad in (dict(K=0), dict(zone_deg=9.0), dict(mode="x"), dict(store="x"), dict(lead=0), dict(share=1.5),
                dict(margin=1.0), dict(min_outcomes=100)):
        with pytest.raises(ValueError):
            R.TwoLayerConfig(**bad)
    c = R.TwoLayerConfig(K=4, zone_deg=4.0, mode="arc", lead=4, split=2)
    assert R.TwoLayerConfig.from_dict(c.to_dict()) == c
    with pytest.raises(ValueError):
        R.TwoLayerConfig.from_dict({"nope": 1})


def test_inside_ball32_on_a_zone_edge_is_the_tools_answer():
    """Pairs (eye, stored anchor) from the quick run of 2026-11-25 (T100k_1, views 924 to 926) that sit on the edge of
    a 2 degree zone, with the answer of the tool's InsideBall (nosp_x180_rule_check). np.dot gives the other answer on
    each of them; the double-precision test is listed to show it is no guide on an edge either."""
    rig = (1.0499999523162842, 0.5, 0.49091416597366333)
    pairs = [
        ((5.391278266906738, 5.9785332679748535, -2.458639621734619), (5.462221145629883, 5.981194496154785, -2.346862316131592), True),
        ((5.310028553009033, 5.973721027374268, -2.5834033489227295), (5.382457733154297, 5.9782586097717285, -2.472642660140991), True),
        ((-1.0390758514404297, 6.12930965423584, -4.1467061042785645), (-0.9172744750976562, 6.130167007446289, -4.198641777038574), False),
        ((-1.175339698791504, 6.12629508972168, -4.08659029006958), (-1.054316759109497, 6.129242897033691, -4.1402482986450195), False),
        ((-1.1904281377792358, 6.125826358795166, -4.0798020362854), (-1.31081223487854, 6.121272087097168, -4.024839401245117), False),
        ((-0.026997387409210205, 6.086033344268799, 5.510595798492432), (-0.1547856330871582, 6.0907182693481445, 5.476217746734619), True),
        ((-0.28220677375793457, 6.093699932098389, 5.440321445465088), (-0.1547856330871582, 6.0907182693481445, 5.476217746734619), False),
    ]
    for eye, stored, tool in pairs:
        assert R.inside_ball32(eye, stored, rig, 2.0, 2.0) is tool, (eye, stored)


# ---- the improved rule (mode arc2, 2026-11-25) ------------------------------------------------------------------

NEW = dict(mode="arc2", miss_ahead=True, wide_steps=1, chain=2, same_frame=True, retire_miss=True)   # the arm two160


def counts(cfg, path, passes=2):
    c = R.TwoLayerCache(cfg, RIG, UNIT)
    runs = pf = 0
    f = 0
    for _ in range(passes):
        for e in path:
            r = c.step(e, f)
            f += 1
            runs += r["runs"]
            pf += r["prefetch_started"]
    return runs, pf, c


@pytest.mark.parametrize("speed", [0.125, 0.37, 0.5, 0.93])
def test_improved_rule_on_steady_turns(speed):
    """Against the first rule on a steady turn: fewer frames that run the network once a zone holds few frames (the
    runs of a frame share one pass), never more than one more (at a slow turn a centred anchor serves a whole number
    of steps, a little less than the first rule's edge anchor), and at most two more runs (a zone prefetched ahead
    that the end of the path leaves unused). Always fewer frames that run the network than the winners' rule."""
    path = turn(speed, 64)
    v2 = sum(counts(R.TwoLayerConfig(), path)[:2])
    old_runs, old_pf, old = counts(R.TwoLayerConfig(mode="arc"), path)
    new_runs, new_pf, new = counts(R.TwoLayerConfig(**NEW), path)
    assert old.work_frames == old_runs + old_pf            # the first rule: every run in a frame of its own
    assert new.work_frames <= old.work_frames + 1
    if speed >= 0.37:
        assert new.work_frames < old.work_frames
    assert new_runs + new_pf <= old_runs + old_pf + 2 and new.work_frames < v2
    if speed <= 0.5:
        assert new_runs + new_pf < v2
    # at 0.93 degrees per frame a 2 degree zone holds two frames however it is placed: no rule can run less often than
    # the winners' (one run per two frames); the improved rule only puts two runs in one frame


def test_fast_turn_a_step_wider_than_the_zone():
    """2 degrees per frame on a 2 degree zone: the winners and the first rule run the network every frame. A zone
    widened just enough to hold one step serves two frames per run, and no frame is served further than the winners'
    own limit (1 degree) from its anchor."""
    path = turn(2.0, 64)
    assert sum(counts(R.TwoLayerConfig(), path)[:2]) == 128
    assert sum(counts(R.TwoLayerConfig(mode="arc"), path)[:2]) == 128
    assert sum(counts(R.TwoLayerConfig(mode="arc2", miss_ahead=True), path)[:2]) == 128      # without the wider zone: no gain
    cfg = R.TwoLayerConfig(**NEW)
    c = R.TwoLayerCache(cfg, RIG, UNIT)
    runs = work = wide = 0
    worst = 0.0
    for f in range(128):
        e = path[f % 64]
        r = c.step(e, f)
        runs += r["runs"] + r["prefetch_started"]
        wide += int(r["zone"] > cfg.zone_deg)
        a, b = np.asarray(e) - RIG, np.asarray(r["serving"]) - RIG
        worst = max(worst, math.degrees(math.acos(min(1.0, float(a @ b) / float(np.linalg.norm(a) * np.linalg.norm(b))))))
        assert r["zone"] <= cfg.zone_max_deg and r["zone"] == pytest.approx(2.0 / 0.9 * R.WIDE_SLACK, abs=1e-6) or r["zone"] == cfg.zone_deg
    assert runs <= 72 and wide >= 120                 # about one run per two frames (128 before)
    assert c.work_frames <= 40                        # and the runs of a frame share one pass
    assert worst <= 1.0 + 1e-6


def test_per_frame_cap_is_strict():
    rng = np.random.default_rng(5)
    for cfg in (R.TwoLayerConfig(**NEW), R.TwoLayerConfig(**{**NEW, "chain": 4, "chain_frames": 16}),
                R.TwoLayerConfig(**{**NEW, "same_frame": False}), R.TwoLayerConfig(mode="arc2")):
        for path in mixed_paths(int(rng.integers(1, 1000)), n=9) + [turn(2.0, 64), turn(0.5, 64), out_and_back()]:
            c = R.TwoLayerCache(cfg, RIG, UNIT)
            for f in range(2 * len(path)):
                r = c.step(path[f % len(path)], f)
                assert r["prefetch_started"] <= cfg.chain
                assert r["runs"] + r["prefetch_started"] <= 1 + cfg.chain
                if not cfg.same_frame:
                    assert not (r["runs"] and r["prefetch_started"])    # as the first rule: none in a layer-1 frame
                assert len({tuple(a) for a in r["anchors"]}) == r["prefetch_started"]


def test_miss_without_a_confident_motion_is_the_winners_miss():
    """The first frames of a view, the frame after a jump and a walk with no momentum give no confident motion: the
    miss stores the camera's own position with the base zone, as winners 160 and 165 do."""
    cfg = R.TwoLayerConfig(**NEW)
    path = PA.jumpy().sweep_path(RIG + np.array([5.0, 0.0, 0.0]), RIG, np.array([0.0, 1.0, 0.0]), 0.3, 64, 8, (7, 1, 0))
    c = R.TwoLayerCache(cfg, RIG, UNIT)
    own = ahead = 0
    for f, e in enumerate(path):
        r = c.step(e, f)
        if r["runs"]:
            is_camera = tuple(r["serving"]) == tuple(float(x) for x in e)
            own += int(is_camera)
            ahead += int(not is_camera)
            if f < 2 or (f % 8) in (0, 1):                 # no three eyes yet, or a jump inside the last two steps
                assert is_camera and r["zone"] == cfg.zone_deg
    assert own >= 8
    # layer 2 asleep: the miss is the winners' miss as well
    c = R.TwoLayerCache(cfg, RIG, UNIT)
    c.sleep_until = 10 ** 9
    for f, e in enumerate(turn(0.5, 64)):
        r = c.step(e, f)
        assert r["prefetch_started"] == 0
        if r["runs"]:
            assert tuple(r["serving"]) == tuple(float(x) for x in e) and r["zone"] == cfg.zone_deg


def test_improved_rule_with_every_switch_off_and_no_motion_is_the_winners_rule():
    """A camera that does not move confidently never starts layer 2: every decision is the winners' decision."""
    W = winners_rule()
    for path in mixed_paths(23, n=6)[1::3]:                # the walks with no momentum
        mine = R.TwoLayerCache(R.TwoLayerConfig(mode="arc2", share=0.0), RIG, UNIT)
        theirs = W.OnionCache(W.OnionConfig(K=1, zone_deg=2.0), RIG, UNIT)
        for f, e in enumerate(path):
            a, b = mine.step(e, f), theirs.step(e, f)
            assert (a["runs"], a["slot"], a["comparisons"]) == (b["runs"], b["slot"], b["comparisons"])


def test_switch_off_still_works_in_the_improved_rule():
    cfg = R.TwoLayerConfig(**{**NEW, "min_outcomes": 2, "window": 4, "sleep_frames": 20})
    path = PA.jumpy().sweep_path(RIG + np.array([5.0, 0.0, 0.0]), RIG, np.array([0.0, 1.0, 0.0]), 0.6, 64, 5, (9, 2, 0))
    runs, pf, c = counts(cfg, path)
    never = counts(R.TwoLayerConfig(**{**NEW, "min_outcomes": 64, "window": 64}), path)
    assert c.sleeps >= 1 and pf < never[1]


def test_improved_rule_settings_are_checked():
    with pytest.raises(ValueError):
        R.TwoLayerConfig(mode="arc2", split=2, lead=2)             # a prefetch runs in one frame
    with pytest.raises(ValueError):
        R.TwoLayerConfig(mode="arc", miss_ahead=True)              # the first rule has none of the new switches
    with pytest.raises(ValueError):
        R.TwoLayerConfig(mode="arc2", chain=5)
    with pytest.raises(ValueError):
        R.TwoLayerConfig(mode="arc2", wide_steps=1, zone_deg=4.0, zone_max_deg=3.0)

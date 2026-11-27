"""Idea 218: the arm list read from the config, and the side table's block protocol. Small, deterministic, no GPU, no
tool. The numpy passes are checked against idea 204's own forward pass (sine_core, read only)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
for p in (HERE / "scripts", HERE.parent / "204_sine_field_curved_occlusion" / "scripts"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import arms_core as AC  # noqa: E402
import steady_timing as ST  # noqa: E402
import sine_core as SC  # noqa: E402

CFG = json.loads((HERE / "configs" / "timed.json").read_text(encoding="utf-8"))
FILES = {"atlas": "A.bin", "sine": "S.x218", "exact_mask": "E.bin", "wide_mask": "W.bin"}


def test_the_config_arm_list_is_consistent_and_holds_the_planned_arms():
    AC.check_arms(CFG["arms"], CFG["aa_pairs"], CFG["gated_arms"])
    names = [a["name"] for a in CFG["arms"]]
    assert names == ["whole", "whole_b", "field", "field_b", "sine", "exact", "stored_mask_wide", "field_nocache",
                     "sine_nocache"]
    assert [(p["twin"], p["base"]) for p in CFG["aa_pairs"]] == [("whole_b", "whole"), ("field_b", "field")]
    assert CFG["gated_arms"] == ["sine", "field"]


def test_arm_specs_first_seed_and_other_seeds():
    first = AC.arm_specs(CFG["arms"], FILES, True)
    assert [n for n, _ in first] == [a["name"] for a in CFG["arms"]]
    assert dict(first)["whole_b"] == "whole_b=whole"
    assert dict(first)["field_b"] == "field_b=field:A.bin"
    assert dict(first)["sine"] == "sine=sine:S.x218"
    assert dict(first)["exact"] == "exact=mask:E.bin"
    assert dict(first)["stored_mask_wide"] == "stored_mask_wide=mask:W.bin"
    assert dict(first)["sine_nocache"] == "sine_nocache=sine_nocache:S.x218"
    later = [n for n, _ in AC.arm_specs(CFG["arms"], FILES, False)]
    assert "field_nocache" not in later and "sine_nocache" not in later and len(later) == 7
    assert AC.spec_args(first[:2]) == ["--arm", "whole=whole", "--arm", "whole_b=whole"]


def test_an_optional_arm_is_left_out_and_a_needed_file_is_an_error():
    no_wide = dict(FILES, wide_mask=None)
    assert "stored_mask_wide" not in [n for n, _ in AC.arm_specs(CFG["arms"], no_wide, True)]
    try:
        AC.arm_specs(CFG["arms"], dict(FILES, sine=None), True)
    except ValueError:
        return
    raise AssertionError("a missing sine file must be refused")


def test_shot_arms_come_from_the_arm_list():
    arms = AC.shot_arms(CFG["arms"], CFG["shot_arms"])
    assert [a["name"] for a in arms] == CFG["shot_arms"]
    try:
        AC.shot_arms(CFG["arms"], ["whole", "no_such_arm"])
    except ValueError:
        return
    raise AssertionError("an unknown screenshot arm must be refused")


def _bad(change):
    arms = [dict(a) for a in CFG["arms"]]
    change(arms)
    try:
        AC.check_arms(arms, CFG["aa_pairs"], CFG["gated_arms"])
    except ValueError:
        return True
    return False


def test_check_arms_refuses_broken_lists():
    assert _bad(lambda a: a.pop(1))                                              # no whole_b twin
    assert _bad(lambda a: a[4].update(seeds="first"))                            # the gated arm on one seed only
    assert _bad(lambda a: a[3].update(kind="field_nocache"))                     # a twin that is not the same arm
    assert _bad(lambda a: a[4].update(file="atlas"))                             # the sine arm reading the atlas
    assert _bad(lambda a: a[0].update(file="atlas"))                             # the whole arm takes no file
    assert _bad(lambda a: a[5].update(kind="table"))                             # a kind this flow does not name
    assert _bad(lambda a: a.append(dict(a[0])))                                  # a name twice


def test_block_order_is_mirrored():
    assert ST.block_order(2) == ["atlas", "sine", "sine", "atlas", "atlas", "sine", "sine", "atlas"]
    assert len(ST.block_order(CFG["side_table"]["rounds"])) == 36               # 9 groups of 4 blocks
    assert CFG["side_table"]["passes_per_block"] == 200 and CFG["side_table"]["cameras"] == [1, 16]


class _Clock:
    """A clock that moves only when a pass runs: each pass of an arm takes that arm's fixed time."""

    def __init__(self):
        self.t = 0.0

    def __call__(self) -> float:
        return self.t

    def take(self, seconds: float):
        def call() -> None:
            self.t += seconds
        return call


def test_run_blocks_times_each_arm_in_its_own_blocks():
    clock = _Clock()
    blocks = ST.run_blocks({"atlas": clock.take(0.002), "sine": clock.take(0.005)}, rounds=3, passes_per_block=4,
                           warmup_seconds=0.02, clock=clock)
    assert len(blocks["atlas"]) == 6 and len(blocks["sine"]) == 6                # two blocks per arm and round
    assert all(abs(b - 0.002) < 1e-9 for b in blocks["atlas"])
    assert all(abs(b - 0.005) < 1e-9 for b in blocks["sine"])
    summ = ST.summarise(blocks, cameras=16, unsteady_above=1.10)
    assert abs(summ["sine"]["us_per_pass"] - 5000.0) < 1e-3 and abs(summ["sine"]["us_per_camera"] - 312.5) < 1e-3
    assert summ["atlas"]["steady"] is True and summ["atlas"]["blocks"] == 6
    assert abs(ST.ratio_row(summ)["sine_over_atlas"] - 2.5) < 1e-6


def test_an_unsteady_row_is_marked():
    summ = ST.summarise({"atlas": [0.001, 0.0012], "sine": [0.002, 0.002]}, cameras=1, unsteady_above=1.10)
    assert summ["atlas"]["steady"] is False and abs(summ["atlas"]["spread"] - 1.2) < 1e-9
    assert summ["sine"]["steady"] is True
    assert ST.ratio_row(summ)["steady"] is False


def test_run_blocks_needs_both_arms():
    try:
        ST.run_blocks({"sine": lambda: None}, 1, 1, 0.0)
    except ValueError:
        return
    raise AssertionError("a table without the atlas arm must be refused")


def _fill(shape, scale, offset):
    n = int(np.prod(shape))
    return (scale * np.sin(0.37 * np.arange(n) + offset)).reshape(shape).astype(np.float32)


def test_the_numpy_sine_pass_is_idea_204s_forward_pass():
    layers = [(_fill((64, 7), 0.3, 0.1), _fill((64,), 0.05, 0.2)), (_fill((64, 64), 0.12, 0.3), _fill((64,), 0.05, 0.4)),
              (_fill((1, 64), 0.12, 0.5), _fill((1,), 0.01, 0.6))]
    planar, w0 = (0.8, 0.1), 10.0
    xn = np.linspace(-0.9, 0.9, 6 * 3).reshape(6, 3)
    om = np.array([[0.0, 0.6, 0.8], [0.6, 0.0, 0.8]])
    rh = np.array([0.4, 1.1])
    c = np.ascontiguousarray
    S = {"X": SC.build_inputs(xn, om, rh), "om": c(om, np.float32), "xnT": c(xn.astype(np.float32).T),
         "W0T": c(layers[0][0].T), "b0": layers[0][1], "W1T": c(layers[1][0].T), "b1": layers[1][1],
         "W2T": c(layers[2][0].T), "b2": layers[2][1], "a": np.float32(planar[0]), "b": np.float32(planar[1]), "w0": w0}
    ref = SC.field_f(SC.forward_np(layers, SC.build_inputs(xn, om, rh), w0, np.float64), SC.planar_eta(xn, om),
                     planar[0], planar[1])
    got = ST.sine_pass_np(S)
    assert got.shape == (2, 6) and got.dtype == np.float32
    assert float(np.max(np.abs(got - ref))) < 1e-3


def test_the_numpy_atlas_pass_is_the_planar_term_plus_the_table():
    A = {"om": np.array([[0.0, 0.0, 1.0]], np.float32), "a": np.array([[2.0]], np.float32),
         "b0": np.array([[0.5]], np.float32), "alpha": np.array([[1.0, 0.0]], np.float32),
         "beta": np.array([[0.0, 3.0]], np.float32), "xnT": np.array([[0.0, 1.0], [0.0, 0.0], [0.25, -0.5]], np.float32),
         "cosT": np.array([[1.0, 0.5], [0.0, 0.0]], np.float32), "sinT": np.array([[0.0, 0.0], [0.0, 1.0]], np.float32)}
    # cell 0: 2 * 0.25 + 0.5 + 1 * 1.0 - 3 * 0.0 = 2.0 ; cell 1: 2 * -0.5 + 0.5 + 1 * 0.5 - 3 * 1.0 = -3.0
    assert np.allclose(ST.atlas_pass_np(A), np.array([[2.0, -3.0]]))

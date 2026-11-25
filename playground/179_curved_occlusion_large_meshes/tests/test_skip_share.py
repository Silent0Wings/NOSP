"""Idea 179: the pure rules of the skip-share check (scripts/skip_share.py). numpy only: no tool, no GPU, no mesh."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import skip_share as SS  # noqa: E402


def _case():
    # Two views, four units of 64, 64, 64 and 8 triangles.
    tri = np.array([64, 64, 64, 8])
    f = np.array([[0.9, 0.2, -0.5, -0.7], [0.1, 0.8, 0.6, -0.9]])
    pixels = np.array([[100, 50, 10, 0], [0, 30, 70, 0]], np.uint32)
    ff = np.array([[True, True, True, False], [True, True, True, False]])
    return f, pixels, ff, tri


def test_skip_rows_count_triangles_of_every_skipped_unit_and_the_flows_two_shares():
    f, pixels, ff, tri = _case()
    rows = SS.skip_rows(f, [0.0, 0.5], pixels, ff, tri)
    # View 0: units 2 and 3 are skipped: 72 of 200 triangles; 1 of 3 facing units; 10 of 160 covered pixels hidden.
    assert rows[0]["tri_share"] == pytest.approx(72 / 200) and rows[0]["facing_share"] == pytest.approx(1 / 3)
    assert rows[0]["hidden_px"] == pytest.approx(10 / 160)
    # View 1: units 0 and 3 are skipped: no pixel lost.
    assert rows[1]["tri_share"] == pytest.approx(72 / 200) and rows[1]["hidden_px"] == 0.0
    # A threshold below every score skips nothing.
    assert all(r["tri_share"] == 0.0 for r in SS.skip_rows(f, [-5.0, -5.0], pixels, ff, tri))


def test_draw_rows_of_the_exact_answer_lose_no_pixel_and_skip_the_unseen_units():
    f, pixels, ff, tri = _case()
    rows = SS.draw_rows(pixels > 0, pixels, ff, tri)
    assert [r["hidden_px"] for r in rows] == [0.0, 0.0]
    assert rows[0]["tri_share"] == pytest.approx(8 / 200) and rows[1]["tri_share"] == pytest.approx(72 / 200)
    assert rows[1]["facing_share"] == pytest.approx(1 / 3)


def test_fold_gives_median_and_range():
    r = SS.fold([0.1, 0.3, 0.2, 0.9])
    assert r["median"] == pytest.approx(0.25) and r["min"] == 0.1 and r["max"] == 0.9 and r["views"] == 4
    with pytest.raises(ValueError):
        SS.fold([])


def test_saving_and_break_even_follow_the_stated_rule():
    # 10 % of a 500,000 triangle mesh at 0.29 us per thousand triangles is 14.5 us; minus 4.3 for the field.
    assert SS.saving_us(0.10, 500_000) == pytest.approx(14.5 - 4.3)
    assert SS.saving_us(0.0, 500_000) == pytest.approx(-4.3)
    share = SS.break_even_share(500_000)
    assert SS.saving_us(share, 500_000) == pytest.approx(0.0, abs=1e-9) and share == pytest.approx(4.3 / 145.0)
    # The README's figures: about 16 % of a T100k mesh, about 3 % of a T500k mesh.
    assert 0.15 < SS.break_even_share(92_507) < 0.17 and 0.03 < SS.break_even_share(403_068) < 0.04


def test_answer_words():
    assert SS.answer(-0.1, -2.0, 100.0) == "NO"
    assert SS.answer(0.0, 0.0, 100.0) == "NO"
    assert SS.answer(5.0, 1.0, 100.0) == "YES"
    assert SS.answer(1.0, 0.5, 100.0) == "borderline"     # positive, but under 2 % of the frame
    assert SS.answer(5.0, -0.5, 100.0) == "borderline"    # a quarter of the views would lose


def test_groups_of_three_cover_every_view_once():
    g = SS.groups_of(list(range(8)), 3)
    assert g == [[0, 1, 2], [3, 4, 5], [6, 7]] and sum(g, []) == list(range(8))


def test_shot_lines_become_one_row_per_arm_and_view():
    text = "\n".join([
        "noise",
        r"SHOT arm=whole view=7 pick=0 covered_px=1000 differing_px=0 triangles=200 fallback=0 file=C:\a b\w_v0.png",
        "SHOT arm=field view=7 pick=0 covered_px=1000 differing_px=5 triangles=150 fallback=0 file=x.png",
        "SHOT arm=field view=9 pick=1 covered_px=500 differing_px=0 triangles=200 fallback=1 file=y.png",
        "SHOT arm=field view=9 pick=2 covered_px=500 differing_px=0 triangles=200 fallback=1 file=z.png"])
    shots = SS.parse_shots(text)
    assert len(shots) == 4 and shots[1]["triangles"] == 150 and shots[2]["fallback"] == 1
    rows = SS.tool_rows(shots, 200)
    assert [r["view"] for r in rows["field"]] == [7, 9]                 # the view drawn twice is kept once
    assert rows["field"][0]["tri_share"] == pytest.approx(0.25) and rows["field"][0]["wrong_px"] == pytest.approx(0.005)
    assert rows["whole"][0]["tri_share"] == 0.0 and rows["field"][1]["fallback"] == 1


def test_view_loss_is_the_weighted_squared_hinge():
    f = np.array([[2.0, 0.0, -2.0]])
    y = np.array([[1.0, 1.0, -1.0]])
    c = np.array([[0.5, 0.25, 0.25]])
    assert SS.view_loss(f, y, c)[0] == pytest.approx(0.25)   # only the middle unit is inside the margin: 0.25 * 1


def test_the_check_never_times_a_frame_and_changes_no_setting():
    text = (IDEA / "scripts" / "skip_share.py").read_text(encoding="utf-8")
    assert '"--mode", "time"' not in text and "probe_stage" not in text and "timing_stage" not in text
    assert set(SS.STAGES) == {"source", "tool", "labels", "headroom", "train", "check", "share"}
    assert "TG.resolve_cuda()" in text and "NOSP_ALLOW_CPU_TRAIN" in text and "CFG[" in text and "CFG[\"" in text
    assert "monkeypatch" not in text and "RF.CFG[" not in text   # the flow's settings are read, never set

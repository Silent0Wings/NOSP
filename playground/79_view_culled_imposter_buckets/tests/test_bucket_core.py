"""
Idea 79: small tests of the pure rules in scripts/bucket_core.py. These tests need no binaries and no data:
every array here is a small in-memory fixture, and the files they read are written to pytest's tmp_path.

  tools/training/.venv/Scripts/python.exe -B -m pytest playground/79_view_culled_imposter_buckets/tests -p no:cacheprovider
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import bucket_core as BC  # noqa: E402

BUCKET_HEADER = "entry,cx,cy,cz,radius,shell,direction"
GROUPS_HEADER = "group,removable,cx,cy,cz,nx,ny,nz,cone,area,triangles"
VIEWS_HEADER = "arm,view,entry,cost,box_tests,tri_tests,hit_rays,holes,cull_node_tests,cull_object_tests,cull_visible"
LABEL_POSES_HEADER = "entry,traced,rejected"
POSES_HEADER = "index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,azimuth_deg,elevation_deg,radius"
SHELL_RADII = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]


def make_arm(views, cost=None, holes=None, hit=None) -> BC.ArmViews:
    """An ArmViews with the given sorted views; unset columns are zero."""
    n = len(views)
    zeros = np.zeros(n, np.int64)
    return BC.ArmViews(
        view=np.asarray(views, np.int64),
        entry=zeros,
        cost=np.zeros(n) if cost is None else np.asarray(cost, np.float64),
        box_tests=zeros,
        tri_tests=zeros,
        hit_rays=zeros if hit is None else np.asarray(hit, np.int64),
        holes=zeros if holes is None else np.asarray(holes, np.int64),
        cull_node_tests=zeros,
        cull_object_tests=zeros,
        cull_visible=zeros,
    )


def write_pose_csv(path: Path, radii, rig=(0.5, -0.25, 1.0), fovy=30.0) -> None:
    """A poses.csv with a leading comment line; row i sits at distance radii[i] straight above the rig centre."""
    lines = ["# pose file written by the test, not by the tool", POSES_HEADER]
    for i, r in enumerate(radii):
        lines.append(f"{i},{rig[0]},{rig[1]},{rig[2] + r},{rig[0]},{rig[1]},{rig[2]},0,0,1,{fovy},0,0,{r}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# -- CSV readers ---------------------------------------------------------------------------------

def test_wrong_header_raises(tmp_path):
    p = tmp_path / "bucket.csv"
    p.write_text("entry,cx,cy,cz,radius,shell\n0,1,2,3,0.5,2\n", encoding="utf-8")
    with pytest.raises(ValueError):
        BC.read_bucket_csv(p)
    # the right names in the wrong order are also a wrong header
    p.write_text("entry,cx,cy,cz,shell,radius,direction\n0,1,2,3,2,0.5,7\n", encoding="utf-8")
    with pytest.raises(ValueError):
        BC.read_bucket_csv(p)
    g = tmp_path / "groups.csv"
    g.write_text("group,removable,cx,cy,cz,nx,ny,nz,cone,area\n0,1,0,0,0,0,0,1,0.1,2.0\n", encoding="utf-8")
    with pytest.raises(ValueError):
        BC.read_groups_csv(g)
    v = tmp_path / "_views.csv"
    v.write_text("arm,view,entry\nplain,0,0\n", encoding="utf-8")
    with pytest.raises(ValueError):
        BC.read_views_csv(v)
    lp = tmp_path / "label_poses.csv"
    lp.write_text("entry,traced\n0,64\n", encoding="utf-8")
    with pytest.raises(ValueError):
        BC.read_label_poses_csv(lp)


def test_bucket_and_groups_read_with_nan_and_flags(tmp_path):
    p = tmp_path / "bucket.csv"
    p.write_text(f"{BUCKET_HEADER}\n0,1.0,2.0,3.0,0.5,2,7\n1,nan,0.0,0.0,nan,4,9\n", encoding="utf-8")
    b = BC.read_bucket_csv(p)
    assert b.centre.shape == (2, 3)
    assert b.centre[0].tolist() == [1.0, 2.0, 3.0]
    assert b.radius[0] == 0.5 and math.isnan(b.radius[1])
    assert math.isnan(b.centre[1, 0])
    assert b.shell.tolist() == [2, 4] and b.direction.tolist() == [7, 9]
    g = tmp_path / "groups.csv"
    g.write_text(f"{GROUPS_HEADER}\n0,1,0,0,0,0,0,1,0.1,2.0,64\n1,0,1,0,0,1,0,0,0.0,1.0,3\n", encoding="utf-8")
    t = BC.read_groups_csv(g)
    assert t.removable.tolist() == [True, False]
    assert t.centroid[1].tolist() == [1.0, 0.0, 0.0]
    assert t.normal[0].tolist() == [0.0, 0.0, 1.0]
    assert t.cone.tolist() == [0.1, 0.0]
    assert t.area.tolist() == [2.0, 1.0]
    assert t.triangles.tolist() == [64, 3]


def test_views_are_read_per_arm_and_sorted_by_view(tmp_path):
    p = tmp_path / "_views.csv"
    p.write_text(f"{VIEWS_HEADER}\n"
                 "plain,2,0,1.5,3,4,10,0,5,6,7\n"
                 "net,1,0,9.0,1,1,4,1,0,0,0\n"
                 "plain,0,0,1.0,3,4,10,0,5,6,7\n", encoding="utf-8")
    arms = BC.read_views_csv(p)
    assert set(arms) == {"net", "plain"}
    assert arms["plain"].view.tolist() == [0, 2]
    assert arms["plain"].cost.tolist() == [1.0, 1.5]
    assert arms["net"].holes.tolist() == [1]


def test_views_repeated_view_raises(tmp_path):
    p = tmp_path / "_views.csv"
    p.write_text(f"{VIEWS_HEADER}\nplain,0,0,1.0,0,0,1,0,0,0,0\nplain,0,0,2.0,0,0,1,0,0,0,0\n", encoding="utf-8")
    with pytest.raises(ValueError):
        BC.read_views_csv(p)


def test_label_poses_come_back_in_entry_order(tmp_path):
    p = tmp_path / "label_poses.csv"
    p.write_text(f"{LABEL_POSES_HEADER}\n1,7,0\n0,3,0\n2,5,1\n", encoding="utf-8")
    assert BC.read_label_poses_csv(p).tolist() == [3, 7, 5]


def test_float_matrix_is_row_major_and_size_checked(tmp_path):
    p = tmp_path / "labels_mean.bin"
    np.arange(6, dtype="<f4").tofile(str(p))
    m = BC.read_float_matrix(p, 2, 3)
    assert m.dtype == np.float32 and m.shape == (2, 3)
    assert m[1, 0] == 3.0 and m[0, 2] == 2.0
    with pytest.raises(ValueError):
        BC.read_float_matrix(p, 3, 3)


def test_mask_roundtrip_is_uint8_row_major_and_size_checked(tmp_path):
    p = tmp_path / "measured_remove.bin"
    mask = np.array([[True, False, True], [False, False, True]])
    BC.write_mask(p, mask)
    assert p.read_bytes() == bytes([1, 0, 1, 0, 0, 1])
    back = BC.read_mask(p, 2, 3)
    assert back.dtype == bool and np.array_equal(back, mask)
    with pytest.raises(ValueError):
        BC.read_mask(p, 2, 2)


# -- hole shares and arm costs --------------------------------------------------------------------

def test_hole_share_is_nan_where_no_ray_hits():
    out = BC.hole_share([0, 3, 5], [0, 6, 10])
    assert out.dtype == np.float64
    assert math.isnan(out[0])
    assert out[1] == 0.5 and out[2] == 0.5


def test_worst_hole_share_excludes_zero_hit_views():
    arm = make_arm([0, 1, 2, 3], holes=[0, 1, 5, 0], hit=[0, 10, 20, 0])
    worst, left_out = BC.worst_hole_share(arm, [0, 1, 2, 3])
    assert worst == pytest.approx(0.25)  # views 1 and 2 give 0.1 and 0.25; views 0 and 3 are left out
    assert left_out == 2


def test_worst_hole_share_is_nan_when_every_view_is_left_out():
    arm = make_arm([0, 1], holes=[0, 0], hit=[0, 0])
    worst, left_out = BC.worst_hole_share(arm, [0, 1])
    assert math.isnan(worst)
    assert left_out == 2


def test_arm_cost_follows_the_row_order_and_rejects_a_missing_row():
    arm = make_arm([0, 1, 2], cost=[1.0, 2.0, 3.0])
    assert BC.arm_cost(arm, [2, 0]).tolist() == [3.0, 1.0]
    assert BC.arm_cost(arm, [1, 1]).tolist() == [2.0, 2.0]
    with pytest.raises(ValueError):
        BC.arm_cost(arm, [0, 5])
    with pytest.raises(ValueError):
        BC.arm_cost(arm, [-1])


# -- poses, shells and the cap -----------------------------------------------------------------------

def test_pose_frame_reads_1440_rows_with_the_comment_line_skipped(tmp_path):
    p = tmp_path / "poses.csv"
    write_pose_csv(p, [r for r in SHELL_RADII for _ in range(240)])
    rig, radii, fovy = BC.pose_frame(p)
    assert rig.tolist() == [0.5, -0.25, 1.0]
    assert radii.tolist() == SHELL_RADII
    assert fovy == 30.0


def test_pose_frame_rejects_a_varying_radius_and_a_wrong_row_count(tmp_path):
    p = tmp_path / "poses.csv"
    radii = [r for r in SHELL_RADII for _ in range(240)]
    radii[2 * 240 + 5] = 2.5  # one direction of shell 2 disagrees with the rest of its shell
    write_pose_csv(p, radii)
    with pytest.raises(ValueError):
        BC.pose_frame(p)
    write_pose_csv(p, [r for r in SHELL_RADII for _ in range(240)][:1439])
    with pytest.raises(ValueError):
        BC.pose_frame(p)


def test_far_rows_keeps_the_far_shells_sorted():
    shell_id = np.array([0, 2, 4, 2, 0])  # shell of each view row
    assert BC.far_rows([3, 0, 1, 2, 4], shell_id, (2, 4)).tolist() == [1, 2, 3]


def test_cap_min_y_is_the_smallest_y_of_the_cap_rows():
    key_direction = np.array([[0.0, 0.5, 0.8], [0.0, 0.9, 0.1], [0.0, 0.2, 0.9]])
    assert BC.cap_min_y(key_direction, [0, 2]) == pytest.approx(0.2)


# -- features ------------------------------------------------------------------------------------

def feature_fixture():
    """Two entries and three groups, rig centre (1, 1, 1), unit radius 2. Hand values are in the test below."""
    bucket = BC.BucketTable(
        centre=np.array([[4.0, 5.0, 1.0], [1.0, 1.0, 11.0]]),  # delta (3, 4, 0), dist 5; delta (0, 0, 10), dist 10
        radius=np.array([1.0, 2.0]),
        shell=np.array([2, 4]),
        direction=np.array([0, 1]),
    )
    groups = BC.GroupTable(
        removable=np.array([True, False, True]),
        centroid=np.array([[2.0, 1.0, 1.0], [1.0, 2.0, 1.0], [1.0, 1.0, 3.0]]),
        normal=np.array([[0.0, 0.0, 1.0], [0.6, 0.0, 0.8], [1.0, 0.0, 0.0]]),
        cone=np.array([0.1, 0.2, 0.0]),
        area=np.array([2.0, 1.0, 3.0]),  # mean 2
        triangles=np.array([64, 32, 1]),
    )
    return bucket, groups


def test_features_shape_and_hand_values():
    bucket, groups = feature_fixture()
    x = BC.features(bucket, groups, [1.0, 1.0, 1.0], 2.0)
    assert x.shape == (6, BC.FEATURE_DIM) == (6, 33)
    assert x.dtype == np.float32
    # row 0 = entry 0, group 0: d = unit(3, 4, 0) = (0.6, 0.8, 0)
    assert x[0, :3] == pytest.approx([0.6, 0.8, 0.0], abs=1e-6)
    assert x[0, 3] == pytest.approx(math.log(5.0 / 2.0), rel=1e-5)  # log(dist / unit), dist 5
    assert x[0, 4] == pytest.approx(0.2, rel=1e-5)  # radius / dist = 1 / 5
    assert x[0, 5:8] == pytest.approx([0.5, 0.0, 0.0], abs=1e-6)  # ((2, 1, 1) - (1, 1, 1)) / 2
    assert x[0, 8:11] == pytest.approx([0.0, 0.0, 1.0], abs=1e-6)  # normal
    assert x[0, 11] == pytest.approx(0.1, rel=1e-5)  # cone
    assert x[0, 12] == pytest.approx(math.log(2.0), rel=1e-5)  # log1p(2 / mean 2)
    assert x[0, 13] == pytest.approx(1.0, rel=1e-5)  # 64 / 64
    assert x[0, 14] == pytest.approx(0.0, abs=1e-6)  # dot(d, normal) = 0.6 * 0 + 0.8 * 0 + 0 * 1
    # Fourier block: k = 0, i = 0 gives sin and cos of 0.6 pi; k = 0, i = 1 gives 0.8 pi; k = 1, i = 0 gives 1.2 pi
    assert x[0, 15] == pytest.approx(math.sin(0.6 * math.pi), rel=1e-5)  # 0.9510565
    assert x[0, 16] == pytest.approx(math.cos(0.6 * math.pi), rel=1e-5)  # -0.3090170
    assert x[0, 17] == pytest.approx(math.sin(0.8 * math.pi), rel=1e-5)  # 0.5877853
    assert x[0, 18] == pytest.approx(math.cos(0.8 * math.pi), rel=1e-5)  # -0.8090170
    assert x[0, 21] == pytest.approx(math.sin(1.2 * math.pi), rel=1e-5)  # -0.5877853
    assert x[0, 23] == pytest.approx(math.sin(1.6 * math.pi), rel=1e-5)  # -0.9510565
    # row 1 = entry 0, group 1: centroid (1, 2, 1) gives (0, 1, 0) / 2; dot = 0.6 * 0.6 + 0.8 * 0 + 0 * 0.8 = 0.36
    assert x[1, 5:8] == pytest.approx([0.0, 0.5, 0.0], abs=1e-6)
    assert x[1, 8:11] == pytest.approx([0.6, 0.0, 0.8], abs=1e-6)
    assert x[1, 12] == pytest.approx(math.log(1.5), rel=1e-5)  # log1p(1 / 2)
    assert x[1, 13] == pytest.approx(0.5, rel=1e-5)  # 32 / 64
    assert x[1, 14] == pytest.approx(0.36, rel=1e-5)
    # row 2 = entry 0, group 2: dot = d . (1, 0, 0) = 0.6
    assert x[2, 14] == pytest.approx(0.6, rel=1e-5)
    assert x[2, 13] == pytest.approx(1.0 / 64.0, rel=1e-5)
    # row 3 = entry 1, group 0: d = (0, 0, 1), dot with normal (0, 0, 1) = 1
    assert x[3, :3] == pytest.approx([0.0, 0.0, 1.0], abs=1e-6)
    assert x[3, 3] == pytest.approx(math.log(5.0), rel=1e-5)  # dist 10 / unit 2
    assert x[3, 4] == pytest.approx(0.2, rel=1e-5)  # radius 2 / dist 10
    assert x[3, 5:8] == pytest.approx([0.5, 0.0, 0.0], abs=1e-6)  # (centroid - rig_centre) / 2 = ((2, 1, 1) - (1, 1, 1)) / 2
    assert x[3, 14] == pytest.approx(1.0, rel=1e-5)


def test_features_rejects_a_centre_at_the_rig_centre():
    bucket, groups = feature_fixture()
    bucket.centre[0] = [1.0, 1.0, 1.0]
    with pytest.raises(ValueError):
        BC.features(bucket, groups, [1.0, 1.0, 1.0], 2.0)


# -- training rules --------------------------------------------------------------------------------

def test_visible_labels_are_one_above_zero_and_nan_stays_nan():
    out = BC.visible_labels(np.array([0.0, 0.3, np.nan, 2.0]))
    assert out.dtype == np.float32
    assert out[0] == 0.0 and out[1] == 1.0 and out[3] == 1.0
    assert math.isnan(out[2])


def test_trainable_mask_needs_a_finite_share_and_a_removable_group():
    share = np.array([[0.1, np.nan], [0.2, np.inf]])
    removable = np.array([[True, True], [False, True]])
    m = BC.trainable_mask(share, removable)
    assert m.dtype == bool
    assert m.tolist() == [[True, False], [False, False]]


def test_inner_entries_split_by_centre_y_with_the_stated_rules():
    centre = np.zeros((6, 3))
    centre[:, 1] = [0.1, 0.9, 0.5, 0.9, 0.3, 0.7]
    bucket = BC.BucketTable(centre=centre, radius=np.ones(6), shell=np.zeros(6, np.int64),
                            direction=np.arange(6, dtype=np.int64))
    traced = np.array([5, 3, 4, 2, 0, 7])  # entry 4 was never traced, so it is left out
    # usable entries by (-y, index): 1 (0.9), 3 (0.9), 5 (0.7), 2 (0.5), 0 (0.1); n = 5
    fit, cal = BC.inner_entries(bucket, traced, 0.5)  # floor(2.5) = 2
    assert cal.tolist() == [1, 3] and fit.tolist() == [0, 2, 5]
    fit, cal = BC.inner_entries(bucket, traced, 0.25)  # floor(1.25) = 1; the tie at 0.9 goes to the lower index
    assert cal.tolist() == [1] and fit.tolist() == [0, 2, 3, 5]
    fit, cal = BC.inner_entries(bucket, traced, 0.01)  # floor(0.05) = 0, raised to at least 1
    assert cal.tolist() == [1] and fit.tolist() == [0, 2, 3, 5]
    fit, cal = BC.inner_entries(bucket, traced, 0.99)  # floor(4.95) = 4, leaves one entry for the fit
    assert cal.tolist() == [1, 2, 3, 5] and fit.tolist() == [0]


def test_inner_entries_needs_two_traced_entries():
    centre = np.zeros((3, 3))
    bucket = BC.BucketTable(centre=centre, radius=np.ones(3), shell=np.zeros(3, np.int64),
                            direction=np.arange(3, dtype=np.int64))
    with pytest.raises(ValueError):
        BC.inner_entries(bucket, np.array([4, 0, 0]), 0.5)


def test_calibrate_threshold_on_a_hand_computed_case():
    probs = np.array([[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]])
    share = np.array([[0.02, 0.03, 0.05], [0.01, 0.01, 0.01]])
    removable = np.ones((2, 3), bool)
    # entry 0, ascending prob: 0.1 (sum 0.02), 0.2 (sum 0.05), 0.3 (sum 0.10 > 0.06): limit 0.3
    # entry 1: the sum reaches only 0.03, never above 0.06: limit inf
    # the smallest limit over the entries is 0.3
    assert BC.calibrate_threshold(probs, share, removable, 0.06) == pytest.approx(0.3)
    # the mask at that threshold removes the two groups under 0.3, whose shares sum to 0.05 <= 0.06
    assert BC.mask_from_probs(probs[:1], 0.3, removable[:1]).tolist() == [[True, True, False]]


def test_calibrate_threshold_returns_inf_when_no_group_takes_the_sum_above_budget():
    probs = np.array([[0.4, 0.5, 0.6]])
    share = np.array([[0.01, 0.01, 0.01]])
    assert math.isinf(BC.calibrate_threshold(probs, share, np.ones((1, 3), bool), 0.06))


def test_calibrate_threshold_is_strictly_above_budget():
    probs = np.array([[0.1, 0.2]])
    share = np.array([[0.25, 0.25]])  # sums 0.25, then 0.50
    removable = np.ones((1, 2), bool)
    assert math.isinf(BC.calibrate_threshold(probs, share, removable, 0.5))  # 0.50 is not above 0.50
    assert BC.calibrate_threshold(probs, share, removable, 0.4) == pytest.approx(0.2)  # 0.50 is above 0.40


def test_calibrate_threshold_leaves_out_unremovable_and_non_finite_groups():
    probs = np.array([[0.1, 0.2, 0.3]])
    share = np.array([[0.02, 0.03, 0.05]])
    # the 0.3 group is not removable, so the sum never goes above 0.06
    assert math.isinf(BC.calibrate_threshold(probs, share, np.array([[True, True, False]]), 0.06))
    # a NaN share leaves the group out of the walk, with the same result
    share_nan = np.array([[0.02, 0.03, np.nan]])
    assert math.isinf(BC.calibrate_threshold(probs, share_nan, np.ones((1, 3), bool), 0.06))


def test_mask_from_probs_needs_a_prob_below_tau_and_a_removable_group():
    probs = np.array([[0.1, 0.3, np.nan], [0.2, 0.5, 0.0]])
    removable = np.array([[True, True, True], [False, True, True]])
    m = BC.mask_from_probs(probs, 0.3, removable)
    assert m.dtype == bool
    assert m.tolist() == [[True, False, False], [False, False, True]]


# -- seeds -----------------------------------------------------------------------------------------

def test_worst_of_seeds_takes_max_for_lower_and_min_for_higher():
    rows = [{"a": 0.9, "b": 0.5}, {"a": 0.95, "b": 0.4}, {"a": 0.92, "b": 0.6}]
    out = BC.worst_of_seeds(rows, ["a"], ["b"])
    assert out == {"a": pytest.approx(0.95), "b": pytest.approx(0.4)}


def test_worst_of_seeds_gives_nan_when_any_seed_is_nan():
    rows = [{"a": 0.9, "b": 0.5}, {"a": math.nan, "b": 0.4}, {"a": 0.92, "b": math.nan}]
    out = BC.worst_of_seeds(rows, ["a"], ["b"])
    assert math.isnan(out["a"]) and math.isnan(out["b"])

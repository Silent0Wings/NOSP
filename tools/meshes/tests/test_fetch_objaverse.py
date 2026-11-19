"""The pure selection, validation and output rules of fetch_objaverse.py. No network and no objaverse package."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fetch_objaverse as F  # noqa: E402


def rec(license_="by", faces=5000, tags=("room",), name="thing", restricted=False):
    return {"license": license_, "faceCount": faces, "tags": [{"name": t} for t in tags], "categories": [],
            "name": name, "isAgeRestricted": restricted,
            "user": {"displayName": "A", "profileUrl": "https://x/a"}, "viewerUrl": "https://x/1"}


def square():
    v = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 0, 1]], float)
    return v, np.array([[0, 1, 2], [0, 2, 3], [0, 1, 4]])


def test_a_term_must_be_a_whole_tag_or_title_word():
    assert F.category_of(rec(tags=("room",))) == "interior"
    assert F.category_of(rec(tags=("mushroom",))) is None
    assert F.category_of(rec(tags=(), name="Old_Castle")) == "architecture"


def test_categories_are_tried_in_order():
    assert F.category_of(rec(tags=("room", "lowpoly"))) == "lowpoly"


def test_only_cc0_and_by_are_eligible():
    assert F.eligible(rec("by"), "interior") and F.eligible(rec("cc0"), "interior")
    for licence in ("by-nc", "by-sa", "by-nd", "by-nc-sa", None):
        assert not F.eligible(rec(licence), "interior")


def test_age_restricted_and_out_of_range_are_rejected():
    assert not F.eligible(rec(restricted=True), "interior")
    assert not F.eligible(rec(faces=1999), "interior")
    assert not F.eligible(rec(faces=100001), "interior")
    assert F.eligible(rec(faces=300), "lowpoly")


def test_selection_depends_only_on_the_seed():
    records = {str(i): rec() for i in range(40)}
    shuffled = dict(reversed(list(records.items())))
    assert F.pick_candidates(records, 7) == F.pick_candidates(shuffled, 7)
    assert F.pick_candidates(records, 7) != F.pick_candidates(records, 8)


def test_shards_are_seeded_and_complete():
    paths = {str(i): f"glbs/000-{i % 5:03d}/{i}.glb" for i in range(30)}
    a = F.seeded_shards(paths, 3)
    assert sorted(a) == sorted({F.shard_of(p) for p in paths.values()}) and a == F.seeded_shards(paths, 3)


def test_mesh_problem_accepts_a_good_mesh(monkeypatch):
    monkeypatch.setitem(F.CATEGORIES, "t", ((), 1, 10))
    v, f = square()
    assert F.mesh_problem(v, f, "t") is None


def test_mesh_problem_rejects_bad_meshes(monkeypatch):
    monkeypatch.setitem(F.CATEGORIES, "t", ((), 1, 2))
    v, f = square()
    assert "triangles is outside" in F.mesh_problem(v, f, "t")
    monkeypatch.setitem(F.CATEGORIES, "t", ((), 1, 10))
    bad = v.copy()
    bad[0, 0] = np.nan
    assert F.mesh_problem(bad, f, "t") == "non-finite vertices"
    assert F.mesh_problem(v, np.array([[0, 1, 9]]), "t") == "face index out of range"
    assert F.mesh_problem(np.zeros((3, 3)), np.array([[0, 1, 2]]), "t") == "flat to a line"
    line = np.array([[0, 0, 0], [1, 0, 0], [2, 0, 0], [0, 1, 0.0]])
    assert F.mesh_problem(line, np.array([[0, 1, 2], [0, 2, 1], [0, 1, 3]]), "t") == "more than half of the triangles have no area"


def test_obj_is_one_based_triangles_with_lf(tmp_path):
    v, f = square()
    p = tmp_path / "m" / "a.obj"
    F.write_obj(p, v, f)
    raw = p.read_bytes()
    assert b"\r" not in raw and raw.count(b"v ") == len(v) and raw.count(b"\nf ") == len(f)
    assert b"f 1 2 3\n" in raw


def test_outputs_credit_every_mesh(tmp_path):
    p = tmp_path / "a.obj"
    p.write_text("v 0 0 0\n", encoding="ascii")
    e = F.entry_of("u1", rec(), "interior", p, "abc", 3)
    F.save_outputs(tmp_path, [e])
    assert F.load_manifest(tmp_path / "manifest.json") == [e]
    text = (tmp_path / "ATTRIBUTION.md").read_text(encoding="utf-8")
    assert "by A" in text and "https://x/1" in text and "licence by" in text

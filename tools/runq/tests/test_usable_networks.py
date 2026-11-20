"""usable_networks.py: write/read round trip, the default rule (1 % and 99 %, strict), degenerate networks, require(),
a changed sha256, malformed files, the command line exit codes (temporary folders only)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import usable_networks as U


def make_repo(root: Path) -> Path:
    (root / "nets").mkdir(parents=True)
    (root / "nets" / "good_T100k_1_s1337.onnx").write_bytes(b"good network bytes")
    (root / "nets" / "bad_T100k_1_s1337.onnx").write_bytes(b"degenerate network bytes")
    (root / "nets" / "zero_T250k_1_s7.onnx").write_bytes(b"zero share bytes")
    (root / "nets" / "full_T250k_1_s7.onnx").write_bytes(b"full share bytes")
    return root


def build(repo: Path, shares: dict) -> dict:
    """Entries for the given {file name: share %}; mesh and seed come from the file name."""
    rule = U.make_rule()
    entries = []
    for fname, share in shares.items():
        mesh = "T100k_1" if "T100k" in fname else "T250k_1"
        seed = 1337 if "1337" in fname else 7
        entries.append(U.make_entry(repo, mesh, seed, fname.split(".")[0], f"nets/{fname}", share, rule, views=12))
    return rule, entries


def write_list(repo: Path, shares: dict) -> Path:
    rule, entries = build(repo, shares)
    return U.write(repo / "run" / U.FILE_NAME, "idea_900_test", rule, entries)


SHARES = {"good_T100k_1_s1337.onnx": 42.5, "bad_T100k_1_s1337.onnx": 0.0,
          "zero_T250k_1_s7.onnx": 0.0, "full_T250k_1_s7.onnx": 100.0}


def test_round_trip_keeps_the_content(tmp_path):
    repo = make_repo(tmp_path)
    rule, entries = build(repo, SHARES)
    path = U.write(repo / "run" / U.FILE_NAME, "idea_900_test", rule, entries)
    back = U.read(path)
    assert back["schema"] == 1 and back["publisher"] == "idea_900_test" and back["rule"] == rule
    assert back["entries"] == entries
    good = [e for e in back["entries"] if e["usable"]]
    assert [e["name"] for e in good] == ["good_T100k_1_s1337"]
    assert good[0]["reason"] is None and good[0]["views"] == 12
    assert len(good[0]["sha256"]) == 64


def test_default_rule_is_strict_at_one_and_ninety_nine_percent():
    rule = U.make_rule()
    assert U.default_rule(1.0, rule)[0] is False
    assert U.default_rule(99.0, rule)[0] is False
    assert U.default_rule(1.5, rule) == (True, None)
    assert U.default_rule(98.9, rule)[0] is True
    usable, reason = U.default_rule(0.0, rule)
    assert not usable and "hidden share 0.000 %" in reason and "decides (almost) nothing" in reason
    usable, reason = U.default_rule(100.0, rule)
    assert not usable and "decides (almost) everything" in reason


def test_degenerate_networks_are_marked_unusable_with_a_reason(tmp_path):
    repo = make_repo(tmp_path)
    _, entries = build(repo, SHARES)
    by_name = {e["name"]: e for e in entries}
    assert by_name["bad_T100k_1_s1337"]["usable"] is False
    assert "not strictly between 1 % and 99 %" in by_name["bad_T100k_1_s1337"]["reason"]
    assert by_name["full_T250k_1_s7"]["usable"] is False
    assert by_name["good_T100k_1_s1337"]["usable"] is True


def test_require_raises_for_a_degenerate_network_and_passes_for_a_good_one(tmp_path):
    repo = make_repo(tmp_path)
    path = write_list(repo, SHARES)
    entry = U.require(path, "T100k_1", 1337, "good_T100k_1_s1337", repo=repo)
    assert entry["share_pct"] == 42.5
    with pytest.raises(U.NotUsable) as err:
        U.require(path, "T100k_1", 1337, "bad_T100k_1_s1337", repo=repo)
    msg = str(err.value)
    assert "bad_T100k_1_s1337" in msg and "T100k_1" in msg and "1337" in msg and "NOT usable" in msg
    assert "decides (almost) nothing" in msg
    with pytest.raises(ValueError, match="give --name"):  # two networks for T250k seed 7: the name is needed
        U.require(path, "T250k_1", 7, repo=repo)
    with pytest.raises(U.NotUsable, match="full_T250k_1_s7"):
        U.require(path, "T250k_1", 7, "full_T250k_1_s7", repo=repo)


def test_require_without_a_list_returns_none(tmp_path):
    assert U.require(tmp_path / "missing" / U.FILE_NAME, "T100k_1", 1337, repo=tmp_path) is None


def test_require_says_when_the_network_is_not_in_the_list(tmp_path):
    repo = make_repo(tmp_path)
    path = write_list(repo, SHARES)
    with pytest.raises(U.NotUsable, match="does not cover it"):
        U.require(path, "T500k_1", 1337, repo=repo)


def test_a_changed_sha256_is_caught(tmp_path):
    repo = make_repo(tmp_path)
    path = write_list(repo, SHARES)
    (repo / "nets" / "good_T100k_1_s1337.onnx").write_bytes(b"other bytes now")
    with pytest.raises(U.NotUsable, match="sha256 changed"):
        U.require(path, "T100k_1", 1337, "good_T100k_1_s1337", repo=repo)
    stale = U.check_files(U.read(path), repo)
    assert len(stale) == 1 and "sha256 changed" in stale[0]


def test_a_missing_network_file_is_caught(tmp_path):
    repo = make_repo(tmp_path)
    path = write_list(repo, SHARES)
    (repo / "nets" / "good_T100k_1_s1337.onnx").unlink()
    with pytest.raises(U.NotUsable, match="file missing"):
        U.require(path, "T100k_1", 1337, "good_T100k_1_s1337", repo=repo)


def test_write_refuses_bad_content_and_writes_nothing(tmp_path):
    repo = make_repo(tmp_path)
    rule, entries = build(repo, SHARES)
    entries[0]["usable"] = True
    entries[0]["reason"] = None
    entries[1]["usable"] = True  # 0 % share marked usable
    entries[1]["reason"] = None
    target = repo / "run" / U.FILE_NAME
    with pytest.raises(ValueError, match="outside the rule"):
        U.write(target, "idea_900_test", rule, entries)
    assert not target.exists()


@pytest.mark.parametrize("damage", [
    lambda o: o.pop("rule"),
    lambda o: o.__setitem__("schema", 2),
    lambda o: o.__setitem__("extra", 1),
    lambda o: o["entries"][0].pop("sha256"),
    lambda o: o["entries"][0].__setitem__("sha256", "ABC"),
    lambda o: o["entries"][0].__setitem__("path", "/abs/net.onnx"),
    lambda o: o["entries"][0].__setitem__("path", "../outside.onnx"),
    lambda o: o["entries"][0].__setitem__("usable", "yes"),
    lambda o: o["entries"][0].__setitem__("reason", ""),
    lambda o: o["entries"].append(dict(o["entries"][0])),
    lambda o: o["rule"].__setitem__("min_pct", 60),
])
def test_a_malformed_file_is_rejected(tmp_path, damage):
    repo = make_repo(tmp_path)
    path = write_list(repo, SHARES)
    obj = json.loads(path.read_text(encoding="utf-8"))
    damage(obj)
    path.write_text(json.dumps(obj), encoding="utf-8")
    with pytest.raises(ValueError):
        U.read(path)


def test_a_file_that_is_not_json_is_rejected(tmp_path):
    p = tmp_path / U.FILE_NAME
    p.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match="not JSON"):
        U.read(p)


def test_summary_counts_per_mesh(tmp_path):
    repo = make_repo(tmp_path)
    path = write_list(repo, SHARES)
    assert U.summary(path) == {"T100k_1": {"usable": 1, "unusable": 1}, "T250k_1": {"usable": 0, "unusable": 2}}


def test_make_entry_needs_the_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        U.make_entry(tmp_path, "T100k_1", 1337, "x", "nets/none.onnx", 50.0)


def test_cli_exit_codes(tmp_path, capsys):
    repo = make_repo(tmp_path)
    path = write_list(repo, SHARES)
    rel = str(path)
    assert U.main(["check", rel, "--repo", str(repo)]) == 0
    assert U.main(["list", rel]) == 0
    assert "T100k_1: 1 usable, 1 unusable" in capsys.readouterr().out
    assert U.main(["require", rel, "--mesh", "T100k_1", "--seed", "1337", "--name", "good_T100k_1_s1337",
                   "--repo", str(repo)]) == 0
    assert U.main(["require", rel, "--mesh", "T100k_1", "--seed", "1337", "--name", "bad_T100k_1_s1337",
                   "--repo", str(repo)]) == 4
    assert U.main(["require", str(tmp_path / "nolist" / U.FILE_NAME), "--mesh", "T100k_1", "--seed", "1337",
                   "--repo", str(repo)]) == 1
    bad = tmp_path / "bad.json"
    bad.write_text('{"schema": 1}', encoding="utf-8")
    assert U.main(["check", str(bad)]) == 1
    assert U.main(["require", str(bad), "--mesh", "T100k_1", "--seed", "1337"]) == 2
    (repo / "nets" / "good_T100k_1_s1337.onnx").write_bytes(b"changed")
    assert U.main(["check", rel, "--repo", str(repo)]) == 1
    assert U.main(["require", rel, "--mesh", "T100k_1", "--seed", "1337", "--name", "good_T100k_1_s1337",
                   "--repo", str(repo)]) == 4

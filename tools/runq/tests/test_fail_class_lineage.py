"""build_idea_lineage: optional `fail_class` field (count table, validation, unchanged output without the field)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "docs"))

import build_idea_lineage as L  # noqa: E402


def idea(num: int, name: str, **extra) -> dict:
    e = {"id": f"{num}_{name}", "family": "fam", "one_line": f"Fixture {num}.", "abstract": "Abstract.",
         "plans": [], "backlog": [], "gate_note": ""}
    e.update(extra)
    return e


def verdict(root: Path, ident: str, v: str) -> None:
    d = root / "playground" / "_output" / ident / "full"
    d.mkdir(parents=True, exist_ok=True)
    (d / "verdict.json").write_text(json.dumps({"idea": ident, "verdict": v, "detail": ""}), encoding="utf-8")


@pytest.fixture
def fake(tmp_path, monkeypatch):
    """A small fake repo: a catalog and verdicts, with the module's paths pointed at it."""
    root = tmp_path / "repo"
    root.mkdir()
    monkeypatch.setattr(L, "REPO", root)
    monkeypatch.setattr(L, "CATALOG", root / "catalog.json")
    monkeypatch.setattr(L, "OUT_JSON", root / "lineage.json")
    monkeypatch.setattr(L, "OUT_MD", root / "LINEAGE.md")
    monkeypatch.setattr(L, "OUT_PUML", root / "lineage.puml")

    def write_catalog(ideas: list[dict]) -> None:
        (root / "catalog.json").write_text(json.dumps({"families": [], "ideas": ideas}), encoding="utf-8")

    return root, write_catalog


def test_valid_and_missing_values_are_no_error():
    ideas = [idea(1, "a", fail_class="model"), idea(2, "b"), idea(3, "c", fail_class="invalid")]
    assert L.fail_class_problems(ideas) == []


def test_invalid_and_null_values_are_errors():
    ideas = [idea(1, "a", fail_class="unclear"), idea(2, "b", fail_class=None), idea(3, "c", fail_class="Model")]
    problems = L.fail_class_problems(ideas)
    assert len(problems) == 3
    assert problems[0].startswith("1_a: fail_class 'unclear'")
    assert all("is not one of idea, model, implementation, measurement, gate_rule, invalid" in p for p in problems)


def test_counts_only_failed_statuses(fake):
    root, write_catalog = fake
    write_catalog([idea(1, "fail_model", fail_class="model"),
                   idea(2, "fail_impl", fail_class="implementation"),
                   idea(3, "fail_none"),
                   idea(4, "incomplete_meas", fail_class="measurement"),
                   idea(5, "passed", fail_class="idea"),
                   idea(6, "never_run", fail_class="gate_rule"),
                   idea(7, "bad_value", fail_class="nonsense")])
    verdict(root, "1_fail_model", "FAIL")
    verdict(root, "2_fail_impl", "FAIL")
    verdict(root, "3_fail_none", "FAIL")
    verdict(root, "4_incomplete_meas", "INCOMPLETE")
    verdict(root, "5_passed", "PASS")
    verdict(root, "7_bad_value", "FAIL")
    g = L.build()
    fc = g["fail_class_counts"]
    assert fc["failed"] == 5
    assert fc["by_class"] == {"idea": 0, "model": 1, "implementation": 1, "measurement": 1, "gate_rule": 0, "invalid": 0}
    assert fc["unclassified"] == 2  # 3_fail_none and the one with the invalid value
    assert sum(fc["by_class"].values()) + fc["unclassified"] == fc["failed"]


def test_blocked_incomplete_counts_as_blocked(fake):
    root, write_catalog = fake
    write_catalog([idea(1, "blk", fail_class="gate_rule")])
    verdict(root, "1_blk", "INCOMPLETE")
    # Make the text say blocked, the way status() reads it.
    d = root / "playground" / "_output" / "1_blk" / "full" / "verdict.json"
    d.write_text(json.dumps({"idea": "1_blk", "verdict": "INCOMPLETE", "detail": "blocked by upstream"}), encoding="utf-8")
    fc = L.build()["fail_class_counts"]
    assert fc["failed"] == 1 and fc["by_class"]["gate_rule"] == 1


def test_no_field_means_no_change_in_output(fake):
    root, write_catalog = fake
    write_catalog([idea(1, "plain"), idea(2, "plain_two")])
    verdict(root, "1_plain", "FAIL")
    g = L.build()
    assert "fail_class_counts" not in g
    assert all("fail_class" not in nd for nd in g["nodes"])
    assert "Failures by class" not in L.markdown(g)


def test_field_adds_table_to_markdown_and_node(fake):
    root, write_catalog = fake
    write_catalog([idea(1, "x", fail_class="model")])
    verdict(root, "1_x", "FAIL")
    g = L.build()
    assert g["nodes"][0]["fail_class"] == "model"
    md = L.markdown(g)
    assert "## Failures by class" in md
    assert "| model | 1 |" in md
    assert "| unclassified | 0 |" in md


def test_main_check_fails_on_invalid_value_and_writes_nothing(fake, capsys):
    root, write_catalog = fake
    write_catalog([idea(1, "bad", fail_class="unclear")])
    verdict(root, "1_bad", "FAIL")
    assert L.main() == 1
    assert "fail_class error" in capsys.readouterr().out
    assert not (root / "lineage.json").exists()


def test_main_check_reports_stale_then_build_then_up_to_date(fake, monkeypatch, capsys):
    root, write_catalog = fake
    write_catalog([idea(1, "ok", fail_class="idea")])
    verdict(root, "1_ok", "FAIL")
    monkeypatch.setattr(sys, "argv", ["build_idea_lineage.py", "--check"])
    assert L.main() == 1  # outputs do not exist yet
    monkeypatch.setattr(sys, "argv", ["build_idea_lineage.py"])
    assert L.main() == 0
    monkeypatch.setattr(sys, "argv", ["build_idea_lineage.py", "--check"])
    assert L.main() == 0
    assert "up to date" in capsys.readouterr().out

"""record_verdict.py on a fixture: parsing, the six entry formats, dry run, idempotency, unknown values."""
from __future__ import annotations

import datetime as dt
import json

import record_verdict as rv
from conftest import HARDWARE, IDEA, VERDICT, snapshot, write

EST = dt.timezone(dt.timedelta(hours=-5))


def run_it(repo, handoffs, dry=False):
    return rv.record(repo, IDEA, "full", handoffs, dry_run=dry, tz=EST)


def read(p):
    with open(p, encoding="utf-8", newline="") as f:
        return f.read()


def test_parse_hardware():
    hw = rv.parse_hardware(HARDWARE)
    assert hw.found and hw.valid is False
    assert hw.header == "INVALID: measured under foreign load"
    assert hw.limit == 8.0
    assert (hw.worst_sample, hw.worst_value) == ("during #3", 27.9)
    assert hw.worst_top.startswith("comet 182.5 % of a core")
    assert [o[0] for o in hw.over] == ["during #2", "during #3"]


def test_parse_hardware_valid_and_missing():
    assert rv.parse_hardware("# Measured run: VALID\n").valid is True
    assert rv.parse_hardware(None).found is False


def test_local_date_and_ranges():
    assert rv.local_date("2026-11-17T00:20:00+00:00", EST) == "2026-11-16"
    assert rv.local_date(None, EST) == "unknown"
    assert rv.ranges([7, 8, 9, 10, 15]) == "7-10, 15"
    assert rv.fmt(0.969099717) == "0.9691" and rv.fmt(None) == "unknown" and rv.fmt(3) == "3"


def test_load_run_and_texts(repo):
    run = rv.load_run(repo, IDEA, "full", EST)
    assert run.label == "PASS 3/3" and run.date == "2026-11-16"
    assert run.decision.startswith("PASS, 3/3 tiers pass")
    m = rv.metrics_text(run)
    assert "median_ratio_vs_backface 0.9691 at T100k, 0.9009 at T250k, 0.8193 at T500k" in m
    assert "ci_upper_vs_backface 0.9725 at T100k" in m
    assert "pooled A/A ratio 0.9996-1.0003, half-width 0.0004866-0.0007107" in m
    h = rv.hardware_text(run)
    assert h.startswith("hardware record INVALID: measured under foreign load (load samples #2-3 over the 8 % limit "
                        "(10.8-27.9 %, during stage train)")
    assert "worst sample during #3 27.9 % at 2026-11-16T23:25:33Z" in h


def test_dry_run_writes_nothing(repo, handoffs):
    before = snapshot(repo, handoffs)
    results, run, item = run_it(repo, handoffs, dry=True)
    assert [s for _, s, _ in results] == ["added"] * 8
    assert item == 58
    assert snapshot(repo, handoffs) == before


def test_six_entries_in_their_styles(repo, handoffs):
    results, run, item = run_it(repo, handoffs)
    od = read(repo / ".ignore" / "owner_decisions.md")
    assert "\r\n58. **Result, idea 900 (2026-11-16): PASS 3/3.** PASS 2026-11-16 (full run): PASS, 3/3 tiers" in od
    assert od.index("57. **Faster runs") < od.index("58. **Result")
    assert "\n" not in od.replace("\r\n", "")          # line endings kept CRLF
    cat_text = read(repo / "doc" / "ideas" / "catalog.json")
    cat = json.loads(cat_text)
    note = next(i for i in cat["ideas"] if i["id"] == IDEA)["gate_note"]
    assert note.startswith("Idea 100's gate, unchanged (owner_decisions item 56); PASS 2026-11-16 (full run, "
                           "hardware record INVALID (load samples #2-3")
    assert note.endswith("(owner_decisions item 58).")
    assert "fixture µ" in cat_text and "Other note \\u00b5." in cat_text    # other text untouched
    todo = read(repo / ".ignore" / "todo" / "todo.md")
    assert ("  - [x] `run-fixture-node-pruning`: RESULT 2026-11-16: **PASS 3/3** (hardware record INVALID"
            in todo)
    assert "owner_decisions item 58. Was: quick, full; then the family re-runs." in todo
    assert "- [ ] 🆕 **fixture-node-pruning**" in todo     # parent stays open
    plan = read(repo / ".ignore" / "implementation" / "plan_fixture.md")
    log = plan.split("## 8. Execution log")[1].split("## 9. Appendix")[0]
    assert "- 2026-11-16 (tools/runq/record_verdict.py): full run PASS 3/3: median_ratio_vs_backface 0.9691" in log
    for h in handoffs:
        v = read(h / "02_VERDICTS.md").split("\r\n")
        i = v.index(next(x for x in v if x.startswith("| 900 ")))
        assert v[i] == ("| 900 fixture node pruning | PASS 3/3 | 0.9691 / 0.9009 / 0.8193 | INVALID (load samples "
                        "#2-3 over the 8 % limit (10.8-27.9 %, during stage train)) | median_ratio_vs_backface at "
                        "T100k / T250k / T500k | 58 |")
        assert v[i - 1].startswith("| 899 ") and v[i + 1].startswith("| 121 ")
        s = read(h / "11_STATE_AT_STOP.md")
        assert s.endswith("\r\n\r\nIdea 900's full run (2026-11-16): PASS 3/3; median_ratio_vs_backface 0.9691 at "
                          "T100k, 0.9009 at T250k, 0.8193 at T500k; ci_upper_vs_backface 0.9725 at T100k, 0.9037 at "
                          "T250k, 0.8302 at T500k; pooled A/A ratio 0.9996-1.0003, half-width 0.0004866-0.0007107; "
                          "hardware record INVALID (load samples #2-3 over the 8 % limit (10.8-27.9 %, during stage "
                          "train)) (owner_decisions item 58).\r\n")
    assert rv.commit_title(run, item) == "idea 900: full run PASS 3/3 recorded (owner item 58)"


def test_idempotent(repo, handoffs):
    run_it(repo, handoffs)
    after_one = snapshot(repo, handoffs)
    results, _, item = run_it(repo, handoffs)
    assert [s for _, s, _ in results] == ["present"] * 8
    assert item == 58
    assert snapshot(repo, handoffs) == after_one


def test_hand_written_entries_count_as_present(repo, handoffs):
    od = repo / ".ignore" / "owner_decisions.md"
    write(od, read(od).replace("\r\n", "\n") + "\n58. **Result, idea 900 (2026-11-16): PASS 3/3, retrained.** "
          "node pruning / back-face 0.9691 (CI upper 0.9725) at T100k.\n")
    results, _, item = run_it(repo, handoffs, dry=True)
    assert results[0][1] == "present" and item == 58


def test_another_run_same_day_is_added(repo, handoffs):
    run_it(repo, handoffs)
    v = json.loads((repo / "playground" / "_output" / IDEA / "full" / "verdict.json").read_text(encoding="utf-8"))
    v["key_metrics"] = {k: x * 1.01 for k, x in v["key_metrics"].items()}
    (repo / "playground" / "_output" / IDEA / "full" / "verdict.json").write_text(json.dumps(v), encoding="utf-8")
    results, _, item = run_it(repo, handoffs, dry=True)
    assert item == 59 and results[0][1] == "added"


def test_missing_values_are_unknown(repo, handoffs):
    out = repo / "playground" / "_output" / IDEA / "full"
    v = dict(VERDICT, key_metrics={}, passed=None, total=None, verdict="INCOMPLETE", report=None,
             detail="BLOCKED: T500k: pooled A/A control failed", finished_utc=None)
    (out / "verdict.json").write_text(json.dumps(v), encoding="utf-8")
    (out / "hardware_run.md").unlink()
    (out / "09_summary" / "gate_summary.md").unlink()
    results, run, _ = run_it(repo, handoffs, dry=True)
    assert run.label == "INCOMPLETE, BLOCKED" and run.date == "unknown"
    od = results[0][2]
    assert "numbers unknown" in od and "Hardware record unknown" in od
    assert "BLOCKED: T500k: pooled A/A control failed" in od
    assert "(T500k: pooled A/A control failed)" in results[3][2]      # plan line, BLOCKED not repeated


def test_metric_bases_without_criteria():
    v = {"detail": "BLOCKED: x", "key_metrics": {"median_ratio_vs_baseline_T100k": 1.0, "median_ratio_vs_baseline_T250k": 1.1,
                                                 "ci_upper_vs_baseline_T100k": 1.2, "ci_upper_vs_baseline_T250k": 1.3,
                                                 "aa_pooled_ratio_T100k": 1.0}}
    assert rv.metric_bases(v) == ["median_ratio_vs_baseline", "ci_upper_vs_baseline"]


def test_todo_falls_back_to_the_backlog_line(repo, handoffs):
    todo = repo / ".ignore" / "todo" / "todo.md"
    write(todo, "- [x] **fixture-node-pruning** (idea 900): DONE 2026-11-15: BLOCKED.\n")
    results, _, _ = run_it(repo, handoffs)
    assert results[2][1] == "added"
    assert read(todo).startswith("- [x] **fixture-node-pruning** (idea 900): DONE 2026-11-15: BLOCKED. RESULT 2026-11-16: "
                                 "**PASS 3/3**")


def test_main_dry_run_prints_title(repo, handoffs, capsys):
    args = [IDEA, "--dry-run", "--repo", str(repo)]
    for h in handoffs:
        args += ["--handoff", str(h)]
    assert rv.main(args) == 0
    out = capsys.readouterr().out
    assert "[would add]" in out and "commit title: idea 900: full run PASS 3/3 recorded (owner item 58)" in out

"""
Pure tests for the failure-breakdown standard helpers (plan_failure_breakdown_standard.md
sections 2.1 and 2.3): playground/_shared/phase_timing.py and failure_breakdown.py.

No build, no run, no idea folder is read. Fixtures are small and built in-test.
Run:  PYTHONDONTWRITEBYTECODE=1 python -m pytest -q -p no:cacheprovider tests/lint/test_failure_breakdown_helpers.py
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

SHARED = Path(__file__).resolve().parents[2] / "playground" / "_shared"
if str(SHARED) not in sys.path:
    sys.path.insert(0, str(SHARED))

import failure_breakdown as fb  # noqa: E402
import phase_timing as pt  # noqa: E402


def _row(**ns):
    return pt.make_row(mesh="T100k_1", seed=1337, arm="idea", event="miss", n_events=12,
                       phase_ns=ns, cpu_total_ns=1000, gpu_total_ns=400,
                       n_infer_calls=3, n_draw_calls=2, bytes_uploaded=64, alloc_count=0)


class FakeClock:
    def __init__(self):
        self.now = 0

    def __call__(self):
        return self.now


class SchemaTest(unittest.TestCase):
    def test_csv_columns_follow_the_contract_order(self):
        self.assertEqual(pt.CSV_COLUMNS, (
            "mesh", "seed", "arm", "event", "n_events", "lookup_ns", "traverse_ns",
            "features_ns", "infer_ns", "decide_ns", "upload_ns", "sync_ns", "gpu_draw_ns",
            "gpu_compute_ns", "cpu_total_ns", "gpu_total_ns", "n_infer_calls", "n_draw_calls",
            "bytes_uploaded", "alloc_count"))

    def test_events_and_tolerance(self):
        self.assertEqual(pt.EVENTS, ("hit", "miss", "all"))
        self.assertEqual(pt.TOLERANCE, 0.05)
        self.assertEqual(set(pt.CPU_PHASES) | set(pt.GPU_PHASES), set(pt.PHASES))

    def test_make_row_defaults_missing_phases_to_zero(self):
        row = _row(infer=500)
        self.assertEqual(row["infer_ns"], 500)
        self.assertEqual(row["lookup_ns"], 0)
        self.assertEqual(row["gpu_draw_ns"], 0)
        self.assertEqual(set(row), set(pt.CSV_COLUMNS))

    def test_make_row_rejects_bad_input(self):
        with self.assertRaises(ValueError):
            pt.make_row(mesh="m", seed=1, arm="a", event="total", n_events=1)
        with self.assertRaises(ValueError):
            pt.make_row(mesh="m", seed=1, arm="a", event="hit", n_events=1, phase_ns={"search": 1})
        with self.assertRaises(ValueError):
            pt.make_row(mesh="m", seed=1, arm="a", event="hit", n_events=1, phase_ns={"infer": -1})
        with self.assertRaises(ValueError):
            pt.make_row(mesh="m", seed=1, arm="a", event="hit", n_events=1, phase_ns={"infer": 1.5})
        with self.assertRaises(ValueError):
            pt.make_row(mesh="", seed=1, arm="a", event="hit", n_events=1)
        with self.assertRaises(ValueError):
            pt.make_row(mesh="m", seed=True, arm="a", event="hit", n_events=1)


class PhaseTimerTest(unittest.TestCase):
    def test_context_manager_accumulates_with_injected_clock(self):
        clock = FakeClock()
        timer = pt.PhaseTimer(clock_ns=clock)
        with timer.phase("infer"):
            clock.now += 700
        with timer.phase("infer"):
            clock.now += 300
        with timer.phase("sync"):
            clock.now += 50
        totals = timer.totals_ns()
        self.assertEqual(totals["infer"], 1000)
        self.assertEqual(totals["sync"], 50)
        self.assertEqual(totals["lookup"], 0)

    def test_timer_records_time_even_when_block_raises(self):
        clock = FakeClock()
        timer = pt.PhaseTimer(clock_ns=clock)
        with self.assertRaises(RuntimeError):
            with timer.phase("decide"):
                clock.now += 90
                raise RuntimeError("boom")
        self.assertEqual(timer.totals_ns()["decide"], 90)

    def test_unknown_phase_is_refused_before_timing(self):
        clock = FakeClock()
        timer = pt.PhaseTimer(clock_ns=clock)
        with self.assertRaises(ValueError):
            with timer.phase("search"):
                clock.now += 10
        with self.assertRaises(ValueError):
            timer.add("search", 1)
        self.assertEqual(sum(timer.totals_ns().values()), 0)

    def test_add_and_reset(self):
        timer = pt.PhaseTimer(clock_ns=FakeClock())
        timer.add("upload", 40)
        timer.add("upload", 2)
        self.assertEqual(timer.totals_ns()["upload"], 42)
        timer.reset()
        self.assertEqual(sum(timer.totals_ns().values()), 0)

    def test_default_clock_is_monotonic_and_non_negative(self):
        timer = pt.PhaseTimer()
        with timer.phase("traverse"):
            pass
        self.assertGreaterEqual(timer.totals_ns()["traverse"], 0)


class CsvRoundTripTest(unittest.TestCase):
    def test_write_then_read_keeps_rows_and_na_line(self):
        rows = [_row(infer=500, lookup=10), pt.make_row(mesh="T250k_2", seed=7, arm="baseline",
                                                       event="all", n_events=3, cpu_total_ns=9)]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested" / "phases.csv"
            pt.write_csv(path, rows, phases_na=("traverse", "features"))
            text = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(text[0], "phases_na:traverse,features")
            self.assertEqual(text[1], ",".join(pt.CSV_COLUMNS))
            na, back = pt.read_csv(path)
        self.assertEqual(na, ("traverse", "features"))
        self.assertEqual(len(back), 2)
        self.assertEqual(back[0]["infer_ns"], 500)
        self.assertEqual(back[0]["seed"], 1337)
        self.assertIsInstance(back[1]["seed"], int)
        self.assertEqual(back[1]["mesh"], "T250k_2")
        self.assertEqual(back[1]["event"], "all")

    def test_na_phase_with_time_is_refused_on_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                pt.write_csv(Path(tmp) / "p.csv", [_row(traverse=5)], phases_na=("traverse",))
            with self.assertRaises(ValueError):
                pt.write_csv(Path(tmp) / "p.csv", [_row()], phases_na=("search",))

    def test_row_missing_a_column_is_refused_on_write(self):
        bad = dict(_row())
        del bad["gpu_total_ns"]
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                pt.write_csv(Path(tmp) / "p.csv", [bad])

    def test_read_refuses_a_foreign_header_and_a_bad_na_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "p.csv"
            p.write_text("no header line\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                pt.read_csv(p)
            p.write_text("phases_na:\nmesh,seed\nm,1\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                pt.read_csv(p)
            pt.write_csv(p, [_row()], phases_na=("traverse",))
            lines = p.read_text(encoding="utf-8").splitlines()
            cells = lines[2].split(",")
            cells[pt.CSV_COLUMNS.index("traverse_ns")] = "9"  # a named-as-absent phase set to 9
            lines[2] = ",".join(cells)
            p.write_text("\n".join(lines) + "\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                pt.read_csv(p)


class ConsistencyTest(unittest.TestCase):
    def test_sum_within_five_percent_is_ok(self):
        c = pt.consistency(_row(lookup=100, infer=800, sync=60), 1000)  # sum 960
        self.assertTrue(c["ok"])
        self.assertAlmostEqual(c["rel_err"], 0.04)
        c2 = pt.consistency(_row(lookup=100, infer=800, sync=40), 1000)  # sum 940: 6 %
        self.assertFalse(c2["ok"])
        self.assertIn("6.00 %", c2["reason"])

    def test_boundary_is_inclusive_and_outside_is_invalid(self):
        self.assertTrue(pt.consistency(_row(infer=1050), 1000)["ok"])
        self.assertFalse(pt.consistency(_row(infer=1051), 1000)["ok"])
        self.assertFalse(pt.consistency(_row(infer=900), 1000)["ok"])

    def test_gpu_phases_are_not_in_the_cpu_sum(self):
        row = _row(infer=1000, gpu_draw=5000, gpu_compute=5000)
        self.assertTrue(pt.consistency(row, 1000)["ok"])

    def test_zero_gated_total_cannot_be_checked(self):
        c = pt.consistency(_row(infer=10), 0)
        self.assertFalse(c["ok"])
        self.assertIsNone(c["rel_err"])


class SharesAndDominantTest(unittest.TestCase):
    def test_shares_sum_to_hundred_over_cpu_phases(self):
        row = _row(lookup=100, infer=300, sync=100)
        shares = pt.phase_shares(row)
        self.assertAlmostEqual(sum(shares.values()), 100.0)
        self.assertAlmostEqual(shares["infer"], 60.0)
        self.assertAlmostEqual(shares["lookup"], 20.0)
        self.assertNotIn("gpu_draw", shares)

    def test_dominant_phase_and_tie_break(self):
        self.assertEqual(pt.dominant_phase(_row(lookup=10, infer=90)), "infer")
        self.assertEqual(pt.dominant_phase(_row(lookup=50, traverse=50)), "lookup")  # first wins
        self.assertIsNone(pt.dominant_phase(_row(gpu_draw=99)))

    def test_zero_sum_gives_zero_shares_and_a_plain_sentence(self):
        row = _row(gpu_draw=99)
        self.assertTrue(all(v == 0.0 for v in pt.phase_shares(row).values()))
        self.assertIn("no phase dominates", pt.dominant_phase_sentence(row))

    def test_dominant_sentence_names_phase_and_share(self):
        sentence = pt.dominant_phase_sentence(_row(lookup=25, infer=75))
        self.assertTrue(sentence.startswith("infer dominates: 75.0 %"))


class MarkdownPhaseSplitTest(unittest.TestCase):
    def test_formula_and_table_are_written(self):
        md = pt.phase_split_markdown(_row(lookup=100, infer=900), 1000)
        self.assertIn("share(phase) = phase_ns / CPU phase sum x 100 %", md)
        self.assertIn("| infer | 900 | 90.0 % |", md)
        self.assertIn("Consistency OK", md)
        self.assertIn("gpu_draw 0 ns", md)

    def test_invalid_breakdown_is_marked(self):
        md = pt.split_formula(_row(infer=500), 1000)
        self.assertIn("INVALID", md)
        self.assertNotIn("Consistency OK", md)


def _complete_section(row=None, gated=1000, cls="implementation overhead"):
    return fb.build_section(
        row=row if row is not None else _row(lookup=100, infer=900), gated_cpu_total_ns=gated,
        failure_class=cls, break_even="infer must cost under 50 ns per decision",
        oracle_headroom="oracle arm 1.4x faster than the baseline", tested_in_claimed_form="yes",
        successor="122b with the reused session")


class BuildSectionTest(unittest.TestCase):
    def test_built_section_passes_the_check(self):
        md = _complete_section()
        self.assertTrue(md.startswith(fb.SECTION_HEADING))
        self.assertEqual(fb.check_section(md), [])
        self.assertEqual(fb.check_summary("FAIL", md), [])
        self.assertEqual(fb.check_summary("BLOCKED", md), [])

    def test_every_label_is_written_as_a_bullet(self):
        md = _complete_section()
        for label in fb.FIELD_LABELS:
            self.assertIn(f"**{label}:**", md)

    def test_invalid_class_and_empty_answers_are_refused(self):
        with self.assertRaises(ValueError):
            _complete_section(cls="bad luck")
        with self.assertRaises(ValueError):
            fb.build_section(row=_row(infer=1000), gated_cpu_total_ns=1000,
                             failure_class="idea", break_even=" ", oracle_headroom="x",
                             tested_in_claimed_form="x", successor="x")

    def test_each_class_is_accepted(self):
        for cls in fb.CLASSES:
            self.assertEqual(fb.check_section(_complete_section(cls=cls)), [], cls)

    def test_invalid_breakdown_is_still_written_and_passes_the_structure_check(self):
        md = _complete_section(gated=5000)  # phase sum 1000 vs 5000: INVALID
        self.assertIn("INVALID", md)
        self.assertEqual(fb.check_section(md), [])


class CheckSummaryTest(unittest.TestCase):
    def test_pass_and_incomplete_verdicts_are_not_checked(self):
        self.assertEqual(fb.check_summary("PASS", None), [])
        self.assertEqual(fb.check_summary("INCOMPLETE", "no section here"), [])
        self.assertEqual(fb.check_summary("pass", None), [])

    def test_fail_without_the_section_is_a_problem(self):
        problems = fb.check_summary("FAIL", "# Result\n\nThe idea lost by 3 %.\n")
        self.assertEqual(len(problems), 1)
        self.assertIn("## Failure breakdown", problems[0])

    def test_blocked_and_fail_with_no_text_are_problems(self):
        self.assertTrue(fb.check_summary("FAIL", None))
        self.assertTrue(fb.check_summary("BLOCKED", None))

    def test_missing_field_is_named(self):
        md = _complete_section().replace("- **Break-even:**", "- **Break even?:**")
        problems = fb.check_section(md)
        self.assertIn("missing field 'Break-even'", problems)

    def test_empty_field_is_named(self):
        md = _complete_section().replace(
            "- **Oracle headroom:** oracle arm 1.4x faster than the baseline",
            "- **Oracle headroom:**")
        self.assertIn("empty field 'Oracle headroom'", fb.check_section(md))

    def test_class_outside_the_list_is_refused(self):
        md = _complete_section().replace("- **Class:** implementation overhead",
                                         "- **Class:** unlucky")
        problems = fb.check_section(md)
        self.assertTrue(any("'Class' must start with" in p for p in problems))

    def test_missing_phase_table_is_a_problem(self):
        md = _complete_section()
        table_lines = [ln for ln in md.splitlines() if ln.startswith("| ")]
        for ln in table_lines:
            md = md.replace(ln + "\n", "")
        self.assertIn("the phase split has no per-phase table (ns and %)", fb.check_section(md))

    def test_section_stops_at_the_next_level_two_heading(self):
        md = _complete_section() + "\n## Appendix\n\n- **Class:** idea\n"
        self.assertEqual(fb.check_section(md), [])
        stripped = md.split("\n## Appendix")[0].replace("- **Oracle headroom:**", "- **Oracle:**")
        self.assertIn("missing field 'Oracle headroom'", fb.check_section(stripped))
        appendix_only = "## Failure breakdown\n\n## Appendix\n\n- **Class:** idea\n"
        self.assertIn("missing field 'Class'", fb.check_section(appendix_only))

    def test_heading_with_different_level_is_not_accepted(self):
        md = _complete_section().replace("## Failure breakdown", "### Failure breakdown")
        self.assertEqual(fb.check_section(md), ["no '## Failure breakdown' section"])


if __name__ == "__main__":
    unittest.main()

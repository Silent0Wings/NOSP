"""Unit tests for report_data.py, on small temporary repositories."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import report_data as rd  # noqa: E402

CATALOG_IDS = [
    "01_axis_split_model1",
    "09_recursive_node_wise_predictor",
    "14_per_view_structure_selection",
    "23_axis_split_model1_hdc_3bands_confirm",
    "27_svm_curved_occlusion_split",
    "35_kmeans_bucket_gate",
    "56_classifier_vs_sah",
    "59_recursive_node_wise_confirm",
    "62_classifier_rejittered_rays",
]

GATE_56 = """# 56_classifier_vs_sah - gate summary (full run)

| seed | value |
|---:|---:|
| 1 | 0.10000 [0.1, 0.2] |

## Gated: cap_holdout, unseen directions outside the training region

| seed | classifier / SAH [95 % CI] | classifier / constant [95 % CI] | rejected picks |
|---:|---:|---:|---:|
| 1337 | 0.99459 [0.99370, 0.99543] | 0.99501 [0.99398, 0.99598] | 0 |
| 7 | 0.99641 [0.99549, 0.99730] | 0.99683 [0.99578, 0.99782] | 0 |
| 42 | 0.99773 [0.99664, 0.99890] | 0.99814 [0.99696, 0.99937] | 0 |
"""

GATE_62 = """# 62_classifier_rejittered_rays - gate summary (full run)

| seed | classifier / SAH [95 % CI] | classifier / constant [95 % CI] |
|---:|---:|---:|
| 1337 | 0.99467 [0.99381, 0.99549] | 0.99511 [0.99410, 0.99605] |
| 7 | 0.99637 [0.99548, 0.99723] | 0.99681 [0.99578, 0.99777] |
| 42 | 0.99777 [0.99671, 0.99893] | 0.99821 [0.99704, 0.99943] |
"""


def list_spec(criteria: list[dict], quantifier: str = "every", unit: str = "seed") -> dict:
    return {"quantifier": quantifier, "unit": unit, "at_least": None, "criteria": criteria}


def verdict(verdict_value: str, key_metrics: dict, passed=None, total=None,
            gate_spec=None, detail=None) -> dict:
    return {
        "verdict": verdict_value,
        "passed": passed,
        "total": total,
        "gate": "gate text",
        "detail": detail,
        "finished_utc": "2026-11-07T00:00:00+00:00",
        "key_metrics": key_metrics,
        "provenance": {"gate_spec": gate_spec},
    }


class ReportDataTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write_repo(self, ideas: dict[str, dict], catalog_ids: list[str] = CATALOG_IDS) -> None:
        ideas_dir = self.root / "doc" / "ideas"
        ideas_dir.mkdir(parents=True, exist_ok=True)
        catalog = {
            "families": [{"id": "splits", "title": "Splits", "intro": "Intro."}],
            "ideas": [
                {"id": i, "family": "splits", "one_line": "Test idea.", "abstract": "Abstract."}
                for i in catalog_ids
            ],
        }
        (ideas_dir / "catalog.json").write_text(json.dumps(catalog), encoding="utf-8")
        snapshot = {"checked": "2026-11-08", "ideas": {i: "PASS: checked" for i in ideas if not i.startswith("35")}}
        (ideas_dir / "integrity_snapshot.json").write_text(json.dumps(snapshot), encoding="utf-8")
        for idea_id, data in ideas.items():
            self.write_verdict(idea_id, data)

    def write_verdict(self, idea_id: str, data: dict) -> None:
        (self.root / "playground" / idea_id).mkdir(parents=True, exist_ok=True)
        out = self.root / "playground" / "_output" / idea_id / "full"
        out.mkdir(parents=True, exist_ok=True)
        (out / "verdict.json").write_text(json.dumps(data), encoding="utf-8")

    def write_gate_summary(self, idea_id: str, folder: str, text: str) -> None:
        path = self.root / "playground" / "_output" / idea_id / "full" / folder / "gate_summary.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def idea(self, doc: dict, idea_id: str) -> dict:
        return next(i for i in doc["ideas"] if i["id"] == idea_id)

    def test_margin_of_each_op(self) -> None:
        self.assertAlmostEqual(rd.margin_of(0.99, "<", 1.0), 0.01)
        self.assertEqual(rd.margin_of(0.99, "<=", 0.99), 0.0)
        self.assertAlmostEqual(rd.margin_of(2.0, ">", 1.0), 1.0)
        self.assertAlmostEqual(rd.margin_of(1.0, ">=", 1.5), -0.5)
        self.assertAlmostEqual(rd.margin_of(3.0, "==", 1.0), -2.0)
        self.assertRaises(ValueError, rd.margin_of, 1.0, "!=", 1.0)

    def test_passes_each_op(self) -> None:
        self.assertTrue(rd.passes(0.5, "<", 1.0))
        self.assertFalse(rd.passes(1.0, "<", 1.0))
        self.assertTrue(rd.passes(1.0, "<=", 1.0))
        self.assertFalse(rd.passes(1.1, "<=", 1.0))
        self.assertTrue(rd.passes(2.0, ">", 1.0))
        self.assertFalse(rd.passes(1.0, ">", 1.0))
        self.assertTrue(rd.passes(1.0, ">=", 1.0))
        self.assertFalse(rd.passes(0.9, ">=", 1.0))
        self.assertTrue(rd.passes(1.0, "==", 1.0))
        self.assertFalse(rd.passes(1.5, "==", 1.0))

    def test_baseline_classes(self) -> None:
        self.assertEqual(rd.baseline_classes(None), ["none"])
        self.assertEqual(rd.baseline_classes(""), ["none"])
        self.assertEqual(rd.baseline_classes("SAH and the per-view oracle"), ["sah", "oracle"])
        self.assertEqual(rd.baseline_classes("the longest axis heuristic"), ["heuristic"])
        self.assertEqual(rd.baseline_classes("the global best structure"), ["best_single"])
        self.assertEqual(rd.baseline_classes("best constant cell"), ["constant"])
        self.assertEqual(rd.baseline_classes("idea 09's recipe"), ["prior_idea"])
        self.assertEqual(rd.baseline_classes("something new"), ["other"])

    def test_longest_criterion_wins(self) -> None:
        criteria = [
            {"metric": "ratio_vs_sah", "op": "<", "threshold": 1.0},
            {"metric": "ratio_vs_sah_ci_upper", "op": "<=", "threshold": 0.99},
        ]
        key_metrics = {"ratio_vs_sah_ci_upper_seed7": 0.985, "ratio_vs_sah_seed7": 0.5}
        self.write_repo({
            "09_recursive_node_wise_predictor": verdict(
                "PASS", key_metrics, 1, 1, list_spec(criteria)),
        })
        doc = rd.load_ideas(self.root)
        rows = {r["key"]: r for r in self.idea(doc, "09_recursive_node_wise_predictor")["rows"]}
        upper = rows["ratio_vs_sah_ci_upper_seed7"]
        self.assertEqual(upper["criterion"], "ratio_vs_sah_ci_upper")
        self.assertAlmostEqual(upper["margin"], 0.005)
        self.assertTrue(upper["passes"])
        self.assertEqual(rows["ratio_vs_sah_seed7"]["criterion"], "ratio_vs_sah")

    def test_62_alias_rows_and_seed_rows(self) -> None:
        criteria = [
            {"metric": "ratio_vs_sah", "op": "<", "threshold": 1.0},
            {"metric": "ratio_vs_sah_ci_upper", "op": "<", "threshold": 1.0},
            {"metric": "ratio_vs_constant_ci_upper", "op": "<", "threshold": 1.0},
        ]
        key_metrics = {
            "rejitter_vs_sah_seed1337": 0.99467,
            "rejitter_vs_sah_ci_upper_seed1337": 0.99549,
            "rejitter_vs_constant_ci_upper_seed1337": 0.99605,
            "rejitter_vs_constant_seed1337": 0.99511,
        }
        self.write_repo({
            "62_classifier_rejittered_rays": verdict(
                "PASS", key_metrics, 3, 3, list_spec(criteria)),
        })
        self.write_gate_summary(
            "62_classifier_rejittered_rays", "04_summary", GATE_62)
        doc = rd.load_ideas(self.root)
        idea = self.idea(doc, "62_classifier_rejittered_rays")
        criterion = {r["key"]: r["criterion"] for r in idea["rows"]}
        self.assertEqual(criterion, {
            "rejitter_vs_sah_seed1337": "ratio_vs_sah",
            "rejitter_vs_sah_ci_upper_seed1337": "ratio_vs_sah_ci_upper",
            "rejitter_vs_constant_ci_upper_seed1337": "ratio_vs_constant_ci_upper",
        })
        self.assertTrue(idea["comparable"])
        self.assertEqual(idea["group"], "winning")
        self.assertIsNone(idea["failed_kind"])
        seed = idea["seed_rows"][0]
        self.assertEqual(len(idea["seed_rows"]), 3)
        self.assertEqual(seed["seed"], 1337)
        self.assertEqual(seed["label"], "classifier / SAH")
        self.assertEqual(seed["value"], 0.99467)
        self.assertEqual(seed["ci_low"], 0.99381)
        self.assertEqual(seed["ci_high"], 0.99549)
        self.assertEqual(
            seed["source"],
            "playground/_output/62_classifier_rejittered_rays/full/04_summary/gate_summary.md")

    def test_56_seed_table_is_first_under_heading(self) -> None:
        criteria = [{"metric": "ratio_vs_sah", "op": "<", "threshold": 1.0}]
        self.write_repo({
            "56_classifier_vs_sah": verdict(
                "PASS", {"classifier_vs_sah_cap_holdout_seed1337": 0.99459},
                3, 3, list_spec(criteria)),
        })
        self.write_gate_summary("56_classifier_vs_sah", "07_summary", GATE_56)
        doc = rd.load_ideas(self.root)
        idea = self.idea(doc, "56_classifier_vs_sah")
        self.assertEqual([s["seed"] for s in idea["seed_rows"]], [1337, 7, 42])
        self.assertEqual(idea["seed_rows"][0]["value"], 0.99459)
        self.assertEqual(idea["seed_rows"][2]["ci_high"], 0.9989)
        self.assertEqual(idea["rows"][0]["criterion"], "ratio_vs_sah")
        self.assertTrue(idea["rows"][0]["passes"])

    def test_fail_why_and_counts(self) -> None:
        criteria = [{"metric": "ratio_vs_sah", "op": "<", "threshold": 1.0}]
        self.write_repo({
            "01_axis_split_model1": verdict(
                "FAIL", {"ratio_vs_sah_seed1337": 1.02}, 0, 6,
                list_spec(criteria), "Detail."),
            "35_kmeans_bucket_gate": verdict(
                "INCOMPLETE", {}, None, None, None, "Stopped early. Nothing ran."),
        })
        doc = rd.load_ideas(self.root)
        fail = self.idea(doc, "01_axis_split_model1")
        self.assertEqual(fail["failed_kind"], "fail")
        self.assertAlmostEqual(fail["rows"][0]["margin"], -0.02)
        self.assertFalse(fail["rows"][0]["passes"])
        self.assertEqual(
            fail["why"],
            "It tested: Test idea. It met the gate on 0 of 6 seeds. The gate needed every seed.")
        self.assertEqual(
            [rd.plural("seed", 1), rd.plural("applicable entrant", 9), rd.plural("view x shell", 2),
             rd.plural("series", 2), rd.plural("scene", 2), rd.plural("mesh", 2)],
            ["seed", "applicable entrants", "view x shell combinations", "series", "scenes",
             "meshes"])
        none = self.idea(doc, "35_kmeans_bucket_gate")
        self.assertEqual(none["failed_kind"], "no_result")
        self.assertEqual(none["why"], "It has no result: Stopped early.")
        self.assertEqual(none["rows"], [])
        self.assertFalse(none["comparable"])
        self.assertIsNone(none["worst_margin"])
        self.assertEqual(fail["integrity"], "PASS")
        self.assertEqual(none["integrity"], "not checked")
        self.assertEqual(doc["counts"]["total"], 2)
        self.assertEqual(doc["counts"]["failed"], 2)
        self.assertEqual(doc["counts"]["fail"], 1)
        self.assertEqual(doc["counts"]["no_result"], 1)

    def test_dict_gate_spec_uses_all_criteria(self) -> None:
        spec = {
            "G1c": list_spec([{"metric": "median_delta_pp", "op": ">=", "threshold": 10.0}],
                             quantifier="every", unit="mesh"),
            "G2c": list_spec([{"metric": "median_P_cond", "op": "<=", "threshold": 0.0025}]),
        }
        spec["G1c"]["baseline"] = "planar depth oracle"
        spec["G2c"]["baseline"] = "the longest axis heuristic"
        self.write_repo({
            "27_svm_curved_occlusion_split": verdict(
                "FAIL", {"median_delta_pp_bunny": 6.9}, None, None, spec),
        })
        doc = rd.load_ideas(self.root)
        idea = self.idea(doc, "27_svm_curved_occlusion_split")
        self.assertIsNone(idea["quantifier"])
        self.assertIsNone(idea["unit"])
        self.assertEqual(len(idea["criteria"]), 2)
        self.assertAlmostEqual(idea["rows"][0]["margin"], -3.1)
        self.assertTrue(idea["partial"])
        self.assertEqual(idea["baseline_text"], "planar depth oracle; the longest axis heuristic")
        self.assertEqual(idea["baseline_classes"], ["oracle", "heuristic"])

    def test_37_aliases(self) -> None:
        criteria = [
            {"metric": "pooled_ray_reduction", "op": ">=", "threshold": 0.05},
            {"metric": "pooled_ray_reduction_vs_c1", "op": ">=", "threshold": 0.01},
        ]
        key_metrics = {
            "pooled_ray_reduction_e1_vs_c1": 0.0195,
            "pooled_ray_reduction_e1_vs_e0": -0.026,
        }
        self.write_repo({
            "37_per_instance_view_bucket": verdict(
                "FAIL", key_metrics, 0, 6, list_spec(criteria)),
        })
        doc = rd.load_ideas(self.root)
        rows = {r["key"]: r for r in self.idea(doc, "37_per_instance_view_bucket")["rows"]}
        vs_c1 = rows["pooled_ray_reduction_e1_vs_c1"]
        self.assertEqual(vs_c1["criterion"], "pooled_ray_reduction_vs_c1")
        self.assertAlmostEqual(vs_c1["margin"], 0.0095)
        self.assertTrue(vs_c1["passes"])
        vs_e0 = rows["pooled_ray_reduction_e1_vs_e0"]
        self.assertEqual(vs_e0["criterion"], "pooled_ray_reduction")
        self.assertAlmostEqual(vs_e0["margin"], -0.076)
        self.assertFalse(vs_e0["passes"])

    def test_write_data_round_trip(self) -> None:
        doc = {"families": [], "counts": {"total": 0}, "ideas": []}
        path = self.root / "figures" / "idea_reports" / "report_data.json"
        rd.write_data(doc, path)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), doc)


if __name__ == "__main__":
    unittest.main()

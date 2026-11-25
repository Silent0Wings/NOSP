"""Idea 191: the gate copy in run_flow.py against winner 81's frozen verdict, and the module-level Pipeline that the
docs generator reads (tools/docs/build_ideas_docs.py runs the flow file and needs a Pipeline in its namespace)."""
import json
from pathlib import Path

import run_flow as RF
from pipeline import Pipeline

REPO = Path(__file__).resolve().parents[3]
VERDICT_81 = REPO / "winning_ideas" / "_output" / "81_root_bvh_time_wider" / "full" / "verdict.json"


def test_gate_text_equals_the_frozen_verdict_of_81():
    assert RF.GATE_TEXT == json.loads(VERDICT_81.read_text(encoding="utf-8"))["gate"]


def test_pipeline_exists_at_module_level():
    assert isinstance(RF.PIPE, Pipeline)
    assert RF.PIPE.describe_gate()

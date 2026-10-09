"""Write a NOT_IMPLEMENTED verdict.json for an idea folder that has no flow yet.

Usage: python stub_verdict.py <idea_dir>      (exits 3, per PLAYGROUND_RULES.md)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flow_common as fc  # noqa: E402

idea = Path(sys.argv[1]).resolve()
raise SystemExit(fc.write_verdict(
    idea, "NOT_IMPLEMENTED", gate="not declared yet (declare it in README.md before the first full run)",
    detail="no scripts/run_flow.py yet; see README.md and the todo.md entry"))

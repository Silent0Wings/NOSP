"""Idea 191: the module names of idea 80 must resolve to idea 80's own modules after this flow imports the chain
(run_flow -> 81's sweep_core -> idea 80's run_flow, which does `import retime_core as R`)."""
import run_flow as RF


def test_idea80_sees_its_own_retime_module():
    RF._import_stack()
    assert hasattr(RF.F80.R, "header_problems")
    assert hasattr(RF.F80.R, "aa_ratio_problem")

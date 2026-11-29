"""Text checks of idea 230's tool source (cpp/src). The source is read as text only: nothing is compiled or run.

The checks name the flags, arm specs, file and CSV headers of section 3.6 of the plan, the declarations of sections 3.3
to 3.5, the six clock reads of RenderFrame, and the rule that RenderFrame and Decide never allocate.
"""
from __future__ import annotations

import re
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
SRC = IDEA / "cpp" / "src"
MAIN = SRC / "nosp_x230_splat_cells.cpp"
RASTER = SRC / "x230_raster.cpp"
POLICY = SRC / "x230_policy.cpp"
CELLS = SRC / "x230_cells.cpp"
KSPLAT = SRC / "x230_ksplat.cpp"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


MAIN_TEXT = _read(MAIN)
RASTER_TEXT = _read(RASTER)
POLICY_TEXT = _read(POLICY)
# Every source and header of the tool: names and literals may sit in any of them.
ALL_TEXT = "\n".join(_read(p) for p in sorted(SRC.glob("*.cpp")) + sorted(SRC.glob("*.hpp")))


def _body(text: str, signature: str) -> str:
    """The text of the function whose definition matches `signature` (a regex), from its `{` to the matching `}`."""
    m = re.search(signature, text)
    if m is None:
        return ""
    depth = 0
    for i in range(m.end() - 1, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[m.end() - 1:i + 1]
    return ""


RENDER_FRAME_BODY = _body(RASTER_TEXT, r"RenderFrame\([^)]*\)[^{;]*\{")
DECIDE_BODY = _body(POLICY_TEXT, r"\bDecide\([^)]*\)[^{;]*\{")


def test_the_tool_source_files_are_there():
    for path in (MAIN, RASTER, POLICY, CELLS, KSPLAT):
        assert path.is_file(), path.name


def test_the_tool_names_itself():
    assert 'kTool = "nosp_x230_splat_cells"' in MAIN_TEXT


def test_the_kept_flags_of_idea_219_are_there():
    for flag in ("--decode-report", "--look-dir", "--emit-views", "--views", "--quality-out", "--timing-out",
                 "--repeats", "--order-seed", "--dump-views", "--dump-dir", "--pilot-out", "--overhead-out"):
        assert flag in MAIN_TEXT, flag


def test_the_new_flags_are_there():
    for flag in ("--cells-depth", "--cells-out", "--policy", "--oracle", "--reorder-check-out", "--ladder",
                 "--truth-out", "--truth-cellfeat", "--infer-out", "--infer-dump", "--infer-calls"):
        assert flag in MAIN_TEXT, flag


def test_the_removed_flags_and_arms_are_gone():
    # ("inf" is not in this list: the tool still prints the text inf for an infinite number, which is not an arm.)
    for token in ('"--tune-out"', '"--stations"', '"--floor"', '"lean"'):
        assert token not in MAIN_TEXT, token


def test_the_arm_specs_are_there():
    for name in ("none", "level", "both", "both_model", "oracle_both"):
        assert f'"{name}"' in MAIN_TEXT, name
    for prefix in ("stop", "frustum", "cells"):
        assert f'"{prefix}:' in MAIN_TEXT or f'"{prefix}"' in MAIN_TEXT, prefix


def test_the_reorder_check_writes_its_three_fields():
    for field in ("views=", "psnr_min=", "max_abs_diff="):
        assert field in MAIN_TEXT, field


def test_the_truth_pass_writes_its_three_files():
    for name in ("truth.csv", "cellmax.f32", "cellfeat.f32"):
        assert name in ALL_TEXT, name


def test_the_truth_csv_header_names_its_columns():
    # The psnr_<rung> columns are built in a loop, so only their stem is a literal; the fixed columns are literal.
    assert "view_id,band,key,hit,f0,f1,f2,f3,f4,f5,f6,f7," in ALL_TEXT
    assert "psnr_" in ALL_TEXT
    # The tail is written as two adjacent string literals in the source.
    assert "full_tile_keys,splats_after_frustum,splats_contributing,cells_needed,splats_in_needed_cells," in ALL_TEXT
    assert "cells_in_frustum,splats_in_frustum_cells,ok" in ALL_TEXT


def test_the_timing_csv_header_is_as_the_plan_says():
    header = ("view_id,band,repeat,arm,total_ns,decide_ns,frustum_ns,emit_ns,sort_ns,blend_ns,tile_keys,ok,"
              "order_pos,hit,rung,cells_kept,splats_walked")
    assert header in ALL_TEXT
    assert "t.t[5] - t.t[0]" in ALL_TEXT  # the total is the last clock read minus the first


def test_the_quality_csv_adds_the_four_new_columns():
    assert "hit,rung,cells_kept,splats_walked" in ALL_TEXT


def test_the_inference_timing_names_its_parts_and_files():
    for part in ("key_lookup", "frustum_cells", "mask_rf", "mask_gbt", "level"):
        assert part in ALL_TEXT, part
    for field in ("_ns_median=", "_ns_max=", "views=", "calls="):
        assert field in ALL_TEXT, field
    assert "view_id,key,hit,level_pred,rung_model,rf_bits,gbt_bits,frustum_bits" in ALL_TEXT


def test_the_declared_names_of_the_cells_policy_and_raster_exist():
    for name in ("BuildCells", "WriteCellsJson", "MakeViewPose", "ViewFeatures", "CellFeatures", "FrustumCells",
                 "Decide", "RenderFrame", "RenderLadder", "LadderImage", "MaxContribution", "kMaskWords",
                 "kMaxCellDepth", "kViewFeatures", "kCellFeatures", "kMaskInputs", "kMaxLadder"):
        assert name in ALL_TEXT, name


def test_the_policy_and_oracle_readers_exist():
    assert "Load(" in POLICY_TEXT
    assert "FindKey" in ALL_TEXT and "RungOf" in ALL_TEXT and "LevelPred" in ALL_TEXT
    assert "2301" in ALL_TEXT and "2302" in ALL_TEXT  # policy and oracle magic numbers


def test_render_frame_has_six_clock_reads():
    # The raster reads the clock through its Stamp(times, i) helper; RenderFrame and the stage helper it shares with
    # the ladder pass hold the six reads 0 to 5 between them.
    assert RENDER_FRAME_BODY, "RenderFrame not found"
    reads = set(re.findall(r"Stamp\(times,\s*(\d)\)", RASTER_TEXT))
    assert reads == {"0", "1", "2", "3", "4", "5"}, reads


def test_render_frame_and_decide_are_found():
    assert RENDER_FRAME_BODY, "RenderFrame not found"
    assert DECIDE_BODY, "Decide not found"
    assert "noexcept" in POLICY_TEXT


def test_no_allocation_inside_render_frame_or_decide():
    forbidden = re.compile(r"\bnew\s|\.push_back\(|\.emplace_back\(|\.resize\(")
    assert forbidden.search(RENDER_FRAME_BODY) is None
    assert forbidden.search(DECIDE_BODY) is None

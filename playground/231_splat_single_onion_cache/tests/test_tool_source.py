"""Text checks of idea 231's tool source (cpp/src and cpp/CMakeLists.txt). The source is read as text only: nothing is
compiled or run.

The checks name the flags, arm specs, file names and CSV headers of section 3.6 of the plan, the declarations of
sections 3.2 to 3.5, the six clock reads of RenderFrame, the magic numbers of the policy, oracle, onion and network
files, and the rule that the per-frame code never allocates.
"""
from __future__ import annotations

import re
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
CPP = IDEA / "cpp"
SRC = CPP / "src"
MAIN = SRC / "nosp_x231_splat_onion.cpp"
RASTER = SRC / "x231_raster.cpp"
POLICY = SRC / "x231_policy.cpp"
POLICY_HDR = SRC / "x231_policy.hpp"
CELLS = SRC / "x231_cells.cpp"
KSPLAT = SRC / "x231_ksplat.cpp"
ONION = SRC / "x231_onion.cpp"
NET = SRC / "x231_net.cpp"
CMAKE = CPP / "CMakeLists.txt"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def _joined(text: str) -> str:
    """The text with adjacent string literals joined, so a CSV header split over two lines still reads as one."""
    return re.sub(r'"\s*"', "", text)


MAIN_TEXT = _read(MAIN)
RASTER_TEXT = _read(RASTER)
POLICY_TEXT = _read(POLICY)
# Every source and header of the tool: names and literals may sit in any of them.
ALL_TEXT = "\n".join(_read(p) for p in sorted(SRC.glob("*.cpp")) + sorted(SRC.glob("*.hpp")))
JOINED = _joined(ALL_TEXT)


def _body(text: str, signature: str) -> str:
    """The text of the first definition matching `signature` (a regex), from its opening brace to the matching one."""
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
ONION_DECIDE_BODY = _body(_read(ONION), r"\bvoid\s+OnionDecide\([^)]*\)[^{;]*\{")
STORE_BODY = _body(_read(ONION), r"\bbool\s+(?:OnionTable::)?Store\s*\([^)]*\)[^{;]*\{")
FORWARD_BODY = _body(_read(NET), r"\bvoid\s+(?:Net::)?Forward\s*\([^)]*\)[^{;]*\{")


def test_the_tool_source_files_are_there():
    for path in (MAIN, RASTER, POLICY, POLICY_HDR, CELLS, KSPLAT, ONION, NET, CMAKE):
        assert path.is_file(), path.name


def test_the_tool_names_itself():
    assert 'kTool = "nosp_x231_splat_onion"' in MAIN_TEXT


def test_the_cmake_target_and_sources_are_listed():
    text = _read(CMAKE)
    assert "nosp_x231_splat_onion" in text
    for name in ("src/nosp_x231_splat_onion.cpp", "src/x231_raster.cpp", "src/x231_ksplat.cpp", "src/x231_cells.cpp",
                 "src/x231_policy.cpp", "src/x231_onion.cpp", "src/x231_net.cpp"):
        assert name.replace("/", "\\") in text or name in text, name


def test_the_kept_flags_of_idea_230_are_there():
    for flag in ("--decode-report", "--look-dir", "--emit-views", "--views", "--quality-out", "--timing-out",
                 "--repeats", "--order-seed", "--dump-views", "--dump-dir", "--pilot-out", "--overhead-out",
                 "--cells-depth", "--cells-out", "--policy", "--oracle", "--reorder-check-out", "--ladder",
                 "--truth-out", "--truth-cellfeat", "--infer-out", "--infer-dump", "--infer-calls"):
        assert flag in MAIN_TEXT, flag


def test_the_new_flags_are_there():
    for flag in ("--onion", "--model", "--net", "--force-route", "--zone-out", "--net-dump", "--keep-dump"):
        assert flag in MAIN_TEXT, flag


def test_the_force_route_values_are_there():
    for value in ("l0", "l1", "l2", "model"):
        assert f'"{value}"' in MAIN_TEXT, value


def test_the_removed_flags_and_arms_are_gone():
    # ("inf" is not in this list: the tool still prints the text inf for an infinite number, which is not an arm.)
    for token in ('"--tune-out"', '"--stations"', '"--floor"', '"lean"'):
        assert token not in MAIN_TEXT, token


def test_the_arm_specs_of_idea_230_are_there():
    for name in ("none", "level", "both", "both_model", "oracle_both"):
        assert f'"{name}"' in MAIN_TEXT, name
    for prefix in ("stop", "frustum", "cells"):
        assert f'"{prefix}:' in MAIN_TEXT or f'"{prefix}"' in MAIN_TEXT, prefix


def test_the_new_onion_arm_specs_are_there():
    for name in ("onion", "onion_cold", "onion_net", "no_layers"):
        assert f'"{name}"' in MAIN_TEXT, name


def test_the_arm_kinds_of_the_policy_include_the_four_new_kinds():
    text = _read(POLICY_HDR)
    for kind in ("Fixed", "Frustum", "Cells", "Level", "Both", "BothModel", "OracleBoth", "Onion", "OnionCold",
                 "OnionNet", "NoLayers"):
        assert re.search(rf"\b{kind}\b", text), kind


def test_the_reorder_check_writes_its_three_fields():
    for field in ("views=", "psnr_min=", "max_abs_diff="):
        assert field in MAIN_TEXT, field


def test_the_truth_pass_writes_its_three_files():
    for name in ("truth.csv", "cellmax.f32", "cellfeat.f32"):
        assert name in ALL_TEXT, name


def test_the_truth_csv_header_has_the_zkey_column_after_key():
    # The psnr_<rung> columns are built in a loop, so only their stem is a literal; the fixed columns are literal.
    assert "view_id,band,key,zkey,hit,f0,f1,f2,f3,f4,f5,f6,f7," in JOINED
    assert "psnr_" in JOINED
    # The tail is written as two adjacent string literals in the source.
    assert "full_tile_keys,splats_after_frustum,splats_contributing,cells_needed,splats_in_needed_cells," in JOINED
    assert "cells_in_frustum,splats_in_frustum_cells,ok" in JOINED


def test_the_timing_csv_header_is_as_the_plan_says():
    header = ("view_id,band,repeat,arm,total_ns,decide_ns,frustum_ns,emit_ns,sort_ns,blend_ns,tile_keys,ok,"
              "order_pos,hit,rung,cells_kept,splats_walked,route,probes,model_ns")
    assert header in JOINED
    assert "t.t[5] - t.t[0]" in JOINED  # the total is the last clock read minus the first


def test_the_quality_csv_adds_the_route_and_probe_columns():
    assert "hit,rung,cells_kept,splats_walked" in JOINED
    assert "route,probes" in JOINED


def test_the_zone_csv_header_is_as_the_plan_says():
    assert "view_id,zkey,in_domain,probes,lvl_min,net_lvl_min,rf_bits,ok" in JOINED


def test_the_zone_and_keep_files_have_their_names():
    for name in ("zone.csv", "zone_rf.u64", "zone_gbt.f32", "zone_net.f32"):
        assert name in ALL_TEXT, name
    assert "keep_" in MAIN_TEXT
    assert ".u64" in ALL_TEXT


def test_the_inference_timing_names_its_parts_and_fields():
    for part in ("key_lookup", "frustum_cells", "mask_rf", "mask_gbt", "level"):
        assert part in ALL_TEXT, part
    for part in ("onion_lookup", "zone_rf", "zone_gbt", "zone_net", "net_forward", "store"):
        assert part in ALL_TEXT, part
    for field in ("_ns_median=", "_ns_max=", "views=", "calls="):
        assert field in ALL_TEXT, field
    assert "view_id,key,hit,level_pred,rung_model,rf_bits,gbt_bits,frustum_bits" in JOINED


def test_the_magic_numbers_of_the_files_are_there():
    # policy 2301 and oracle 2302 (idea 230's), onion 2311 and network 2312 (this idea's).
    for magic in ("2301", "2302", "2311", "2312"):
        assert magic in ALL_TEXT, magic


def test_the_declared_names_of_the_cells_policy_and_raster_exist():
    for name in ("BuildCells", "WriteCellsJson", "MakeViewPose", "ViewFeatures", "CellFeatures", "FrustumCells",
                 "Decide", "RenderFrame", "RenderLadder", "LadderImage", "MaxContribution", "kMaskWords",
                 "kMaxCellDepth", "kViewFeatures", "kCellFeatures", "kMaskInputs", "kMaxLadder"):
        assert name in ALL_TEXT, name


def test_the_onion_and_net_names_exist():
    for name in ("OnionTable", "OnionRuntime", "OnionInfo", "OnionDecide", "ZoneTrees", "ZoneNet", "ProbePose",
                 "ResetWritten", "Layer2Mask", "RungOfNet", "NetTau", "kTableCapacity", "kMaxProbes", "kNetInputs"):
        assert name in ALL_TEXT, name


def test_the_policy_and_oracle_readers_exist():
    assert "Load(" in POLICY_TEXT
    assert "FindKey" in ALL_TEXT and "RungOf" in ALL_TEXT and "LevelPred" in ALL_TEXT


def test_the_raster_frame_fields_exist():
    for field in ("onion", "forceRoute", "route", "probes", "modelNs"):
        assert re.search(rf"\b{field}\b", RASTER_TEXT), field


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


def test_the_onion_decide_store_and_forward_are_found():
    assert ONION_DECIDE_BODY, "OnionDecide not found"
    assert STORE_BODY, "OnionTable::Store not found"
    assert FORWARD_BODY, "Net::Forward not found"


def test_the_raster_calls_onion_decide_for_the_four_onion_kinds():
    assert "OnionDecide(" in RASTER_TEXT
    assert "Decide(" in RASTER_TEXT


def test_no_allocation_inside_the_per_frame_code():
    forbidden = re.compile(r"\bnew\s|\.push_back\(|\.emplace_back\(|\.resize\(")
    assert forbidden.search(RENDER_FRAME_BODY) is None
    assert forbidden.search(DECIDE_BODY) is None
    assert forbidden.search(ONION_DECIDE_BODY) is None
    assert forbidden.search(STORE_BODY) is None
    assert forbidden.search(FORWARD_BODY) is None

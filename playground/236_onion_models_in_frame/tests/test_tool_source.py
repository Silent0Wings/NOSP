"""Text checks of idea 236's tool source (cpp/src and cpp/CMakeLists.txt). The source is read as text only: nothing is
compiled or run.

The checks name the flags, the pair arm specs, the two CSV headers and the sources that the tool takes from idea 231's
folder by path. They prove that the copy changed only what section 3.2 of the plan lists.
"""
from __future__ import annotations

import re
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
CPP = IDEA / "cpp"
SRC = CPP / "src"
MAIN = SRC / "nosp_x236_onion_frame.cpp"
CMAKE = CPP / "CMakeLists.txt"
BUILD = CPP / "build_tool.bat"
PARENT_SRC = IDEA.parents[0] / "231_splat_single_onion_cache" / "cpp" / "src"
SIX_PARENT_SOURCES = ("x231_raster.cpp", "x231_ksplat.cpp", "x231_cells.cpp", "x231_policy.cpp", "x231_onion.cpp",
                      "x231_net.cpp")


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def _joined(text: str) -> str:
    """The text with adjacent string literals joined, so a CSV header split over two lines still reads as one."""
    return re.sub(r'"\s*"', "", text)


MAIN_TEXT = _read(MAIN)
CMAKE_TEXT = _read(CMAKE)
BUILD_TEXT = _read(BUILD)
JOINED = _joined(MAIN_TEXT)


def test_the_tool_source_files_are_there():
    for path in (MAIN, CMAKE, BUILD):
        assert path.is_file(), path.name
    for name in SIX_PARENT_SOURCES:
        assert (PARENT_SRC / name).is_file(), name


def test_the_tool_names_itself():
    assert 'kTool = "nosp_x236_onion_frame"' in MAIN_TEXT


def test_the_cmake_target_is_named_and_builds_the_main_file():
    assert "nosp_x236_onion_frame" in CMAKE_TEXT
    assert "src/nosp_x236_onion_frame.cpp" in CMAKE_TEXT.replace("\\", "/")


def test_cmake_names_the_six_winner_sources_by_the_parent_path():
    text = CMAKE_TEXT.replace("\\", "/")
    assert "playground/231_splat_single_onion_cache/cpp/src" in text
    for name in SIX_PARENT_SOURCES:
        assert f'"${{X231_SRC}}/{name}"' in text, name


def test_cmake_has_no_local_copy_of_the_winner_sources():
    local = sorted(p.name for p in SRC.glob("x231_*"))
    assert local == [], local
    text = CMAKE_TEXT.replace("\\", "/")
    for name in SIX_PARENT_SOURCES:
        assert f"src/{name}" not in text, name


def test_cmake_names_the_winner_source_folder_as_an_include_directory():
    assert re.search(r"target_include_directories\(nosp_x236_onion_frame PRIVATE[^)]*X231_SRC", CMAKE_TEXT, re.S)


def test_build_tool_targets_the_x236_folder_and_the_target():
    assert "build-variants\\x236" in BUILD_TEXT
    assert "--target nosp_x236_onion_frame" in BUILD_TEXT


def test_the_kept_flags_of_idea_231_are_there():
    for flag in ("--decode-report", "--look-dir", "--emit-views", "--views", "--quality-out", "--timing-out",
                 "--repeats", "--order-seed", "--dump-views", "--dump-dir", "--pilot-out", "--overhead-out",
                 "--cells-depth", "--cells-out", "--policy", "--oracle", "--reorder-check-out", "--ladder",
                 "--truth-out", "--truth-cellfeat", "--infer-out", "--infer-dump", "--infer-calls", "--onion",
                 "--model", "--net", "--force-route", "--zone-out", "--net-dump", "--keep-dump"):
        assert flag in MAIN_TEXT, flag


def test_the_new_flag_onion_miss_is_there_and_stored():
    assert '"--onion-miss"' in MAIN_TEXT
    assert "onionMissPath" in MAIN_TEXT


def test_the_force_route_with_timing_is_still_refused():
    assert "--force-route is refused with --timing-out" in JOINED
    assert "o.forceRoute >= 0 && !o.timingOut.empty()" in JOINED


def test_the_four_pair_specs_map_to_the_kinds_and_roles_of_the_plan():
    # Each row: spec, kind, pair id, role (1 miss, 2 read), as section 3.2 lists them.
    rows = {
        "miss_trees": ("Onion", "0", "1"),
        "read_trees": ("Onion", "0", "2"),
        "miss_net": ("OnionNet", "1", "1"),
        "read_net": ("OnionNet", "1", "2"),
    }
    for spec, (kind, pair, role) in rows.items():
        pattern = rf'\{{\s*"{spec}",\s*x231::ArmKind::{kind},\s*{pair},\s*{role}\s*\}}'
        assert re.search(pattern, JOINED), spec


def test_the_pair_fields_exist_on_the_arm_spec():
    assert re.search(r"int\s+pairId\s*=\s*-1;", MAIN_TEXT)
    assert re.search(r"int\s+pairRole\s*=\s*0;", MAIN_TEXT)


def test_the_original_arm_specs_are_still_there():
    for name in ("none", "level", "both", "both_model", "oracle_both", "onion", "onion_cold", "onion_net",
                 "no_layers"):
        assert f'"{name}"' in MAIN_TEXT, name


def test_the_pair_arms_are_refused_with_force_route_and_keep_dump():
    assert "is refused with --force-route" in JOINED
    assert "is refused with --keep-dump" in JOINED


def test_the_read_arm_needs_its_miss_arm_earlier():
    assert "needs its miss arm earlier in the --arm list" in JOINED


def test_the_pair_arm_needs_the_miss_file():
    assert "needs --onion-miss" in JOINED


def test_the_pair_helpers_exist_and_are_called_where_the_plan_says():
    for name in ("ResetPairs", "FixPairOrder", "UsedOf", "StoreFullOf"):
        assert name in MAIN_TEXT, name
    # Reset before the arms of every view (quality and dump passes) and before the arms of every (view, repeat).
    assert MAIN_TEXT.count("ResetPairs(o.arms, rt);") >= 3
    # The shuffle is followed by the pair fix in the timed loop.
    assert re.search(r"ShuffleArmOrder\(order,[^;]*\);\s*FixPairOrder\(order, o\.arms\);", MAIN_TEXT)


def test_warm_arms_skip_the_pair_arms():
    assert re.search(r"OnionCold\s*\|\|\s*a\.pairRole\s*!=\s*0", MAIN_TEXT)


def test_the_load_takes_the_miss_file_for_the_pair_arms():
    assert re.search(r"a\.pairId\s*>=\s*0\s*\?\s*o\.onionMissPath\s*:\s*o\.onionPath", MAIN_TEXT)


def test_the_timing_csv_header_ends_with_used_after_and_store_full():
    assert "probes,model_ns,used_after,store_full" in JOINED


def test_the_quality_csv_header_ends_with_used_after_and_store_full():
    assert "route,probes,used_after,store_full" in JOINED


def test_the_quality_csv_header_keeps_the_old_columns():
    assert "view_id,band,arm,tile_keys,splats_after_frustum,splats_after_cutoff,blend_ops,psnr_vs_full" in JOINED
    assert "cut_z,ok,hit,rung,cells_kept,splats_walked,route,probes" in JOINED


def test_the_timing_csv_header_keeps_the_old_columns():
    header = ("view_id,band,repeat,arm,total_ns,decide_ns,frustum_ns,emit_ns,sort_ns,blend_ns,tile_keys,ok,"
              "order_pos,hit,rung,cells_kept,splats_walked,route,probes,model_ns")
    assert header in JOINED


def test_the_timing_row_has_the_two_new_fields():
    assert re.search(r"long\s+long\s+usedAfter\s*=\s*-1;", MAIN_TEXT)
    assert re.search(r"int\s+storeFull\s*=\s*0;", MAIN_TEXT)


def test_the_clock_is_read_outside_the_new_calls():
    # The new reads happen after the frame returns; the total stays the last clock read minus the first.
    assert "t.t[5] - t.t[0]" in MAIN_TEXT
    assert "StoreFullOf(o.arms[a], rt)" in MAIN_TEXT


def test_the_tool_does_not_allocate_in_the_new_per_frame_helpers():
    forbidden = re.compile(r"\bnew\s|\.push_back\(|\.emplace_back\(|\.resize\(")
    for name in ("UsedOf", "StoreFullOf", "ResetPairs", "FixPairOrder"):
        match = re.search(rf"\b{name}\([^)]*\)[^{{;]*\{{", MAIN_TEXT)
        assert match is not None, name
        depth = 0
        end = match.end() - 1
        for i in range(match.end() - 1, len(MAIN_TEXT)):
            if MAIN_TEXT[i] == "{":
                depth += 1
            elif MAIN_TEXT[i] == "}":
                depth -= 1
                if depth == 0:
                    end = i
                    break
        body = MAIN_TEXT[match.end() - 1:end + 1]
        assert forbidden.search(body) is None, name


def test_no_placeholder_words_in_the_source():
    assert "TODO" not in MAIN_TEXT
    assert chr(0x2014) not in MAIN_TEXT

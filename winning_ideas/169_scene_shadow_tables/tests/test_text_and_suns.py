"""Text outputs and pins of idea 169: the seeded sun directions (asserted equal to the config), the conditional wording,
the shadow check lines, the mesh table format and the pins."""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import flow_math as F  # noqa: E402

CFG = json.loads((IDEA / "configs" / "scene_shadow_tables.json").read_text(encoding="utf-8"))
HEX = re.compile(r"^[0-9a-f]{64}$")


def _seeded_sun(seed: int):
    """The plan's rule (section 11): python random.Random(seed), azimuth uniform in [0, 360) first, then elevation."""
    import random
    rng = random.Random(seed)
    az = rng.uniform(0.0, 360.0)
    el = rng.uniform(30.0, 70.0)
    return f"{az:.4f},{el:.4f}"


def test_the_seeded_suns_are_the_config_values():
    for seed, want in CFG["sun_seed_dirs"].items():
        assert _seeded_sun(int(seed)) == want
    assert CFG["sun_seed_dirs"]["1337"] == "222.3910,51.3306"


def test_suns_stay_in_the_plan_range():
    for seed in CFG["seeds"]:
        az, el = F.parse_sun(CFG["sun_seed_dirs"][str(seed)])
        assert 0.0 <= az < 360.0 and 30.0 <= el < 70.0


def test_conditional_rows_beat_both_only_when_both_medians_are_below_one():
    rows = F.conditional_rows({
        ("S10", "moving_1p0", "t_sun"): {"shadow_all": [0.9, 0.95, 0.92], "grp_frustum_tuned": [1.1, 1.2, 1.05]},
        ("S40", "moving_1p0", "t_sun"): {"shadow_all": [0.9, 0.8], "grp_frustum_tuned": [0.95, 0.9]}})
    by_size = {r["size"]: r for r in rows}
    assert by_size["S10"]["beats_both"] is False and by_size["S40"]["beats_both"] is True


def test_conditional_wording_never_says_only():
    cells = [{"size": "S10", "beats_both": True}, {"size": "S40", "beats_both": False}]
    for c in cells:
        c.update({"set": "moving_1p0", "median_vs_shadow_all": 0.9, "median_vs_grp_frustum_tuned": 0.9})
    text = F.conditional_summary(cells) + " " + " ".join(F.cell_wording(c, "1.0 deg per frame") for c in cells)
    assert "only" not in text.lower()
    assert "does not beat both baselines" in F.cell_wording(cells[1], "1.0 deg per frame")
    assert "beats both baselines" in F.cell_wording(cells[0], "1.0 deg per frame")


def test_shadow_check_line_parses():
    arm, pct = F.shadow_check_ok(
        "[x169] SHADOW_CHECK arm=t_sun sun=1,2 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000")
    assert arm == "t_sun" and pct == 0.0


def test_the_stats_reader_skips_the_kernel_line():
    meta, rows = F.read_rows("# tool=x\n# renderer=RTX 3080\narm,objects_drawn_per_frame\nshadow_all,10\n"
                             "kernel_avx2_vs_scalar_differing_groups=0 of 35493\n")
    assert meta["renderer"] == "RTX 3080" and len(rows) == 1 and rows[0]["arm"] == "shadow_all"


def test_the_mesh_table_is_in_the_tools_format_with_nine_meshes():
    lines = [ln.split() for ln in (IDEA / "configs" / "meshes_sun_tables.txt").read_text(encoding="utf-8").splitlines()
             if ln.strip() and not ln.startswith("#")]
    assert len(lines) == 9
    assert [int(ln[0]) for ln in lines] == list(range(9))
    assert all(len(ln) == 8 and ln[7].endswith(".sun.bin") for ln in lines)


def test_every_pin_is_a_64_hex_sha256_of_an_existing_file():
    pins = CFG["pins"]
    assert len(pins) == 29
    for rel, want in pins.items():
        assert HEX.match(want or ""), f"{rel} is not pinned"
        assert (REPO / rel).is_file(), f"{rel} is missing"


def test_the_pins_cover_the_meshes_the_tables_and_the_scene_texts():
    pins = CFG["pins"]
    assert sum(1 for k in pins if "/04_merge/" in k and k.endswith(".obj")) == 9
    assert sum(1 for k in pins if k.endswith(".sun.bin")) == 9
    assert sum(1 for k in pins if k.endswith(".scene.txt")) == 3
    assert sum(1 for k in pins if "/scene_build/" in k) == 10
    assert sum(1 for k in pins if k.endswith("nosp_x169_scene_shadow_tables.cpp")) == 1


def test_the_pinned_tool_source_is_the_file_on_disk():
    src = REPO / CFG["tool_source"]
    assert hashlib.sha256(src.read_bytes()).hexdigest() == CFG["pins"][CFG["tool_source"]]

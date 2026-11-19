"""The flow's reading of the tool's pyramid check: the machine line PYR_CHECK, fed the exact text the tool printed on the
quick run (2026-11-19), with and without the new line."""
import pytest

import flow_math as F

HUMAN_TEXT = """[x149] renderer: NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2 (GL 4.3)
[x149] pyramid self-check (GPU arm): 300 frames of the path, 10 objects, playground/_output/166_real_scene_harness/scene_build/S10.scene.txt
[x149] reference: 1274 object-frames with a visible pixel; the arm drew 1523 object-frames
[x149] WRONGLY DROPPED by the pyramid arm: 0 object-frames (0.0000 % of the reference's) in 0 frames, first at frame -1
[x149] twin check: 0 object-frames where obj_frustum_pyr_b kept a different object (target 0)
"""
MACHINE = "PYR_CHECK visible=1274 drawn=1523 dropped=0 dropped_frames=0 twin_diff=0\n"


def test_reads_the_machine_line_after_the_human_lines():
    got = F.parse_pyr_check(HUMAN_TEXT + MACHINE)
    assert got == {"visible": 1274, "drawn": 1523, "dropped": 0, "dropped_frames": 0, "twin_diff": 0}


def test_reads_a_check_with_drops_and_twin_differences():
    text = "PYR_CHECK visible=651 drawn=800 dropped=3 dropped_frames=2 twin_diff=1\n"
    got = F.parse_pyr_check(text)
    assert (got["visible"], got["dropped"], got["twin_diff"]) == (651, 3, 1)


def test_the_human_lines_alone_are_refused():
    """The old wording is not parsed: a log without the machine line is an error, never a silent zero."""
    with pytest.raises(ValueError):
        F.parse_pyr_check(HUMAN_TEXT)


def test_two_machine_lines_are_refused():
    with pytest.raises(ValueError):
        F.parse_pyr_check(MACHINE + MACHINE)


def test_a_line_with_a_prefix_is_not_taken_for_the_machine_line():
    with pytest.raises(ValueError):
        F.parse_pyr_check("[x149] " + MACHINE)

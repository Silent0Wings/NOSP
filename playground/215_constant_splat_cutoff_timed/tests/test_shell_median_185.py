"""Tests of the shell-median source: idea 185's own shell_median is loaded by path and gives the medians of the
training views per shell; the search path is left as it was; when idea 185's pinned arrays are on disk, the config's
three medians equal the recomputed ones to the config's tolerance. Small: a toy table, and one small file read."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

np = pytest.importorskip("numpy")

import const_core as CC  # noqa: E402
import shell_median_185 as SM  # noqa: E402

CFG = json.loads((IDEA / "configs" / "flow.json").read_text(encoding="utf-8"))
ARRAYS = SM.REPO / CFG["source_dirs"]["full"] / CFG["source_files"]["arrays"]

needs_185 = pytest.mark.skipif(not SM.BASELINES_185.is_file(), reason="idea 185's baselines.py is not on disk")


def test_the_source_file_is_idea_185s_baselines():
    assert SM.BASELINES_185.parts[-3:] == ("185_splat_cutoff_matched_quality", "scripts", "baselines.py")
    assert SM.REPO == IDEA.parents[1]


def test_a_missing_source_file_is_an_error():
    with pytest.raises(FileNotFoundError):
        SM.load_shell_median(IDEA / "no_such_file.py")


@needs_185
def test_idea_185s_function_gives_the_train_median_per_shell_and_leaves_the_search_path():
    before = list(sys.path)
    fn = SM.load_shell_median()
    assert sys.path == before
    t = np.array([0.1, 0.2, 0.3, 0.9, 0.5, 0.7])
    shell = np.array([0, 0, 0, 1, 1, 1])
    train = np.array([0, 1, 2, 3, 4])  # the last view (0.7) is not a training view
    med = fn(t, shell, train)
    assert med == {0: pytest.approx(0.2), 1: pytest.approx(0.7)}
    assert CC.median_problems({int(k): float(v) for k, v in med.items()}, [0.2, 0.7]) == []


@needs_185
def test_the_config_medians_equal_the_recomputed_ones_when_the_arrays_are_on_disk():
    if not ARRAYS.is_file():
        pytest.skip("idea 185's full arrays.npz is not on disk")
    recomputed = SM.recompute(ARRAYS)
    assert CC.median_problems(recomputed, CFG["shell_median"], float(CFG["shell_median_tolerance"])) == []

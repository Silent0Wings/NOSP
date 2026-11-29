"""Idea 223 on the user's statue: the learned surface for the shadow-ray feature (the app's feature 223).

The surface is winner 183's atlas field and its stored mask, trained on the session's mesh by idea 183's adapter
(ideas/x183.py), which calls idea 179's field code and tool by path. Nothing is copied and nothing is trained on the CPU
(field_train_gpu.resolve_cuda raises without CUDA). This adapter only gives the session the idea number 223: the runner's
watchdog and its estimate look the idea up by that number (estimate.py has the 223 branch, the same stages as 183).

Stages and layout are those of idea 183's session (see ideas/x183.py): 01_rig, 05_views, 04_labels, then
06_train/<m>/seed1337/atlas.x179f.bin and mask.x179m.bin, and 07_check/<m>/equal.json and atlas_check.txt.
The shadow-ray feature (winner 223, gate: faster than plain any-hit shadow rays on at least 4 of 5 statues) reads those files.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from . import x183 as X183
from .common import Stage


def settings(idea: str, quick: bool, seeds: Optional[Sequence[int]]) -> Dict[str, Any]:
    """Idea 183's settings (the same views, the same field), with the use written in."""
    s = X183.settings(idea, quick, seeds)
    s.update({"use": "winner 223 shadow rays: the learned surface of this statue (the atlas and the stored mask)"})
    return s


def expected_files(idea: str, sess) -> List[str]:
    """The files of idea 183's session (the runner lists the ones that exist in session.json)."""
    return X183.expected_files(idea, sess)


def stages(idea: str, s: Dict[str, Any]) -> List[Stage]:
    """Idea 183's five stages: rig, labels, train, widen, check."""
    return X183.stages(idea, s)

"""Winner 238 on the user's own splat scene: winner 232's session with winner 238's settings (a 28 dB picture floor).

Winner 238 is winner 232's rule (cells outside the view skipped, a stop level per view from a zone cache, level trees on a
miss) with the floor lowered from 30 dB to 28 dB. Its stages are those of the 232 entry (ideas/x232.py); this module loads
a second copy of that module and points it at winner 238's own folder, config and fit script (read only). The app's feature
238 reads the same two files, 01_policy/<name>/frame.txt and policy.bin.

Not measured here: speed. The recorded speed of winner 238 is for its four scenes (winning_ideas/238_.../GRADUATION.md).
Device: the renders and the tree fits run on the CPU, as the winner's own run did; no network is trained or run.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from . import x232
from .common import WINNERS, Stage

IDEA_238 = WINNERS / "238_splat_view_stop_floor_28"
_NAME = __package__ + "._x232_as_238"


def _impl():
    """A second copy of the 232 module with winner 238's folder and config (the 232 entry itself is not changed)."""
    if _NAME in sys.modules:
        return sys.modules[_NAME]
    spec = importlib.util.spec_from_file_location(_NAME, Path(x232.__file__))
    module = importlib.util.module_from_spec(spec)
    sys.modules[_NAME] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(_NAME, None)
        raise
    module.WINNER = "238"
    module.IDEA_232 = IDEA_238
    module.CONFIG = IDEA_238 / "configs" / "frustum_view_stop.json"
    return module


def settings(idea: str, quick: bool, seeds: Optional[Sequence[int]]) -> Dict[str, Any]:
    s = _impl().settings(idea, quick, seeds)
    s["model"] = "zone cache of stop levels + level trees at a 28 dB floor (CPU, as the record)"
    s["base_idea"] = "232"
    return s


def configure(s: Dict[str, Any], idea: str, args, mesh_src: Path, sessions_dir: Path) -> None:
    _impl().configure(s, idea, args, mesh_src, sessions_dir)


def expected_files(idea: str, sess) -> List[str]:
    return _impl().expected_files(idea, sess)


def stages(idea: str, s: Dict[str, Any]) -> List[Stage]:
    return _impl().stages(idea, s)

"""
Idea 135 (idea 134b: idea 134's usable-network rule, plus a far-training-view test, owner decision 52, 2026-11-15). Pure:
numpy only, no random draw, no import of another idea by name. Idea 134's usable_core is loaded by path (never edited, never
copied): its gate copy, its retry-seed helpers and its guard (idea 121's rule, `degenerate_reason`) are used as they are.

Why: idea 134's guard reads each network on its own VALIDATION views (the held-out tenth of the training poses, far filter).
Idea 100's seed-1337 network on T100k_1 looks usable there, but the held-out far cap views (idea 96's cap_far_rows, read by
ideas 114, 121, 122) show it keeps every node. The new test reads the same network on the TRAINING split's far views, the
training poses at the same distance shells as the held-out far cap views, so no held-out view is used to choose a seed.

    GATE, DECLARED              idea 100's gate sentence (idea 134's verbatim copy) and its declaration note
    far_training_positions      positions (into the training rows) of the training poses at the far shells, in order
    keep_mask                   the drawn mask of a walk: kept groups plus every non-removable group
    usable_reason               the combined verdict of an attempt: the validation-view guard and the far-training-view
                                guard, both must pass; returns (combined, validation, far), '' when usable

The far test is the same degenerate criterion as idea 134's validation test (idea 121's guard, which idea 114's "keeps or
drops every node on every view" is an instance of): the mask keeps or drops everything, is the same on every view, is the
complement of the removable cells, or has more than 90 % of its views on one mask.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Sequence, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
PLAYGROUND = IDEA.parent


def _load_134() -> ModuleType:
    """Idea 134's usable_core under a private name. Loaded once; the name is kept in sys.modules."""
    name = "idea134_usable_core"
    if name not in sys.modules:
        path = PLAYGROUND / "134_occlusion_node_pruning_usable" / "scripts" / "usable_core.py"
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module  # before exec: dataclasses look their module up by name
        spec.loader.exec_module(module)
    return sys.modules[name]


U134 = _load_134()

GATE = U134.GATE  # idea 100's gate sentence, verbatim (idea 134 copies it; a test checks it against idea 100's node_core)
DECLARED = ("Gate declared 2026-11-13 by the owner in the goal (round 50), before any run "
            "(idea 100's plan section 2); idea 135 keeps it unchanged and adds the far-training-view test (owner decision 52, "
            "2026-11-15) to idea 134's usable-network rule")


def far_training_positions(rows: Sequence[int], shell_id: Any, far_shells: Sequence[int]) -> np.ndarray:
    """Positions into `rows` (the training split's pose rows, in training order) whose pose is at one of the far shells.
    `shell_id` is indexed by pose row, as in idea 100's far filter and idea 96's far_rows. Empty when no training pose is
    far. Nothing is drawn: the selection is the rule itself."""
    r = np.asarray(rows, np.int64).reshape(-1)
    shells = np.asarray(shell_id, np.int64)[r]
    return np.flatnonzero(np.isin(shells, np.asarray(list(far_shells), np.int64)))


def keep_mask(kept: Any, removable: Any) -> np.ndarray:
    """The drawn mask of a walk: the kept groups, plus every non-removable group (drawn whatever the walk says)."""
    k = np.asarray(kept, bool)
    rem = np.asarray(removable, bool).reshape(1, -1)
    return k | ~rem


def usable_reason(val_mask: Any, far_mask: Any, removable: Any) -> Tuple[str, str, str]:
    """The combined verdict of one attempt. Both masks are (views, groups) bool. Returns (combined, validation, far): each
    part is '' when that view set is not degenerate, the reason otherwise; combined is '' only when both are '' (usable),
    else the reasons joined, each named by its view set. ValueError on a shape mismatch (idea 121's guard)."""
    validation = U134.degenerate_reason(val_mask, removable)
    far = U134.degenerate_reason(far_mask, removable)
    parts = []
    if validation:
        parts.append(f"validation views: {validation}")
    if far:
        parts.append(f"far training views: {far}")
    return "; ".join(parts), validation, far

"""
Idea 136 (idea 135 plus the held-out far cap views, owner decision 56, 2026-11-16). Pure: numpy only, no random draw, no
import of another idea by name. Idea 135's far_usable_core is loaded by path (never edited, never copied); through it idea
134's usable_core (U134, its guard `degenerate_reason`, idea 121's rule) is used as it is.

Why: in idea 135's full run, idea 100's seed-1337 network on T100k_1 (tau 2.59e-06) passed the validation-view and the
far-training-view tests, yet on the held-out far cap views (idea 96's cap_far_rows, read by ideas 114, 121, 122) it keeps every
node. Owner decision 56: the usable-network test must also run on the held-out far cap views themselves.

    GATE, DECLARED              idea 100's gate sentence (unchanged) and the declaration note of idea 136
    usable_reason3              the combined verdict of an attempt: the validation-view, the far-training-view and the
                                held-out-far-cap-view guards, all three must pass; returns (combined, validation, far, cap),
                                '' when usable

The cap test is the same degenerate criterion as the other two (idea 134's `degenerate_reason`, idea 121's guard): the mask
keeps or drops everything, is the same on every view, is the complement of the removable cells, or has more than 90 % of its
views on one mask.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
PLAYGROUND = IDEA.parent


def _load_135() -> ModuleType:
    """Idea 135's far_usable_core under a private name. Loaded once; the name is kept in sys.modules."""
    name = "idea135_far_usable_core_for_136"
    if name not in sys.modules:
        path = PLAYGROUND / "135_occlusion_node_pruning_far_usable" / "scripts" / "far_usable_core.py"
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module  # before exec: dataclasses look their module up by name
        spec.loader.exec_module(module)
    return sys.modules[name]


FU = _load_135()
U134 = FU.U134                  # idea 134's usable_core (through idea 135): attempt_seeds, check_retry_map, degenerate_reason
GATE = FU.GATE                  # idea 100's gate sentence, verbatim, unchanged
DECLARED = ("Gate declared 2026-11-13 by the owner in the goal (round 50), before any run (idea 100's plan section 2); "
            "idea 136 keeps the gate unchanged and adds the held-out far cap view test to idea 135's usable-network rule "
            "(owner decision 56, 2026-11-16)")


def usable_reason3(val_mask: Any, far_mask: Any, cap_mask: Any, removable: Any) -> Tuple[str, str, str, str]:
    """The combined verdict of one attempt. The three masks are (views, groups) bool: the validation far views, the training
    split's far views and the held-out far cap views. Returns (combined, validation, far, cap): each part is '' when that view
    set is not degenerate, the reason otherwise (idea 134's guard, `degenerate_reason`). combined is '' only when all three
    are '' (usable); otherwise the reasons joined, each named by its view set. ValueError on a shape mismatch."""
    validation = U134.degenerate_reason(val_mask, removable)
    far = U134.degenerate_reason(far_mask, removable)
    cap = U134.degenerate_reason(cap_mask, removable)
    parts = []
    if validation:
        parts.append(f"validation views: {validation}")
    if far:
        parts.append(f"far training views: {far}")
    if cap:
        parts.append(f"held-out far cap views: {cap}")
    return "; ".join(parts), validation, far, cap

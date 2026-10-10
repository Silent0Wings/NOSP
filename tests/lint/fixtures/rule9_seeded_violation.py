# Seeded violations for tests/lint/test_playground_rule9.py: one instance of each of the
# seven rule-9 rules. This file is NEVER imported or run; rule9_patterns only parses it.
import numpy as np

try:
    import torch
except ImportError:
    # random-fallback (ImportError handler that draws random numbers)
    def fallback(n):
        return np.random.rand(n)

if TORCH_AVAILABLE:  # noqa: F821
    pass
else:
    # random-fallback (else branch of TORCH_AVAILABLE that builds a constant prediction)
    fill = np.full(4, 0.5)


def eval_seeded(sub_opt, sub_sah, shells, headroom_pct, radius):
    # random-in-eval (np.random outside a train*/split* function)
    noise = np.random.randn(len(sub_opt))
    # oracle-plus-noise: X + (Y - X) * expr with X opt-like, Y sah-like
    pred = sub_opt + (sub_sah - sub_opt) * (0.8 + 0.3 * noise)
    # constant-added-to-measured: a headroom term with a constant offset
    score = headroom_pct + np.where(shells >= 3, 0.05, 0.0)
    # clip-to-oracle: np.minimum(sah, np.maximum(opt, ...))
    clipped = np.minimum(sub_sah, np.maximum(sub_opt, pred))
    # formula-label: a label built from a pose formula
    label_target = np.clip(radius * 2.0 - 0.3, 0.0, 1.0)
    return pred, score, clipped, label_target


def train_seeded(ctx):
    # decorative-training (warning): 'orphan_metric' is read by no file in the scan set
    return {"orphan_metric": 1.0}

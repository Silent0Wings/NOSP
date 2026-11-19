"""Owner rule 2026-11-18: no CPU network work. A network stage of this flow runs only on CUDA without a CPU fallback
(playground/_shared/gpu_train.py resolve_device). The flow's entry refuses NOSP_ALLOW_CPU_TRAIN (the unit tests' CPU
switch). run_flow.py and the unit tests import this module; nothing runs at import."""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Mapping

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from pipeline import Incomplete  # type: ignore # noqa: E402

CPU_RULE = "CPU network work is not allowed (owner rule 2026-11-18)"
ALLOW_CPU_ENV = "NOSP_ALLOW_CPU_TRAIN"


def refuse_cpu_training_env(environ: Optional[Mapping[str, str]] = None) -> None:
    """The flow's entry: a non-empty NOSP_ALLOW_CPU_TRAIN other than 0 ends the start with a message."""
    value = str((os.environ if environ is None else environ).get(ALLOW_CPU_ENV, "")).strip()
    if value and value != "0":
        raise SystemExit(f"refused: {ALLOW_CPU_ENV}={value} is set; {CPU_RULE}. Unset it; only the unit tests set it.")


def cpu_network_guard(device: Any, stage: str) -> Dict[str, Any]:
    """A network stage needs a device record on CUDA with no CPU fallback; otherwise the flow ends BLOCKED (INCOMPLETE)."""
    rec = dict(device or {})
    if rec.get("device") != "cuda" or rec.get("cpu_fallback"):
        raise Incomplete(f"BLOCKED: {stage}: {CPU_RULE} (device {rec.get('device')!r}, "
                         f"cpu_fallback {bool(rec.get('cpu_fallback'))})")
    return rec


def network_device(stage: str) -> Dict[str, Any]:
    """The training / inference device record of a network stage, checked before any network runs. No CUDA ends the
    flow BLOCKED (not as a crash)."""
    import gpu_train as GT  # type: ignore
    try:
        rec = GT.resolve_device()
    except RuntimeError as exc:
        raise Incomplete(f"BLOCKED: {stage}: {CPU_RULE}: {exc}") from exc
    return cpu_network_guard(rec, stage)


CONFIG = Path(__file__).resolve().parents[1] / "configs" / "offset_bins.json"


def declared_cpu_network_work(config: Optional[Path] = None) -> List[Dict[str, Any]]:
    """The `cpu_network_work` entries of the idea's config (each has `where` and `why`)."""
    data = json.loads((CONFIG if config is None else Path(config)).read_text(encoding="utf-8-sig"))
    return list(data.get("cpu_network_work") or [])


def require_declared_cpu_inference(stage: str, what: str, config: Optional[Path] = None) -> None:
    """A stage whose network inference runs on the CPU (ONNX Runtime, native CPU call) is allowed only when a
    `cpu_network_work` entry of the config names that stage (accepted by the owner, 2026-11-18, item 125). An
    undeclared CPU use ends the flow BLOCKED."""
    entries = declared_cpu_network_work(config)
    if not any(re.search(rf"\b{re.escape(stage)}\b", str(e.get("where", ""))) for e in entries):
        raise Incomplete(f"BLOCKED: {stage}: {CPU_RULE}: {what} runs on the CPU and no cpu_network_work entry "
                         f"declares stage {stage!r}; declare it in configs/offset_bins.json or move it to the GPU")

"""Export façade for nosp_train."""
import sys
from pathlib import Path

_parent = Path(__file__).resolve().parent.parent
if str(_parent) not in sys.path:
    sys.path.insert(0, str(_parent))

import export_model2_onnx

__all__ = ["export_model2_onnx"]

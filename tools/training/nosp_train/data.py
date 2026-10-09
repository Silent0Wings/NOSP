"""Data loading and preprocessing façade for nosp_train."""
import sys
from pathlib import Path

# Add parent directory to sys.path to access dataset_preprocessor and nosp_schema
_parent = Path(__file__).resolve().parent.parent
if str(_parent) not in sys.path:
    sys.path.insert(0, str(_parent))

import dataset_preprocessor
import nosp_schema

__all__ = ["dataset_preprocessor", "nosp_schema"]

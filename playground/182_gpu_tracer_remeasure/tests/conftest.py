"""Idea 182 tests: the scripts folder and the shared flow helpers on the path. Run:
tools/training/.venv/Scripts/python.exe -m pytest playground/182_gpu_tracer_remeasure/tests -q
No test here times anything or needs the GPU; test_tool.py runs the tool's CPU-only self-check when the tool is built."""
import os
import sys

_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_here, "..", "scripts"))
sys.path.insert(0, os.path.join(_here, "..", "..", "_shared"))

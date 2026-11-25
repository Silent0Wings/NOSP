"""Idea 183 tests: the scripts folder on the path. Run:
tools/training/.venv/Scripts/python.exe -m pytest playground/183_curved_occlusion_statues/tests -q"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

"""Idea 181 tests: the scripts folder on the path. Run:
tools/training/.venv/Scripts/python.exe -m pytest playground/181_orientation_trees/tests -q"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

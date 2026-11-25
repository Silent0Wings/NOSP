"""Idea 191 tests: this idea's scripts folder on the path. Run:
tools/training/.venv/Scripts/python.exe -m pytest playground/191_root_bvh_time_wider_turbo_confirm/tests -q"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

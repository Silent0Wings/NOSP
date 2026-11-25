"""Idea 190 tests: this idea's scripts folder on the path. Run:
tools/training/.venv/Scripts/python.exe -m pytest playground/190_curved_statues_turbo_confirm/tests -q"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

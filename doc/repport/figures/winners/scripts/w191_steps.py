"""Steps figure for winner 191 (winner 81 re-timed in Turbo): one row of 4 panels on the same mesh, views and picks as
w081_steps.py, with 191's Turbo timings, and a last panel of what the repeat changed (Turbo against 81's record, per
mesh, with both numbers).

Data (read, never written): winning_ideas/_output/191_root_bvh_time_wider_turbo_confirm/full/02_picks/<mesh>/picks.npz
(checked equal to 81's), 03_time/<mesh>/timing.csv and timing_trees.csv, 04_score/scores.json, gate_summary.md;
winning_ideas/_output/81_root_bvh_time_wider/full/04_score/scores.json (the record compared with); the mesh, planes and
poses as in w081_steps.py. Record: winning_ideas/191_root_bvh_time_wider_turbo_confirm/GRADUATION.md.

Writes doc/repport/figures/winners/w191_steps.png (220 dpi).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import w081_steps  # noqa: E402

if __name__ == "__main__":
    w081_steps.build("191")

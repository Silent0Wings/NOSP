"""Steps figure for winner 238 (winner 232's method with a 28 dB quality floor): one row of 4 panels on the real Bonsai
scene and the view the run itself picked as frustum_level's median-quality view. The panels are drawn by
w232_steps.make() (imported, not copied) from idea 238's own run files:

  (1) the full sort's picture and the scene's 4096 cells;
  (2) the exact cell test against the view (top-down map of every cell);
  (3) this view's quality at each of the 8 stops, the best fixed setting at the 28 dB floor, the best fixed setting of
      the 30 dB floor (winner 232's baseline, timed in the same run), and the stop the method used;
  (4) the method's picture against the full sort and the frame time by part.

Data: as listed in w232_steps.py, with idea folder 238_splat_view_stop_floor_28 (playground/_output/... for cells,
views, rung qualities, counts and pictures; winning_ideas/_output/.../15_time_bonsai/timing_bonsai.csv for times;
winning_ideas/_output/.../reports/summary.md for both best fixed settings). Record:
winning_ideas/238_splat_view_stop_floor_28/GRADUATION.md.
Writes doc/repport/figures/winners/w238_steps.png (16 x 7 inches, 220 dpi).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import w232_steps as W232  # noqa: E402


def main():
    result = ("Per frame, as winner 232: a cache lookup or small trees give the view's stop, the exact cell test drops "
              "cells outside the view, then emit, sort and blend; only the floor moved from 30 to 28 dB. Recorded "
              "(full run 2026-11-30, Turbo, 512 x 512, one-core CPU renderer): 4 to 7 % faster than the best fixed "
              "setting at the same 28 dB floor (Bonsai 4.99, Truck 3.80, Garden 4.94, Stump 7.08 %), 96 of 96 judged "
              "views at 28 dB or more (worst 28.19 dB); 6.7 to 12.4 % faster than the 30 dB best fixed setting. Most "
              "of the gain is the cell test.")
    # bonsai's best fixed setting of the 30 dB floor: stop 0.065 = rung 3, timed as fixed_t065 (reports/summary.md)
    W232.make("238_splat_view_stop_floor_28", "w238_steps.png", 28.0, 28.5, result,
              "8 stops; fixed at 28 and 30 dB vs this view's",
              extra=("fixed_t065", "fixed, 30 dB", 3, "best fixed, 30 dB floor"),
              extra_source=" The 30 dB best fixed setting (stop 0.065, arm fixed_t065) is from the same summary.md.")


if __name__ == "__main__":
    main()

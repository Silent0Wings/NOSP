# Plan: idea 214, winner 205's growth rule on longer motion (a measurement)

Status: BUILT 2026-11-27, from the queue entry idea-205-longer-motion (owner, 2026-11-26: "the growth rule against never
rebuilding on longer motion (paths of several hundred frames), where never rebuilding should keep degrading; and the ray
cost of the 2.6 % worse tree against the update time saved, in one frame budget"). Winner 205 is frozen; this is a new
folder that reads its trees and its pinned tool.

## Design (picked by a sub-agent in the owner's absence, decision 331; my own choices named)

- Measurement only: PASS means the measurement is valid, never that a rule wins.
- The threshold stays winner 205's frozen 2.5.
- Two motion kinds, side by side: drift that never returns, at winner 205's first-frame speed (about 7.9 scene sizes over
  400 frames); and winner 205's 32-frame cycle repeated with the amplitude growing from 1 to 3 times (my choice of rate).
- 400 frames, 8 paths per mesh and kind, the 12 test meshes; path seeds no earlier idea read (my choices).
- Arms: the engine rule, a second copy of it (A/A control, within 1.5 %), the growth rule, never rebuilding, every 8 frames.
- Read-out: tree cost (SAH) against the engine rule per frame bin and per cycle, update time ratios with a range over
  paths, rebuilds per frame, time by part.
- Ray cost: one model line only (update time saved divided by the tree's extra cost share), stated as a model, not a
  measurement. A traversal tool is an open option for the owner.

## Not covered

Rays are not traced; triangles are not in the tool's tree (group boxes only).

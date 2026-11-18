# Plan: idea 161, table plus normal bins with everything per frame on the GPU

Status 2026-11-18: opened on the owner's order ("add it to the queue as a new variant to be built and create an index
folder for it in playground"). Nothing built or run. Todo entry: `table-normal-bins-all-gpu`.

## 1. The idea

A variant of idea 147 (winner 145's table plus per-group normal bins; read and copy only). The table row lookup from
the camera position, the test of which normal bins face away, and the writing of the draw commands move into one
GPU compute pass. The draw reads the commands through indirect draws. The CPU only starts the frame. No network at
run time.

## 2. Why

Idea 147's full run (owner_decisions item 128): 18.2 %, 22.4 % and 33.4 % faster than the whole mesh. Its bin test
runs on the CPU and was the limiting step on 67 % of its quick-run views (about 12.4 us of CPU work against 11.9 us
of GPU drawing at T100k). It passes under "the longer of GPU and CPU time" and would lose by 77 % under the sum.

## 3. Steps

1. Pre-check from idea 147's recorded full run: the GPU-only ceiling per tier, the expected cost of the compute
   pass, the room in %. Under about 2 % it rests.
2. Build: tool (147's, with the compute pass; self-check: the GPU test keeps exactly the bins the CPU test keeps),
   flow on the shared pipeline, tests, quick mode on T100k_1, estimate from a completed quick run.
3. Quick run, audit, full run if estimated at 3 hours or less.

## 4. Gate (to be declared with the build)

The owner's standard gate (`playground/PLAYGROUND_RULES.md` section 16): whole frame time below the strongest
baseline and below the plain whole-mesh draw, every mesh size, worst of 3 seeds, upper CI end below 1, every cost
counted, holes reported only. Reported arms: winner 145's plain table, idea 147's CPU-bins arm. Frame time reported
both ways (the longer of GPU and CPU; their sum).

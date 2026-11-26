# Plan: idea 202, a convolutional head for the splat depth cutoff (variant of loser 185, measured by 193)

Status: PLAN DRAFT, 2026-11-26 (owner: "add them to queue with plan md of the new model family to use"). Nothing built, nothing run. The gate is NOT decided: it goes to the owner as a multiple choice before any run that could be a verdict. Training on the GPU only; inference timed on the CPU and on the GPU, batch 1 and batched; every report carries the time by part.

**Model family (nn-models skill): #17 convolutional network, in the small encoder-decoder form of #40 U-Net.** Used so
far: #2 multilayer perceptron (a scalar head and a grid head with independent cells).

## Why this family
The cutoff is a value per screen tile; neighbouring tiles are alike. 185's grid head predicted each cell from the pose
alone, with no sharing between neighbours, and one safety margin for all views: about 1 % of near-shell views set the
margin for everyone. A small convolutional decoder from the pose to the tile grid shares structure across tiles; a
per-view margin (a second output channel, trained as an upper quantile) replaces the single global margin.

## Room (193's record)
Oracle removes 29 % of sort keys (20.36 of 28.73 million left); the networks 17 to 18 % with every view at 40 dB, capped
at 19.7 %; the pose table 14.7 %. About 10 points of room near lossless.

## Design
- Inputs and data as 185 (pinned), with 193's fast feature build (10.8 microseconds; 185's own took 1119).
- Network: pose features -> a small dense stem -> transposed convolutions to the tile grid (two or three levels, 8 to 16
  channels) -> two channels: cutoff and margin. Loss: pinball (quantile) loss so the cutoff errs on the safe side per
  tile, not one margin for all.
- Under the owner's rule that quality may drop for a stated speed-up: the read-out is a curve (keys removed against the
  share of views at 40, 35 and 30 dB), as in 193, with the table, the constant and 185's networks as arms.
- Inference: ONNX on the CPU and on the GPU; the splat pass itself timed this time if the evaluator can be extended in a
  copy (193 could only count keys).

## Read-out
The curve; the time per view by part (features, network on CPU and GPU, splat pass) with shares.

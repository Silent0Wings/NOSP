# Plan: idea 222, the small sine field as a small-file variant of winner 183

Owner's pick, decision 360 (2026-11-28). Todo and queue id: `idea-218-small-file-variant`.

## 1. Why

Idea 218 timed the 2 x 32 sine field inside winner 183's frame. It failed its gate because it skips 2.4 to 3.5 points
fewer triangles than the atlas on 4 of 5 statues. Its frame time was faster or equal on 4 of 5 statues (sine / field
0.9624 to 1.0096, worst seed; the armadillo's upper end 1.0198 was over the 1.015 limit). Seen beside the gate: the
sine file is 5448 bytes against the atlas's 1879140 bytes (345 times smaller). That was never gated.

## 2. What is gated (the owner's pick)

On at least 4 of 5 statues, on fresh views: the sine / field frame-time ratio is at most 1.015 (its 95 % upper end
too), the sine / whole ratio is below 1 (its upper end too), and the sine file is smaller than the atlas file.
Skipped triangles, the wrong-pixel match and wrongly hidden parts are reported only. This is the "faster or equal"
gate of a variant that adds a benefit its parent lacks (the small file).

## 3. What is reused (faster runs, decision 357)

- New folder `playground/222_sine_field_small_file/`. Idea 218's folder and winner 183 are not edited.
- **No training.** Idea 218's 15 trained 2 x 32 networks (5 statues x 3 seeds) and their thresholds (set on idea
  218's match views) are read by path and pinned by sha256. Idea 218 spent 99 of its 165 minutes training.
- Idea 218's tool (`build-variants/x218/bin/nosp_x218_sine_field.exe`, pinned) is called by path; its scripts are
  imported by path, read only.
- Dropped arms (already read in idea 218, not needed for this gate): exact, stored_mask_wide, field_nocache,
  sine_nocache, the profile stage and the PyTorch side table. Kept: whole, whole_b, field, field_b, sine.

## 4. Views (fresh)

Idea 218's timed and quality views have been read. New seeds draw new timed views (and quality views for the
reported tables), each checked apart from every view of winner 183 and of idea 218 (0.05 degrees and 0.05 log
distance, idea 218's check). Seeds are scanned offline for collisions before the full run, as idea 218 needed.

## 5. Inference

In the frame on the GPU (the scoring pass in the shader, FP32), inside the timed number; parity against numpy is
checked before timing as in idea 218. The answer is used on the GPU, so the GPU is the place. The PyTorch CPU and
GPU side table is not redone (idea 218's record has it: GPU 383 to 411 microseconds, CPU 810 to 5419 per camera).

## 6. Validity lines (a broken one is INCOMPLETE or ERROR, never a FAIL)

Pins match; controls (whole_b / whole and field_b / field) within 1.5 %; Turbo before and after timing; fresh views
apart from the old ones; tool parity; every render ok; screenshots read before the result is accepted.

## 7. Stages and time (target: about 1 hour, against 2 h 45 min for idea 218)

| stage | estimate |
|---|---:|
| source, pins | 1 min |
| views (fresh), labels for the reported tables | 2 min |
| fresh (skipped triangles, match, reported) | 1 min |
| export check, parity | 1 min |
| timing, 5 arms instead of 9 (idea 218: 58 min for 9 arms) | 35 min |
| shots | 1 min |
| gate, summary | 1 min |

Each stage limit is twice its estimate and is checked against the quick run before the full run.

## 8. Not covered

One resolution (1024 x 1024); five statues; statues with little self-hiding; the 2 x 64 network. The file size is
the model file only (both arms share the mesh and cell data).

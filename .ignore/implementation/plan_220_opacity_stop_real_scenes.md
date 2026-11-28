# Plan: idea 220, the opacity stop on real captured scenes (timed)

Owner's pick, decision 354 (2026-11-28). Todo and queue id: `idea-219-opacity-stop-timed`.

## 1. Why

Idea 219 reported one arm outside its gate: `stop_t03`. It makes no depth cut. A pixel simply stops blending once it
is 97 % opaque (remaining light under 0.03). On the four real scenes it was 25.8 / 31.9 / 30.2 / 28.4 % faster than
the full sort (bonsai, truck, garden, stump), every one of 96 judged views per scene at 36.98 dB or more, no part lost.
The blend is 89 to 91 % of the frame, and this is the part it shortens. It was never gated, so it is not a result yet.

Plainly stated: this is a known knob of splat renderers (they all stop a pixel at some level; the engine's default is
much stricter). The idea is not new science. What a pass would give NOSP is a measured, gated setting: how far the
stop level can be raised on real scenes at a stated quality.

## 2. What is built (small, on purpose: faster runs, decision 357)

- New folder `playground/220_opacity_stop_real_scenes/`. Idea 219's folder is not edited.
- No new C++ tool. Idea 219's tool (`build-variants/x219/bin/nosp_x219_splat_scenes.exe`, pinned by sha256) already
  takes `stop:<level>` arms; the flow calls it by path. Idea 219's reader, view lists code and quality code are
  imported by path, read only.
- No network, no training, no inference on any device.
- Scenes: the same four `.ksplat` files (pinned). 512 x 512, one-thread CPU reference renderer, as in idea 219.

## 3. Arms

| arm | what |
|---|---|
| `full` | the engine's own stop level (the reference picture and the time base) |
| `full_twin` | the same again (control) |
| `stop_t01`, `stop_t02`, `stop_t03`, `stop_t05`, `stop_t10` | stop at 99, 98, 97, 95, 90 % opaque |

One stop level for all four scenes (a renderer setting, not a per-scene tuned value). Which level is gated is the
owner's question 2.

## 4. Views (fresh)

Idea 219's judged views have been read for `stop_t03`, so they are not used to judge. New seeds draw, per scene:
32 tuning views (only used if the owner picks "best level on tuning views"), 32 timed views, 64 quality-only views,
on the same orbit bands as idea 219, every new view at least 2 degrees from every view idea 219 used.

## 5. Quality and lost parts

PSNR per view against `full` of the same renderer; counts at 40, 35, 30 dB; worst view; lost-part table and
screenshots (full | arm | difference) read before any result is accepted. Lost parts are reported, never a criterion.

## 6. Validity lines (a broken one is INCOMPLETE or ERROR, never a FAIL of the idea)

Tool and scene pins match; idea 219's decode pictures confirmed (same hashes); timed copy equals the engine's Render
on `full`; `full_twin` within 1.5 % of `full`; every render ok; view counts complete; Turbo before and after each
timed stage; new views apart from idea 219's.

## 7. Questions for the owner (multiple choice; none picked here)

1. **Gate.** (A) faster than the full sort in every scene (median ratio and 95 % range end below 1) AND the quality
   level holds in every scene; (B) the same on at least 3 of 4 scenes; (C) report only, no gate.
2. **Which level is gated.** (a) 0.03 fixed, the one already seen; (b) the deepest of the five that holds the quality
   level on the tuning views of all four scenes, fixed before the judged views are read.
3. **Quality level.** (a) every view at 35 dB or more; (b) 90 % of views at 40 dB and none under 35 dB;
   (c) idea 219's level, 90 % at 30 dB and none under 25 dB.

## 8. Stages and time (target: under 1 hour)

| stage | estimate |
|---|---:|
| source, pins, decode check | 1 min |
| views | 1 min |
| tuning (only for 2b): 5 levels x 32 views x 4 scenes, untimed | 8 min |
| quality: 7 arms x 96 views x 4 scenes, untimed | 22 min |
| timing: 7 arms x 32 views x 4 repeats x 4 scenes | 25 min |
| summary | 1 min |

Idea 219 needed 3.7 hours mostly for its 24-station cut search and nine arms; neither exists here. Each stage limit
is twice its estimate and is checked against the quick run before the full run.

## 9. Not covered

A GPU renderer; a tuned or multi-thread CPU renderer; flicker between frames; views from inside the scene; scenes
with higher-order colour. Stated as limits in the report.

## Owner's picks (multiple choice, 2026-11-28, decision 358)

Gate (A) faster than the full sort and the quality level holds in every one of the four scenes; gated level fixed at 0.03 (a pixel stops at 97 % opaque); quality level: every fresh judged view at 35 dB or more. The other four levels are reported. No tuning stage is needed.

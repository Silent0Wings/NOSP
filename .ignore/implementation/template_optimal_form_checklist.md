# Optimal-form checklist (copy into a new idea's plan before its full run)

Source: `.ignore/implementation/plan_failure_breakdown_standard.md` section 2.2, plus section 17 of `playground/PLAYGROUND_RULES.md` (points 12-15).
Answer every line. Evidence is path:line. A "no" is fixed, or written in the plan as a known limit, before the full run.

Idea: ______   Plan: ______   Date: ______

1. One inference per decision, not per item.
   [ ] yes  [ ] no  [ ] n/a   evidence: ______
2. Inference in native code, reused session, preallocated tensors; cost per call stated against the time it saves.
   [ ] yes  [ ] no  [ ] n/a   evidence: ______
3. No allocation in the timed loop.
   [ ] yes  [ ] no  [ ] n/a   evidence: ______
4. Persistent GPU buffers; a decision uploads a draw list or delta, never a rebuilt mesh.
   [ ] yes  [ ] no  [ ] n/a   evidence: ______
5. No blocking sync or read-back inside the timed frame.
   [ ] yes  [ ] no  [ ] n/a   evidence: ______
6. Draws merged (multi-draw or indirect); draw-call and range count stated.
   [ ] yes  [ ] no  [ ] n/a   evidence: ______
7. Lookup and traversal complexity stated.
   [ ] yes  [ ] no  [ ] n/a   evidence: ______
8. Break-even computed first: what each phase must cost to pass.
   [ ] yes  [ ] no  [ ] n/a   evidence: ______
9. Guards run before any timed stage; they collect every reason before stopping.
   [ ] yes  [ ] no  [ ] n/a   evidence: ______
10. A no-network arm of the same pipeline (pipeline cost apart from model cost).
    [ ] yes  [ ] no  [ ] n/a   evidence: ______
11. An oracle or headroom arm (best possible decision); if it cannot beat the baseline, redesign the test.
    [ ] yes  [ ] no  [ ] n/a   evidence: ______
12. Self-check with at least two different meshes in one scene.
    [ ] yes  [ ] no  [ ] n/a   evidence: ______
13. Check of what each arm really puts on screen (pixels from its own draw call), not only a buffer read back.
    [ ] yes  [ ] no  [ ] n/a   evidence: ______
14. Timed samples of at least 32 frames each.
    [ ] yes  [ ] no  [ ] n/a   evidence: ______
15. `reported_arms.json` names the gated arm.
    [ ] yes  [ ] no  [ ] n/a   evidence: ______

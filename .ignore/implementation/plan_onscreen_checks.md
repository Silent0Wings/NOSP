# Plan: on-screen checks (idea 172)

Date: 2026-11-19. Status: DONE (a check, no gate, nothing timed). Folder: `playground/172_onscreen_checks/`.

Why: idea 167's tool drew every object from another mesh's part table; one-mesh self-checks could not see it. The owner asked
(owner_decisions item 184 (5), (6)) for an untimed check, in a copy, of what the cache winners and the scene harness really draw.

What: two tools built from copied source. `cpp/` (idea 165's tool: the arms of 149, 160 and 165) compares, per frame, the parts on
screen from each arm's own draw call with the arm's list and the exact reference. `cpp_harness/` (idea 166's tool) checks that each
kept object is drawn with its own mesh, that frustum culling leaves the picture unchanged, and what the depth-pyramid arm drops.

Results: `.ignore/audit/onscreen_checks_2026-11-19.md`; owner_decisions items 188 and 189.

Not done: the depth-pyramid arm's drops on frames where it really removes an object (it removed none in the checked windows).

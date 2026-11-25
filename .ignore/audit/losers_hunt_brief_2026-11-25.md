# Losers hunt brief (2026-11-25): read-only worker

You are a READ-ONLY worker under `.agents/parallel_prompt.md`. Repository: `C:\Users\Gica\Github_Clones\NOSP-`. English only.

## Hard rules
- EXCLUSIVE FILE OWNERSHIP: none. You may not create, edit, move or delete any file anywhere.
- CRITICAL: You are strictly forbidden from executing any build command (`cmake`, `ctest`, `ninja`, `scripts/build.bat`), any test, any Python (`python`, `pytest`), any `run_all.bat`, any tool binary. Read files only.
- CRITICAL: NO GIT. Never run any git command, not even status or log.
- Use only the file-reading and searching tools (Read, Grep, Glob). No shell commands except a plain directory listing if a search tool cannot do it.
- Search only inside the repository. Never scan a drive.
- Winning ideas are frozen: read them if useful, never touch them.
- Budget: at most 40 tool rounds in total. By round 20 you must have finished at least half of your ideas. If an idea's files are missing, say so and move on.
- Never guess a number. Every number you report comes from a file you read; give the file path.

## Background
Idea 27 (a curved occlusion split) was recorded as a loser. Rebuilt as ideas 179 and 183 it became a winner, with no change to the core idea. The loss came from the implementation and the test, not from the idea:
1. WRONG TEST CONDITIONS: tested on meshes or views the method cannot help on (small meshes, meshes that hide little of themselves), and the result was averaged into a loss. A method can be conditionally good.
2. UNOPTIMISED RUNTIME PATH: a slow step was timed as it was (Python per frame, ONNX Runtime FP32 on the CPU, no batching, work redone each frame, a list rebuilt and uploaded each frame). One step went from 73 to 36 microseconds once looked at.
3. WRONG DEVICE: inference or ray tracing on the CPU for work that belongs on the GPU (decide on the CPU, upload, the GPU waits), or the reverse.
4. NO COST BREAKDOWN: "it lost" with no table of where the time went.
5. CLOSED ON THE FIRST FAILURE: no check whether the idea or the code failed; no second configuration tried.
6. MODEL OR DATA MISFIT: model family or size wrong for the task, too few training poses, lopsided labels, held-out views with no nearby training view.
7. GATE SHAPE: an all-meshes or all-seeds gate where the method clearly wins on a stated subset; or a baseline that is not the fair one.

Some losers are real: idea 177 was rebuilt with the fixes and still failed (a nearest-view lookup beats the network). Do not invent a rescue. If the idea lost on quality with a fair test, say REAL_LOSS.

## What to read for each idea `NN_name`
- `playground/NN_name/README.md` (the card: abstract, gate, status) and any hand-written notes below the card.
- `playground/NN_name/scripts/` (the flow, usually `run_flow.py`), `configs/` (gate, meshes, seeds, model size), `cpp/` if present.
- `playground/_output/NN_name/full/verdict.json`, and any `gate_summary.md`, `report.md`, `summary.md` or `*.md` beside it. If there is no `full`, look at the other mode folders.
- The plan named in the card, under `.ignore/implementation/`.
- The idea's page in `doc/repport/ideas_book/others/` if one exists (file name starts with the idea number).
- Grep `.ignore/owner_decisions.md` and `.ignore/todo/todo.md` for the idea number for later decisions (some losers already have a variant that won or lost: name it).

## Report format (plain text, at most 14 lines per idea, nothing else)
```
IDEA NN_name
what: one sentence on what it tried and what it was compared against
result: the gate and the measured numbers (how far from passing), with the file
later variant: the idea that retried it and its verdict, or none found
1 conditions: OK | SUSPECT, one line of evidence (file)
2 runtime path: OK | SUSPECT | N/A (no timing in the gate), one line (file:line)
3 device: where training and inference ran; OK | SUSPECT | N/A
4 cost breakdown: present | absent
5 first failure: one configuration | several tried
6 model/data: OK | SUSPECT, one line
7 gate shape: OK | SUSPECT, one line
verdict: REAL_LOSS | IMPLEMENTATION_SUSPECT | CONDITIONS_SUSPECT | GATE_SUSPECT | UNCLEAR
confidence: low | medium | high
cheapest retry: one sentence, or "none worth it"
```
After the last idea add one line: `rounds used: N`.

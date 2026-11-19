# Open questions for the owner (ask by multiple choice, recommended option first)

1. **113 mip prefetch**: lower the byte budget (e.g. 1 % of all mip bytes) and re-run on fresh seeds, or keep BLOCKED? (item 42)
2. **117 proximity radius**: a larger hole budget, or larger query radii against the cell size, or keep BLOCKED? (item 46)
3. **118 refit or rebuild**: keep BLOCKED (the reported 84-125 % slower would FAIL anyway), or investigate the systematic A/A offset at T100k (order/cache effect in the tool)? Recommended: keep BLOCKED, note the offset.
4. **112 re-time** on a quiet machine (~25 min) to get a VALID record, or keep FAIL as recorded? Recommended: keep.
5. **Re-run on idea 134**: confirm that 114, 103 -> 115, 121, 122, 123, 124 and 125 all switch from idea 100's to idea 134's networks (items 40d, 43, 44 recorded 114/103/115 as [ambigious]).
6. **Failure-breakdown check in integrity.py**: wire `failure_breakdown.check_summary` into `_shared/integrity.py` (an existing shared file)? (item 40f approved new files only.)
7. **132 bucket table**: give a worker the round to fill its 3 gaps before building, or drop the mask hosts (100, 106) and gate on idea 56 only?
8. **131 onion anchors**: if the 2-million-host-call cost estimate exceeds 6 h, reduce probes per anchor (fewer bins) or record BLOCKED?
9. **126 / 131 cpu_required** values: switch to the processor identifier text if their checks compare PROCESSOR_IDENTIFIER (checklist 3) — mechanical, recommended yes.
10. **Idea 134 (item 51)**: its retry rule never fired because it tests on the network's own validation views; build 134b with the test on the held-out far cap views the downstream ideas use (recommended), or drop seed 1337 on T100k_1 for the family, or keep the family BLOCKED? Steps 4-5 of the queue wait on this.

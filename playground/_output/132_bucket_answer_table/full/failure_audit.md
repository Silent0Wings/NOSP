# Failure audit (automatic first pass): 132_bucket_answer_table (full)

Verdict: **INCOMPLETE** (None / None)  
Detail: timed metrics missing or out of limits: idea100/T100k_1/seed1337: A/A ratio 0.98833 outside 1 +- 0.0025; idea100/T100k_1/seed2024: A/A ratio 1.00288 outside 1 +- 0.0025; idea100/T100k_2/seed2024: A/A ratio 1.00525 outside 1 +- 0.0025; idea100/T100k_2/seed7: A/A ratio 1.00580 outside 1 +- 0.0025; idea100/T100k_3/seed1337: A/A ratio 1.00488 outside 1 +- 0.0025; idea100/T100k_3/seed7: A/A ratio 0.99454 outside 1 +- 0.0025; idea100/T250k_1/seed1337: A/A ratio 0.99378 outside 1 +- 0.0025; idea100/T250k_2/seed1337: A/A ratio 1.11498 outside 1 +- 0.0025; idea100/T250k_2/seed2024: A/A ratio 0.99532 ou

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.0 | 0.0 % | data / inputs |
| export | 260.8 | 1.9 % | other |
| tables | 224.2 | 1.7 % | build / structure / search |
| keys | 106.8 | 0.8 % | other |
| fill | 150.8 | 1.1 % | other |
| guard | 41.2 | 0.3 % | other |
| timing | 2074.5 | 15.3 % | timed work (draw / traversal / decision) |
| measure | 10682.1 | 78.9 % | timed work (draw / traversal / decision) |

| category | seconds | share |
|---|---:|---:|
| timed work (draw / traversal / decision) | 12756.6 | 94.2 % |
| other | 559.6 | 4.1 % |
| build / structure / search | 224.2 | 1.7 % |
| data / inputs | 0.0 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).

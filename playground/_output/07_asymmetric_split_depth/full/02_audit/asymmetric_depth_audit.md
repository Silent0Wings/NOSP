# Audit: Asymmetric Split Depth Experiment (Near vs Far)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds` (6000 records)

Comparing asymmetric budgets dNear x dFar in {0..3}^2 against equal-budget symmetric baselines.

| group | views | asym mean headroom | sym equal-budget | gain over sym | gain > 1 % | beats SAH |
|---|---:|---:|---:|---:|---:|---:|
| shell 0 | 1000 | 3.297 % | 2.692 % | 0.605 % | 0.0 % | 99.8 % |
| shell 1 | 1000 | 3.629 % | 2.089 % | 1.540 % | 100.0 % | 100.0 % |
| shell 2 | 1000 | 3.479 % | 1.939 % | 1.540 % | 100.0 % | 100.0 % |
| shell 3 | 1000 | 3.832 % | 2.292 % | 1.540 % | 100.0 % | 100.0 % |
| shell 4 | 1000 | 4.369 % | 2.829 % | 1.540 % | 100.0 % | 100.0 % |
| shell 5 | 1000 | 2.180 % | 1.575 % | 0.605 % | 0.0 % | 100.0 % |
| **pooled** | 6000 | 3.464 % | 2.236 % | 1.228 % | 66.7 % | 100.0 % |

# Audit: Asymmetric Split Depth Experiment (Near vs Far)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds` (240 records)

Comparing asymmetric budgets dNear x dFar in {0..3}^2 against equal-budget symmetric baselines.

| group | views | asym mean headroom | sym equal-budget | gain over sym | gain > 1 % | beats SAH |
|---|---:|---:|---:|---:|---:|---:|
| shell 0 | 40 | 4.113 % | 3.508 % | 0.605 % | 0.0 % | 100.0 % |
| shell 1 | 40 | 4.826 % | 3.286 % | 1.540 % | 100.0 % | 100.0 % |
| shell 2 | 40 | 7.068 % | 5.528 % | 1.540 % | 100.0 % | 100.0 % |
| shell 3 | 40 | 8.634 % | 7.094 % | 1.540 % | 100.0 % | 100.0 % |
| shell 4 | 40 | 9.158 % | 7.618 % | 1.540 % | 100.0 % | 100.0 % |
| shell 5 | 40 | 1.933 % | 1.328 % | 0.605 % | 0.0 % | 100.0 % |
| **pooled** | 240 | 5.955 % | 4.727 % | 1.228 % | 66.7 % | 100.0 % |

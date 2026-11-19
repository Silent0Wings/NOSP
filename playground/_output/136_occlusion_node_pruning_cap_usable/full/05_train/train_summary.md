# 136_occlusion_node_pruning_cap_usable - train summary (full run)

Usable-network rule (owner decision 40d), far-training-view test (owner decision 52) and held-out far cap view test (owner decision 56): a seed whose network decides nothing on its validation views, on the training split's far views or on the held-out far cap views is retrained with the next seed of its fixed list, at most 3 retries.

| mesh | seed | train seed kept | retries | tau | train seeds tried | outcome of each attempt |
|---|---:|---:|---:|---:|---|---|
| T100k_3 | 1337 | 1337 | 0 | 0.0022662 | 1337 | usable |
| T100k_3 | 2024 | 2024 | 0 | 0.00299433 | 2024 | usable |
| T100k_3 | 7 | 7 | 0 | 0.000197768 | 7 | usable |
| T100k_1 | 1337 | 1340 | 3 | 1.56462e-05 | 1337, 1338, 1339, 1340 | held-out far cap views: the mask keeps or drops everything (share drawn 1); held-out far cap views: the mask keeps or drops everything (share drawn 1); held-out far cap views: the mask keeps or drops everything (share drawn 1); usable |
| T100k_1 | 2024 | 2024 | 0 | 2.10404e-05 | 2024 | usable |
| T100k_1 | 7 | 7 | 0 | 9.80496e-05 | 7 | usable |
| T100k_2 | 1337 | 1337 | 0 | 0.00855428 | 1337 | usable |
| T100k_2 | 2024 | 2024 | 0 | 0.00642663 | 2024 | usable |
| T100k_2 | 7 | 7 | 0 | 0.00393224 | 7 | usable |
| T250k_3 | 1337 | 1337 | 0 | 0.00303537 | 1337 | usable |
| T250k_3 | 2024 | 2024 | 0 | 0.00408864 | 2024 | usable |
| T250k_3 | 7 | 7 | 0 | 0.00237399 | 7 | usable |
| T250k_2 | 1337 | 1337 | 0 | 0.00528547 | 1337 | usable |
| T250k_2 | 2024 | 2024 | 0 | 0.00239724 | 2024 | usable |
| T250k_2 | 7 | 7 | 0 | 0.00735888 | 7 | usable |
| T250k_1 | 1337 | 1337 | 0 | 0.00793907 | 1337 | usable |
| T250k_1 | 2024 | 2024 | 0 | 0.00850183 | 2024 | usable |
| T250k_1 | 7 | 7 | 0 | 0.00579199 | 7 | usable |
| T500k_3 | 1337 | 1337 | 0 | 0.00751048 | 1337 | usable |
| T500k_3 | 2024 | 2024 | 0 | 0.00454727 | 2024 | usable |
| T500k_3 | 7 | 7 | 0 | 0.00712761 | 7 | usable |
| T500k_1 | 1337 | 1337 | 0 | 0.00202507 | 1337 | usable |
| T500k_1 | 2024 | 2024 | 0 | 0.00218609 | 2024 | usable |
| T500k_1 | 7 | 7 | 0 | 0.00268748 | 7 | usable |
| T500k_2 | 1337 | 1337 | 0 | 0.00252581 | 1337 | usable |
| T500k_2 | 2024 | 2024 | 0 | 0.00417972 | 2024 | usable |
| T500k_2 | 7 | 7 | 0 | 0.0033232 | 7 | usable |

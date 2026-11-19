# 136_occlusion_node_pruning_cap_usable - train summary (quick run)

Usable-network rule (owner decision 40d), far-training-view test (owner decision 52) and held-out far cap view test (owner decision 56): a seed whose network decides nothing on its validation views, on the training split's far views or on the held-out far cap views is retrained with the next seed of its fixed list, at most 3 retries.

| mesh | seed | train seed kept | retries | tau | train seeds tried | outcome of each attempt |
|---|---:|---:|---:|---:|---|---|
| quick_pair | 1337 | 1337 | 0 | 4.47035e-07 | 1337 | usable |

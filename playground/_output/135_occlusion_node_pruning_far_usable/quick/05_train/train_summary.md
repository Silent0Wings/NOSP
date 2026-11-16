# 135_occlusion_node_pruning_far_usable - train summary (quick run)

Usable-network rule (owner decision 40d) and far-training-view test (owner decision 52): a seed whose network decides nothing on its own validation views, or on the training split's far views, is retrained with the next seed of its fixed list, at most 3 retries.

| mesh | seed | train seed kept | retries | tau | train seeds tried | outcome of each attempt |
|---|---:|---:|---:|---:|---|---|
| quick_pair | 1337 | 1337 | 0 | 4.47035e-07 | 1337 | usable |

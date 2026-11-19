# 134_occlusion_node_pruning_usable - train summary (quick run)

Usable-network rule (owner decision 40d): a seed whose network decides nothing on its own validation views is retrained with the next seed of its fixed list, at most 3 retries.

| mesh | seed | train seed kept | retries | tau | train seeds tried | outcome of each attempt |
|---|---:|---:|---:|---:|---|---|
| quick_pair | 1337 | 1337 | 0 | 4.47035e-07 | 1337 | usable |

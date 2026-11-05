# Pre-check (full run)

Limit: 0.985 of the global best on held-out views. Units that miss it: none.
pre-check reading (implementer's choice): the best declared arm, each charged only on the views it fires on; charging every view would rule out the margin-gated arms the plan exists to try, so that figure is reported, not used.

| split | seed | best arm | its charged oracle / global best | every view reranked, k=2 | every view reranked, k=3 | top-1 / global best | oracle / global best |
|---|---:|---|---:|---:|---:|---:|---:|
| interleaved | 1337 | k=2, lowest 1% margins | 0.95936 | 1.08308 | 1.16151 | 0.95873 | 0.95648 |
| interleaved | 7 | k=2, lowest 1% margins | 0.95912 | 1.08319 | 1.16179 | 0.95765 | 0.95648 |
| interleaved | 42 | k=2, lowest 1% margins | 0.95892 | 1.08323 | 1.16197 | 0.95806 | 0.95648 |
| cap_holdout | 1337 | k=2, lowest 1% margins | 0.93186 | 1.03271 | 1.10143 | 0.93100 | 0.90736 |
| cap_holdout | 7 | k=2, lowest 1% margins | 0.91597 | 1.02779 | 1.10143 | 0.91552 | 0.90736 |
| cap_holdout | 42 | k=2, lowest 1% margins | 0.92213 | 1.02930 | 1.10106 | 0.92034 | 0.90736 |

# Pre-check (full run)

Limit: 0.985 of the global best on held-out views. Units that miss it: ['cap_holdout/1337', 'cap_holdout/7', 'cap_holdout/42'].
pre-check reading (implementer's choice): the best declared arm, each charged only on the views it fires on; charging every view would rule out the margin-gated arms the plan exists to try, so that figure is reported, not used.

| split | seed | best arm | its charged oracle / global best | every view reranked, k=2 | every view reranked, k=3 | top-1 / global best | oracle / global best |
|---|---:|---|---:|---:|---:|---:|---:|
| interleaved | 1337 | k=2, lowest 1% margins | 0.94429 | 1.06739 | 1.13322 | 0.94356 | 0.94294 |
| interleaved | 7 | k=2, lowest 1% margins | 0.94417 | 1.06747 | 1.13318 | 0.94364 | 0.94294 |
| interleaved | 42 | k=2, lowest 1% margins | 0.94462 | 1.06722 | 1.13319 | 0.94411 | 0.94294 |
| cap_holdout | 1337 | k=2, lowest 1% margins | 1.00665 | 1.13002 | 1.19961 | 1.00684 | 0.99997 |
| cap_holdout | 7 | k=2, lowest 5% margins | 1.00401 | 1.13176 | 1.19983 | 1.00421 | 0.99997 |
| cap_holdout | 42 | k=2, lowest 1% margins | 1.00091 | 1.12912 | 1.19889 | 1.00040 | 0.99997 |

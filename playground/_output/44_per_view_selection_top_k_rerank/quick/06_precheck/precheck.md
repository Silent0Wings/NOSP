# Pre-check (quick run)

Limit: 0.985 of the global best on held-out views. Units that miss it: ['interleaved/1337', 'interleaved/7', 'cap_holdout/1337', 'cap_holdout/7'].
pre-check reading (implementer's choice): the best declared arm, each charged only on the views it fires on; charging every view would rule out the margin-gated arms the plan exists to try, so that figure is reported, not used.

| split | seed | best arm | its charged oracle / global best | every view reranked, k=2 | every view reranked, k=3 | top-1 / global best | oracle / global best |
|---|---:|---|---:|---:|---:|---:|---:|
| interleaved | 1337 | k=2, 1 view in 16 | 1.06611 | 1.62033 | 1.85667 | 1.00000 | 0.97275 |
| interleaved | 7 | k=2, lowest 1% margins | 1.05378 | 1.49087 | 1.85667 | 1.05378 | 0.97275 |
| cap_holdout | 1337 | k=2, lowest 1% margins | 1.00000 | 1.50684 | 1.69915 | 1.00000 | 0.91349 |
| cap_holdout | 7 | k=2, lowest 1% margins | 1.00691 | 1.41611 | 1.69915 | 1.00691 | 0.91349 |

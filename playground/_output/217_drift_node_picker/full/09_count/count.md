# 217_drift_node_picker - the count (full run; validation paths, nothing timed on held paths)

Deciding number: predicted net saving of the gated arm (rf) 9.96 % of the update; the go rule needs 3 %. GO.

One-ratio ceiling (the oracle at R* 1.5): 75.1 % of the growth rule's rebuilt nodes avoided, tree -14.69 % (median over meshes).

| arm | setting | threshold | rebuilt nodes avoided | tree against growth (median, worst mesh) | inputs + model, us | predicted net saving |
|---|---|---:|---:|---:|---:|---:|
| rf (gated) | rf_ratio_t2_d4 | 0.6405 | 50.8 % | -0.98 %, +0.88 % | 1.09 | 9.96 % |
| gbt | gbt_ratio_t8_l4_r30 | 0.4055 | 46.3 % | -1.14 %, +2.29 % | 1.12 | 8.51 % |
| mlp | mlp_ratio_h8_k0 | 0.6389 | 50.6 % | -0.90 %, +2.18 % | 0.83 | 11.23 % |
| gnn | gnn_ratio_h8_k1 | 0.1899 | 24.9 % | -2.79 %, -1.34 % | 1.11 | 2.09 % |
| tau_drift | growth:2.5 | | 0.0 % | +0.00 %, +0.00 % | 0.00 | 0.00 % |

Per seed (models fitted on all meshes), rebuilt nodes avoided and tree against growth (median over meshes):

- rf: seed 1337: 49.1 %, -1.52 %; seed 2024: 49.5 %, -1.93 %; seed 7: 50.4 %, -0.02 %
- gbt: seed 1337: 46.5 %, -2.09 %; seed 2024: 47.3 %, -1.77 %; seed 7: 44.6 %, -2.84 %
- mlp: seed 1337: 50.5 %, -0.26 %; seed 2024: 48.6 %, -0.29 %; seed 7: 50.4 %, -0.68 %
- gnn: seed 1337: 22.7 %, -2.68 %; seed 2024: 23.6 %, -3.44 %; seed 7: 26.3 %, -3.33 %

Notes: tree of the three timed seed models of rf on validation (fitted on all meshes, so these meshes were seen): worst seed -0.02 % at the median, +8.47 % on the worst mesh; OUTSIDE the tolerance (1 % and 3 %). Reported only: the go rule reads the cross-fitted numbers; cost of the three timed seed models (inputs + model, us per frame): seed 1337 1.01, seed 2024 1.01, seed 7 1.01; worst 1.01, limit 1.5

The predicted net saving is a model from measured parts (idea 214's 6.16 and 20.40 microseconds), not a timed result.

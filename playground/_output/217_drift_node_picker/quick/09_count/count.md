# 217_drift_node_picker - the count (quick run; validation paths, nothing timed on held paths)

Deciding number: predicted net saving of the gated arm (rf) 6.62 % of the update; the go rule needs 3 %. GO.

One-ratio ceiling (the oracle at R* 1.35): 14.2 % of the growth rule's rebuilt nodes avoided, tree -8.59 % (median over meshes).

| arm | setting | threshold | rebuilt nodes avoided | tree against growth (median, worst mesh) | inputs + model, us | predicted net saving |
|---|---|---:|---:|---:|---:|---:|
| rf (gated) | rf_choice_t4_d3 | 0.3262 | 41.1 % | +0.39 %, +2.30 % | 1.18 | 6.62 % |
| gbt | gbt_ratio_t8_l4_r30 | 0.3087 | 35.3 % | -0.50 %, +1.66 % | 1.47 | 3.47 % |
| mlp | mlp_ratio_h8_k0 | 0.3558 | 32.6 % | -2.73 %, -1.56 % | 0.83 | 5.77 % |
| gnn | gnn_ratio_h8_k1 | 0.344 | 37.4 % | -1.47 %, -0.68 % | 1.17 | 5.54 % |
| tau_drift | growth:2.5 | | 0.0 % | +0.00 %, +0.00 % | 0.00 | 0.00 % |
| one_input | input 8 (0-based) | 1.404 | -53.1 % | -6.33 %, -1.66 % | 0.78 | -19.87 % |

Per seed (models fitted on all meshes), rebuilt nodes avoided and tree against growth (median over meshes):

- rf: seed 1337: 31.9 %, +9.75 %
- gbt: seed 1337: 9.2 %, -6.96 %
- mlp: seed 1337: 7.3 %, -2.90 %
- gnn: seed 1337: 31.5 %, -5.21 %

Notes: tree of the three timed seed models of rf on validation (fitted on all meshes, so these meshes were seen): worst seed +9.75 % at the median, +16.05 % on the worst mesh; OUTSIDE the tolerance (1 % and 3 %). Reported only: the go rule reads the cross-fitted numbers; cost of the three timed seed models (inputs + model, us per frame): seed 1337 1.16; worst 1.16, limit 1.5

The predicted net saving is a model from measured parts (idea 214's 6.16 and 20.40 microseconds), not a timed result.

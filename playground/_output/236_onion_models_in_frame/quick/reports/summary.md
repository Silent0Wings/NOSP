# Idea 236: winner 231's onion models timed inside a frame (quick run)

In force (owner, 2026-11-30): the speed ratios are reported only. The verdict is PASS when every validity line holds on all four scenes. No arm passes or fails a speed criterion here.

## Lead: miss_trees against const_best (reported, no criterion)
- **bonsai_trimmed**: median per-view ratio 1.0031 (95 % range 0.9907 to 1.1230); at or below 1.015: yes (reported, no criterion). Worst view 37.12 dB, at 30 dB or more on 3 of 3 views.

## Cost of the miss and of the network (miss against read, same picture)
- **bonsai_trimmed** trees: miss against read ratio 1.0115 (95 % range 0.9979 to 1.0948); difference 1.3222 ms per frame; model inference median 0.0148 ms per frame; at or below 1.015: no (reported, no criterion).
- **bonsai_trimmed** net: miss against read ratio 1.0073 (95 % range 0.9994 to 1.0361); difference 0.8718 ms per frame; model inference median 0.0772 ms per frame; at or below 1.015: no (reported, no criterion).

## Reference points from winner 231's record (onion against const_best)
- bonsai_trimmed: winner 231 recorded 0.9669 (warm onion); this run's warm onion 0.9857; recorded onion_cold 0.9646.

## Validity lines (plan section 1.6)
- bonsai_trimmed: 1 tool and winner 231's sources pinned and equal to the MANIFEST yes; 2 every reused output equals its pin and the sha256 its state recorded yes; 3 rebuilt cells file has the sha256 of winner 231's stored one yes; 4 replay: base_t03, const_best and onion equal winner 231's rows (1e-6 dB; onion route and rung equal) yes; 5 twins: picture equal and time within 1.5 % yes; 6 routes: every miss frame model, every read frame written, counts and order right yes; 7 miss and read pictures equal on every view yes; 8 miss file: 672 bytes, 0 entries, header equal to onion.bin yes; 9 model_ok 1 and net_ok 1 in the onion file yes; 10 Turbo before and after; every frame ok; tile keys equal the quality pass yes

## Twins (picture equal, time within the tolerance)
- bonsai_trimmed: base_twin ratio 1.0109; const_twin ratio 1.0000 (tolerance 1.5 %)

## Arms (per scene)

### bonsai_trimmed
| arm | spec | ratio vs const_best | ratio vs base_t03 | ms per frame | worst view dB | median dB |
|---|---|---|---|---|---|---|
| full | none | 1.2814 | 1.1857 | 142.78 | 200.00 | 200.00 |
| base_t03 | stop:0.03 | 1.0807 | n/a | 120.52 | 51.73 | 54.37 |
| base_twin | stop:0.03 | 1.0829 | 1.0109 | 122.35 | 51.73 | 54.37 |
| const_best | const_best | n/a | 0.9253 | 105.10 | 34.48 | 37.54 |
| const_twin | const_best | 1.0000 | 0.9253 | 103.98 | 34.48 | 37.54 |
| onion | onion | 0.9857 | 0.9332 | 104.04 | 34.48 | 37.54 |
| miss_trees | miss_trees | 1.0031 | 0.9282 | 108.36 | 37.12 | 40.15 |
| read_trees | read_trees | 1.0052 | 0.9301 | 105.23 | 37.12 | 40.15 |
| miss_net | miss_net | 1.0187 | 0.9426 | 108.76 | 37.12 | 43.79 |
| read_net | read_net | 1.0192 | 0.9431 | 107.42 | 37.12 | 43.79 |

## Time by part (ms per frame, measured, reported)

### bonsai_trimmed
| arm | ms per frame | decide | frustum | projection and emit | sort | blend |
|---|---|---|---|---|---|---|
| full | 142.78 | 0.00 % | 2.87 % | 8.61 % | 3.48 % | 85.03 % |
| base_t03 | 120.52 | 0.00 % | 3.53 % | 10.58 % | 4.48 % | 81.41 % |
| base_twin | 122.35 | 0.00 % | 3.53 % | 10.36 % | 4.30 % | 81.82 % |
| const_best | 105.10 | 0.00 % | 3.82 % | 11.68 % | 4.66 % | 79.83 % |
| const_twin | 103.98 | 0.00 % | 3.83 % | 11.78 % | 4.69 % | 79.69 % |
| onion | 104.04 | 0.00 % | 3.60 % | 11.37 % | 4.72 % | 80.30 % |
| miss_trees | 108.36 | 0.02 % | 3.49 % | 11.18 % | 4.67 % | 80.64 % |
| read_trees | 105.23 | 0.00 % | 3.62 % | 11.46 % | 4.52 % | 80.40 % |
| miss_net | 108.76 | 0.07 % | 3.48 % | 11.27 % | 4.41 % | 80.77 % |
| read_net | 107.42 | 0.00 % | 3.48 % | 11.34 % | 4.43 % | 80.74 % |

## Zones: model then written (timed frames)
- bonsai_trimmed zone 2289961733: timed views 1, counted pairs 1, miss frames on route model 1, read frames on route written 1, rung 6 to 6, model then written 1.
- bonsai_trimmed zone 2290093075: timed views 1, counted pairs 1, miss frames on route model 1, read frames on route written 1, rung 6 to 6, model then written 1.
- bonsai_trimmed zone 2290223893: timed views 1, counted pairs 1, miss frames on route model 1, read frames on route written 1, rung 6 to 6, model then written 1.

## Pictures to read before any result is accepted
- bonsai_trimmed: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\236_onion_models_in_frame\quick\03_quality_bonsai\review_bonsai_trimmed.png`; 18 screenshots

## Limits
- One CPU thread, reference renderer; orbit views only, the 32 timed views of winner 231.
- Every miss frame is forced: the stored layers are removed from the onion file. Winner 231's hit share on new views was 100 %.
- The network and the trees are measured on every scene here; nothing is trained, fitted or re-chosen.
- Not claimed: a new method or a new winner; a free camera; a GPU renderer; a miss rate of real use.


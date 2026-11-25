# Graduated: 191_root_bvh_time_wider_turbo_confirm

This idea graduated to the winning ideas on 2026-11-25 (commit `4ce39d6d33b32d59fd9649954f5545a6b2d8d4f9`).

- **Frozen copy:** [`winning_ideas/191_root_bvh_time_wider_turbo_confirm/`](../../winning_ideas/191_root_bvh_time_wider_turbo_confirm/GRADUATION.md), with its full-run data in `winning_ideas/_output/191_root_bvh_time_wider_turbo_confirm/full/`
- **Verdict:** PASS 26/26; integrity REVIEW
- **Confirms:** `81_root_bvh_time_wider` (`winning_ideas/81_root_bvh_time_wider/`)
- **Evidence:** Full re-time 2026-11-25 in Turbo, about 20 minutes, PASS 26/26 under winner 81's gate, unchanged: winner 81 holds in Turbo. Same tool binary (sha256 equal to 81's verdict), 26 meshes, 216 held-out views, picks and arms (read from the winner's frozen output, each checked against its manifest); the 26 commands were rebuilt from 81's code and checked against the frozen timing headers, and the counted columns equal the record exactly. Only the power mode differs (81 was recorded in Performance). Pick against the default SAH tree: 1.4 to 87.4 % faster in Turbo, each mesh within 1 point of the record; worst CI upper end 0.9905. A/A within 0.23 % (limit 0.25 %), half-width at most 0.28 % (limit 0.5 %). 81 recorded no hash of its poses files: today's hashes are pinned and the counted parity stands in, accepted by the owner. A confirmation, not a new method; graduated on the owner's word that anything that wins graduates.

This folder stays the runnable one: re-run the idea here. Nothing was removed.

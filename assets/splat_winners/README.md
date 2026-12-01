# Recorded files of the splat winners, for the app

Copies of the files winners 232 and 231 wrote in their full runs of 2026-11-30 (four real scenes):

- `232/<scene>/policy.bin`: the zone cache of stop levels and the level trees of winner 232.
- `238/<scene>/policy.bin`: the same for winner 238 (winner 232's rule at a 28 dB floor), from its full run of 2026-11-30
  (`playground/_output/238_splat_view_stop_floor_28/full/*_policy_<scene>/<scene>/`).
- `231/<scene>/onion.bin`: the single cache of winner 231 (cells to draw and stop level per zone).
- `231/<scene>/model.bin`: the two tree models winner 231 uses on a cache miss.

Source: `playground/_output/232_splat_frustum_cells_view_stop/full/*_policy_<scene>/<scene>/` and
`playground/_output/231_splat_single_onion_cache/full/*_policy_<scene>/<scene>/` (not shipped). `files.sha256` lists the copies.
The cell ids in these files are those of the 4096 cells the app rebuilds at load with the winner's own code.

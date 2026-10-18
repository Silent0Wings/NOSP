# Variant C layout suite

```
subfrustum_tiling T=2 S=1 uniform: 9599/9599 points in exactly one cell; 3072/3072 segment midpoints inside their own cell
subfrustum_tiling T=2 S=2 uniform: 9598/9598 points in exactly one cell; 6144/6144 segment midpoints inside their own cell
subfrustum_tiling T=4 S=3 log: 9593/9593 points in exactly one cell; 9216/9216 segment midpoints inside their own cell
ray_parity T=4 S=4 uniform: 98304/98304 composed hits == brute force (48 poses x 64 rays x 32 assignments; 868 rays hit)
ray_parity T=2 S=3 log: 98304/98304 composed hits == brute force (48 poses x 64 rays x 32 assignments; 868 rays hit)
cull T=2 S=2 uniform: per-cell parity 2304/2304; union vs full over 48 poses: extra 0, missing 0 (poses with misses 0)
cull T=2 S=2 log    : per-cell parity 2304/2304; union vs full over 48 poses: extra 0, missing 0 (poses with misses 0)
cull T=2 S=3 uniform: per-cell parity 3456/3456; union vs full over 48 poses: extra 0, missing 0 (poses with misses 0)
cull T=2 S=3 log    : per-cell parity 3456/3456; union vs full over 48 poses: extra 0, missing 0 (poses with misses 0)
cull T=2 S=4 uniform: per-cell parity 4608/4608; union vs full over 48 poses: extra 0, missing 0 (poses with misses 0)
cull T=2 S=4 log    : per-cell parity 4608/4608; union vs full over 48 poses: extra 0, missing 0 (poses with misses 0)
cull T=4 S=2 uniform: per-cell parity 9216/9216; union vs full over 48 poses: extra 0, missing 0 (poses with misses 0)
cull T=4 S=2 log    : per-cell parity 9216/9216; union vs full over 48 poses: extra 0, missing 0 (poses with misses 0)
cull T=4 S=3 uniform: per-cell parity 13824/13824; union vs full over 48 poses: extra 0, missing 0 (poses with misses 0)
cull T=4 S=3 log    : per-cell parity 13824/13824; union vs full over 48 poses: extra 0, missing 0 (poses with misses 0)
cull T=4 S=4 uniform: per-cell parity 18432/18432; union vs full over 48 poses: extra 0, missing 0 (poses with misses 0)
cull T=4 S=4 log    : per-cell parity 18432/18432; union vs full over 48 poses: extra 0, missing 0 (poses with misses 0)
separability_exhaustive T=2 S=2 n=3: 52488/52488 joint assignments (4 poses x 2 workloads x 3^8) simulated cost == sum of per-cell table
overhead_counted T=2 S=3: 1181 ray restarts and 10646 duplicate visible objects over 12 poses, all in the overhead fields
frustum_cell_layout: 444400 checks, 0 failures
```

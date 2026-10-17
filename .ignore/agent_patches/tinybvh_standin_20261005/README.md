# Stand-in "tiny_bvh.h" (removed from external/tinybvh on 2026-10-16)

This 243-line file sat in `external/tinybvh/tiny_bvh.h` from 2026-10-05. It is NOT jbikker/tinybvh: it calls itself
a "reference implementation based on" tinybvh and claims Apache-2.0 (the real library is MIT). `TinyBVHIndex`,
`nosp_tinybvh_demo` and CTest `tinybvh_index` ran against it, so any "tinybvh" figure measured before 2026-10-16
measured this stand-in. Kept here for the record only; `external/` is gitignored, so this copy is its only history.
Replaced by the real library (see `external/tinybvh/VENDOR.md`).

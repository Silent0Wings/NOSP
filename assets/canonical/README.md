# Pinned canonical assets

`bunny.obj.txt` is a byte-identical copy of the canonical Stanford Bunny
(SHA-256 `e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c`).
`scripts/setup/setup_dependencies.ps1` restores `external/3d/bunny.obj.txt` from it,
because `external/*` is git-ignored and the upstream host
(graphics.stanford.edu) can be unreachable, which used to fail CI runs.

The folder also holds `suzane_lvl_0.obj` and `suzane_lvl_1.obj` (with `.mtl`
files), two levels of a Suzanne (Blender monkey) mesh. They are not covered by
the SHA-256 pin above, and their provenance is not recorded here.

It is marked `-text` in `.gitattributes`: the file has CRLF line endings, and
line-ending normalization would break the SHA-256 pin. It lives outside
`assets/models/` so tools that enumerate that folder see no new mesh.

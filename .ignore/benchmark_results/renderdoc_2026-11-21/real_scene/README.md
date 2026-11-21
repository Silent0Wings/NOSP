# RenderDoc captures of the app on a real scene (2026-11-21)

Scene `bunny_equatorial_1k`: 1,000 copies of the Stanford bunny (4,968 triangles each), camera inside the field.
One capture per backend (`bunny1k_<backend>.rdc`), its back buffer (`bunny1k_<backend>.png`) and `contact_sheet.png`.
Taken with `tools/runq/pictures.py grab-renderdoc ... --after-s 4 --keep-rdc`; about 52 s each.

Checked by the main session (contact sheet opened): every backend draws real bunnies, 405 to 419 of 1,000 copies
drawn (the camera orbits, so the frames differ slightly), the copies in one instanced draw call, green boxes on the
drawn copies, no black or empty frame.

Not checked inside the .rdc files: the exact draw-call count per frame. The older checklist figure (12 to 14 draws,
1,420 instances) describes a scene the app does not build; it is not used.

# Third-party scenes used by the splat ideas (220, 231, 232, 236, 237, 238)

The four real scenes are not in this repository's git history. They sit in `external/splat_scenes/markkellogg/`
(`bonsai`, `garden`, `stump`, `truck`, as `.ksplat` files), unpacked from `gaussian_splat_data.zip`.

Recorded 2026-12-01. What is confirmed and what is not is stated for each line.

## Where the files come from

| Item | Source | Status |
|---|---|---|
| `gaussian_splat_data.zip` (the `.ksplat` files) | Demo data of the GaussianSplats3D viewer, https://projects.markkellogg.org/downloads/gaussian_splat_data.zip (repository: https://github.com/mkkellogg/GaussianSplats3D) | Confirmed from the viewer's README. |
| bonsai, garden, stump (the captures) | Mip-NeRF 360 dataset (Barron et al., 2022). Project page: https://jonbarron.info/mipnerf360/ . Data: http://storage.googleapis.com/gresearch/refraw360/360_v2.zip . Paper: https://arxiv.org/abs/2111.12077 . Code: https://github.com/google-research/multinerf | Links given by the owner. That these three scenes of the zip are the Mip-NeRF 360 scenes is inferred from their names, not checked against the zip. |
| truck (the capture) | Tanks and Temples benchmark (Knapitsch et al., 2017), https://tanksandtemples.org/ | Inferred from the scene name. |
| The trained splats | Most likely the pretrained models of the 3D Gaussian Splatting project (Kerbl et al., 2023), converted to `.ksplat` by the viewer's author | Not confirmed for this zip. |

## Licences

| Item | Licence | Status |
|---|---|---|
| GaussianSplats3D viewer (code) | MIT | Confirmed. Covers the code, not the scene data. |
| multinerf (the Mip-NeRF 360 code) | Apache-2.0 | Given by the owner; it is the licence of the code repository. |
| Mip-NeRF 360 captures (the data) | No licence or terms of use found for the data itself | NOT CONFIRMED. The Apache-2.0 licence is the code's; I found no statement that it also covers the images. |
| Tanks and Temples data | The licence page (https://tanksandtemples.org/license/, text supplied by the owner on 2026-12-01) says two things. (1) Copyright: published under CC BY 4.0, free to share and adapt, even commercially. (2) Licence grant: installing the data is allowed only for non-commercial scientific research; any other use, in particular commercial use, is prohibited; the data may not be reproduced, modified or made available to any third party without prior written permission. Also required: a reference to the benchmark in any work that uses the dataset. | CONFIRMED from the page text. The two parts pull in different directions; the safe reading is the stricter one: non-commercial research, cite the benchmark, do not redistribute the data. |
| 3D Gaussian Splatting pretrained models | Non-commercial research licence of that project | Not confirmed for these files. |

## Mip-NeRF 360 data licence: what was found on 2026-12-01

Supplied by the owner (a search summary; I did not open the pages myself):

- The official project page (https://jonbarron.info/mipnerf360/) states no licence for the dataset (`360_v2.zip`,
  `360_extra_scenes.zip`).
- The official code repository (`google-research/multinerf`, archived) is Apache-2.0. That is the code, not the data.
- Third-party statements exist and are not authoritative for the data: a benchmark wrapper lists "various CC licences"
  for the scenes; a Kaggle re-upload is tagged MIT by its uploader; a separate re-implementation
  (`Harry-OBrien/Mip-NeRF-360`) is GPL-3.0, which is the licence of that person's code only.
- Reading: with no published data licence, the images are to be treated as all rights reserved for redistribution and
  commercial use. Academic use with citation is the common practice. Written permission from the authors
  (Jonathan T. Barron, Google Research) would settle it.

Checked here: the zip the scene files came from (`gaussian_splat_data.zip`, 13 entries) holds only the `.ksplat` files
of the four scenes. It contains no licence or readme file. `bonsai_trimmed.ksplat` is one of its own files: the
trimming was done by the viewer's author, not by this project.

State of this repository: installer 0.1.9 (released 2026-12-01 on the private repository) ships
`bonsai_trimmed.ksplat` by the owner's decision of the same day, taken before this finding. After the finding the owner confirmed it: the file stays, with a disclaimer in the README (section 7) that names the sources, claims no rights and offers removal on request.

## How this repository uses them

- Renders of the scenes appear in the book and on the site, as results of a research project, with the sources named.
- The scene files are not redistributed by this repository's git.
- The installer DOES ship one scene file: `external/splat_scenes/markkellogg/bonsai/bonsai_trimmed.ksplat` (a trimmed
  copy of bonsai, 175745 splats; `tools/package/package_manifest.json`). That is a redistribution of data derived from
  the Mip-NeRF 360 bonsai scene, whose data licence is not confirmed. No installer has been released. Before a release
  the owner decides: keep it, or drop it from the package and let the user pick a scene file.
- Commercial use of the scenes must not be assumed to be allowed.

## What the Tanks and Temples terms mean here

- The truck scene is used for timing and for renders in the book and on the site: non-commercial research, with the
  benchmark cited. That fits the grant.
- The truck data is not redistributed: it is outside git and not in the installer. Keep it that way.
- Open point, the owner's call: the grant says the data may not be "made available in any form" to third parties.
  A rendered picture in a report is normal research practice and is not the data itself, but the wording is broad.

## Citations to carry wherever the renders are shown

- J. T. Barron, B. Mildenhall, D. Verbin, P. P. Srinivasan, P. Hedman. Mip-NeRF 360: Unbounded Anti-Aliased Neural
  Radiance Fields. CVPR 2022. https://arxiv.org/abs/2111.12077
- A. Knapitsch, J. Park, Q.-Y. Zhou, V. Koltun. Tanks and Temples: Benchmarking Large-Scale Scene Reconstruction. ACM
  Transactions on Graphics, 2017.
- B. Kerbl, G. Kopanas, T. Leimkühler, G. Drettakis. 3D Gaussian Splatting for Real-Time Radiance Field Rendering. ACM
  Transactions on Graphics, 2023.
- M. Kellogg. GaussianSplats3D. https://github.com/mkkellogg/GaussianSplats3D

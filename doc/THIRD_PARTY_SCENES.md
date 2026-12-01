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
| Tanks and Temples data | The licence page names CC BY 4.0 and also limits use to non-commercial scientific research, with a citation required: https://tanksandtemples.org/license | Read from the search result of that page, not from the page itself. |
| 3D Gaussian Splatting pretrained models | Non-commercial research licence of that project | Not confirmed for these files. |

## How this repository uses them

- Renders of the scenes appear in the book and on the site, as results of a research project, with the sources named.
- The scene files are not redistributed by this repository's git.
- The installer DOES ship one scene file: `external/splat_scenes/markkellogg/bonsai/bonsai_trimmed.ksplat` (a trimmed
  copy of bonsai, 175745 splats; `tools/package/package_manifest.json`). That is a redistribution of data derived from
  the Mip-NeRF 360 bonsai scene, whose data licence is not confirmed. No installer has been released. Before a release
  the owner decides: keep it, or drop it from the package and let the user pick a scene file.
- Commercial use of the scenes must not be assumed to be allowed.

## Citations to carry wherever the renders are shown

- J. T. Barron, B. Mildenhall, D. Verbin, P. P. Srinivasan, P. Hedman. Mip-NeRF 360: Unbounded Anti-Aliased Neural
  Radiance Fields. CVPR 2022. https://arxiv.org/abs/2111.12077
- A. Knapitsch, J. Park, Q.-Y. Zhou, V. Koltun. Tanks and Temples: Benchmarking Large-Scale Scene Reconstruction. ACM
  Transactions on Graphics, 2017.
- B. Kerbl, G. Kopanas, T. Leimkühler, G. Drettakis. 3D Gaussian Splatting for Real-Time Radiance Field Rendering. ACM
  Transactions on Graphics, 2023.
- M. Kellogg. GaussianSplats3D. https://github.com/mkkellogg/GaussianSplats3D

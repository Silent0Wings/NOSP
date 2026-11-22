// Numbers of the recorded run (PASS 9/9, full run 2026-11-09). Each number is a percentage of a baseline's counted
// cost: lower is cheaper. Source: winning_ideas/75_root_split_bvh_index/README.md (Outcome) and GRADUATION.md.
export const RECORDED = [
  { what: 'Cost of the picked root, against the default SAH tree (same views)', range: '84.5 % to 98.5 %', meshes: '9 meshes' },
  { what: 'Cost of the picked root, against plain bvh-index (same views)', range: '92.8 % to 99.8 %', meshes: '9 meshes' },
  { what: 'Cost of plain bvh-index, against the default SAH tree', range: '88.3 % to 99.6 %', meshes: '8 meshes' },
  { what: 'Gain over plain bvh-index at the median', range: '2 % to 7 %', meshes: 'median' },
  { what: 'Panel members the picked root beats', range: 'at least 7 of 8 on each mesh', meshes: '9 meshes' },
  { what: 'Gate: every mesh cheaper than the default tree, upper end of the 95 % interval below 100 %', range: '9 of 9 pass', meshes: '9 meshes' }
]

// Shown on the page: the demo is an illustration, not the measurement.
export const DEMO_NOTE =
  'This demo shows the method, not the measurement. Its scene is 64 blocks, its rays are 256 parallel rays, and it tries 14 planes. Counts shown here are the demo\'s own, computed in your browser. The recorded run used 153 planes per mesh and idea 72\'s rays (64 x 64 per view). Nothing on this page is timed. The numbers in the table come from the recorded run.'

export const HOW = [
  'A root split over two bvh-index subtrees, one on each side of each of 153 axis planes, per mesh.',
  'Each joined tree is counted on idea 72\'s views: 64 x 64 rays, no jitter, the same rays for every tree.',
  'The pick per view is a nearest-neighbour lookup trained on the joined-tree costs (idea 76\'s method).',
  'Parity check: plain bvh-index matches idea 72\'s counted cost within 1e-6, or the run stops.',
  'The gate was declared by the owner on 2026-11-09 before any code or run. Counted cost only.',
  'The Recorded bunny view runs the recorded lookup itself in your browser, on the recorded bunny tables (1,224 training views, 216 held-out views). At load the page re-makes all 216 held-out picks and compares them with the picks the recorded Python code makes; it shows the count.',
  'It runs the lookup on the recorded view nearest your camera, not on your exact camera: the lookup needs the key of a recorded view. Costs shown there are recorded values; the pick is computed live.'
]

export const CAVEATS = [
  'Counted cost only. Nothing is timed. A counted gain can vanish in real time; idea 77 measures that, and its result is not on this page.',
  'The gain is small: 2 % to 7 % at the median. Idea 86\'s view-independent 8-wide BVH costs 23 % to 40 % of the default SAH tree, which is far less.',
  'Not charged: the lookup\'s inference, the rebuild (153 trees per mesh, built once offline), and the memory (up to 153 trees per mesh).',
  'Scene types do not gain more than single objects on new meshes: idea 88 passed 0 of 3.',
  'Sponza views are exterior only. Panel comparison is on jitter 0.',
  'The page\'s demo tries 14 planes by brute force; the recorded run tried 153 planes with a lookup.',
  'The recorded run stored no per-view picks, so the 216 reference picks were recomputed with the recorded code and checked against the recorded bunny numbers before the page data was written. The bunny is the only mesh live here.'
]

export const SOURCES = [
  'winning_ideas/75_root_split_bvh_index/README.md',
  'winning_ideas/75_root_split_bvh_index/GRADUATION.md',
  'doc/ideas/catalog.json (entry 75_root_split_bvh_index)',
  'tools/docs/build_page75_lookup.py (writes network/lookup75.js)'
]

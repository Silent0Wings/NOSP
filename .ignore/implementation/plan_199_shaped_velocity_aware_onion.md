# Plan: idea 199, velocity-aware onion cache with a shaped validity region and hysteresis (variant of winner 180)

Status: PLAN DRAFT, 2026-11-26, from the owner's chat of that day. Nothing built, nothing run. The gate is NOT decided: it goes to the owner as a multiple choice before any timed build. Count first.

Winner 180 (and 160, 165, 69) are frozen; this is a new variant that reads their outputs.

## Owner's idea
The cached onion made velocity or momentum aware. A cached point's validity is not one radius: each point stores 6
direction axes, each with a magnitude; together they form a curved surface that says infer / do not infer. A new point
is judged against the surface of its 3 (or 4) most aligned axes: project on the plane through the points along those
axes; the test point is where the momentum is predicted to lead, re-projected onto that surface. Plus hysteresis.

## What it reduces to (recorded)
- The 3 most aligned axes are the signs of the offset's three components; a 4th is never needed.
- Plane test: |dx| / rx + |dy| / ry + |dz| / rz <= 1 with the reach of the matching sign; with reciprocals stored it is
  3 multiplies, 2 adds, one compare; 6 numbers per cached point.
- Hysteresis: the same test with the reaches scaled (for example by 1.2) for leaving.
- Momentum: test the predicted position (current + velocity x lead), not the current one; stretch ahead, shrink behind;
  fall back to the even shell when motion is erratic.

## My two adjustments
1. Axes per point aligned to the view (toward the object, sideways, up), not to the world: answers change fast sideways
   and slowly toward or away from the object.
2. Guard the diagonals: the flat-plane form is the cautious one; probe a few diagonal directions at build time and
   shrink the reaches if they fail.

The 6 reaches are measured when the cache is built (step outward along each axis until the stored answer stops being
good enough); no network; about 6 times more probes per point at build, none at run time.

## Step 1: the count
On 180's data: the 6 reaches of the existing cached points; how lopsided they are (sideways against toward-the-object).
Go only if they differ by about 2 times or more (the exact threshold is put to the owner); else keep the plain velocity
stretch. Then: coverage per cached point, hit rate and stale answers on paths at several speeds, against 180's sphere.
Quality loss (stale answers) reported beside the gain.

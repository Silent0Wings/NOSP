# Artifact pages: publish checklist (todo artifacts-publish-grade, item 246)

Owner choices (multiple choice, 2026-11-21): winners + context pages are listed; refine the current dark look;
shell + text rework, the 3D scenes keep their logic. Deploying stays the owner's step (`.dsh/artifacts/DEPLOY_VERCEL.md`).

## Which pages

| Group | Pages | Work |
|---|---|---|
| Winners, guided layout | 75, 81, 145, 146, 149-160, 157, 162, 164, 165, 169, 171-168, 174, 175 | move onto `common/nosp.css`, text pass |
| Winners, older layout | 09 (+59), 14, 47 (+61), 56 (+62), 125 | move the shell onto the guided layout, keep the scene |
| Context (listed) | 166 scene harness, 167 fault and checks, scene-test-overview | as above, by layout |
| Kept, not listed | 106, 119, 134-136, 163, 176, nosp-winning-ideas | no rework; not linked from the landing page |

Pilot: 147 (done first; its css/style.css shows what a page keeps of its own).

## The checklist (every listed page)

1. **Shared design.** `<link rel="stylesheet" href="../common/nosp.css">` first, then the page's own css, which keeps
   only what is particular to the page. No copy of the shared tokens or components in the page's css.
2. **Head.** `<html lang="en">`, a title `NOSP · idea N · short name`, `meta description` (one plain sentence, no
   jargon), `theme-color`, `og:title`, `og:description`, `og:type`, the shared icon `../common/favicon.svg`.
3. **One plain sentence first** (the h1): what the idea does, for someone who has never heard of it. Then where the
   network is (or that there is none), the guided steps, the headline number, the caveat; details folded away.
4. **Numbers traced.** Every number shown matches its record (owner_decisions items, verdicts); recorded vs
   illustration said plainly. No number changed by the rework.
5. **Light and dark.** The theme button works, both themes readable, the scene's colours follow the theme.
6. **Phone width (375 px).** No sideways scroll (`scrollWidth == clientWidth`), the scene visible above the guide,
   the counter and controls leave most of the scene free, buttons at least 44 px high.
7. **Desktop (1440 x 900).** Guide on the left, scene on the right, nothing clipped.
8. **Keyboard and screen readers.** Every control reachable by Tab with a visible focus ring, buttons are
   `<button>`, toggles use `aria-pressed`, the guide region `aria-live="polite"`, labels on sliders.
9. **Motion.** `prefers-reduced-motion` respected (shared css); no auto-play that cannot be stopped.
10. **Weight and load.** No unused files; Babylon from the pinned CDN list; the page shows an error panel, not a blank
    canvas, when the scene cannot load. Relative links only.
11. **Privacy.** No personal names, user paths, e-mail addresses or machine names in any file.
12. **Console.** No errors on load, on every guide step, in both themes.
13. **Publish-ready mark.** A row in the table below, with the screenshots read at both widths.

## Publish-ready marks

| Page | Shared css | Head | Text | Phone | Desktop | Console | Screenshots read |
|---|---|---|---|---|---|---|---|
| 147 | yes | yes | kept | yes | yes | clean | 2026-11-21 |
| 09 | yes | yes | reworded h1 | yes | yes | clean | 2026-11-21 |
| 14 | yes | yes | reworded h1 | yes | yes | clean | 2026-11-21 |
| 47 | yes | yes | reworded h1 | yes | yes | clean | 2026-11-21 |
| 56 | yes | yes | reworded h1 | yes | yes | clean | 2026-11-21 |
| 75 | yes | yes | reworded h1 | yes | yes | clean | 2026-11-21 |
| 81 | yes | yes | reworded h1 | yes | yes | clean | 2026-11-21 |
| 125 | yes | yes | reworded h1 | yes | yes | clean | 2026-11-21 |
| 145 | yes | yes | reworded h1 | yes | yes | clean | 2026-11-21 |
| 146 | yes | yes | reworded h1 | yes | yes | clean | 2026-11-21 |
| 149-160 | yes | yes | reworded h1 | yes | yes | clean | 2026-11-21 |
| 157 | yes | yes | reworded h1 | yes | yes | clean | 2026-11-21 |
| 162 | yes | yes | reworded h1 | yes | yes | clean | 2026-11-21 |
| 164 | yes | yes | reworded h1 | yes | yes | clean | 2026-11-21 |
| 165 | yes | yes | reworded h1 | yes | yes | clean | 2026-11-21 |
| 166 | yes | yes | reworded h1 | yes | yes | clean | 2026-11-21 |
| 167 | yes | yes | reworded h1 | yes | yes | clean | 2026-11-21 |
| 169 | yes | yes | reworded h1 | yes | yes | clean | 2026-11-21 |
| 171-168 | yes | yes | reworded h1 | yes | yes | clean | 2026-11-21 |
| 174 | yes | yes | reworded h1 | yes | yes | clean | 2026-11-21 |
| 175 | yes | yes | reworded h1 | yes | yes | clean | 2026-11-21 |
| scene-test-overview | yes | yes | reworded h1 | yes | yes | clean | 2026-11-21 |
| landing index | yes | yes | new | yes | yes | clean | 2026-11-21 |

Browser check, 2026-11-21: 22 pages loaded in frames at 375 x 812 and 1440 x 900: no sideways scroll, Babylon loaded,
canvas sized, no error panel, no script error. Screenshots read: phone 09, 14, 47, 56, 147, 171, 175, landing;
desktop 09, 14, 47, 56, 125, 147, 171, scene overview, landing; light theme 145 and the landing page.
Fixed during the check: the "How it runs" card (common/nav.js) covered the heading on phones; on guided pages it is
now a folded section in the guide. 166, 167, 169, 171, 174, 175 stretched the scene to 680-820 px on phones (the
canvas takes the touches, so the page could hardly scroll); under 600 px their controls now stack under a half-screen
scene. Numbers: every percentage in each page's html and js compared before and after: none lost, none added.

Left for the owner: open the pages once on a real phone; deploy (DEPLOY_VERCEL.md). Not reworked (not listed):
106, 119, 134-136, 163, 176, nosp-winning-ideas.

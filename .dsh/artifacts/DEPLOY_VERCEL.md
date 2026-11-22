# Deploy the NOSP examples to Vercel

The site is plain static files: `index.html` (hub), one folder per example page, and `common/`. Babylon.js loads from a CDN at run time. There is no build step.

Nothing here has been deployed. You run the steps yourself.

## Recommended: CLI from inside this folder

Option (a). This folder becomes the project root, so `vercel.json` in it is used.

1. Install Node.js LTS if you do not have it.
2. Install the CLI: `npm i -g vercel`
3. Open a terminal in this folder:
   `cd <repo>\.dsh\artifacts`
4. Log in: `vercel login` (you do this in the browser).
5. Test deploy: `vercel` (accept the defaults; the settings come from `vercel.json`).
6. Public deploy: `vercel --prod`
7. Open the URL it prints. The hub is at `/`, a page is at `/nosp-125-live-cache-rebuilt/index.html`, and so on.

The first `vercel` run creates a `.vercel/` folder in this folder. Do not commit or publish it by hand.

## Alternative: Git-connected project, Root Directory set in settings

Option (b). Use this only if you want deploys on every push.

1. In Vercel, import the repository.
2. Set Root Directory to `.dsh/artifacts`.
3. Framework preset: Other. Build command: none. Output directory: leave as is (`vercel.json` sets `.`).

I could not test whether Vercel accepts a folder whose name starts with a dot as Root Directory. If it refuses, use the fallback below.

## Fallback: copy script into a plain folder (written, not run)

Use this only if option (b) is refused. Run from the repository root in Git Bash:

    rm -rf site && mkdir site && cp -r .dsh/artifacts/. site/

Then set Root Directory to `site` in Vercel. `site/vercel.json` comes along with the copy. Re-run the copy before each deploy, since `site/` is a copy and not the live folder. Add `site/` to `.gitignore` if you do not want it committed.

## What becomes public

Everything in `.dsh/artifacts/` is served except what `.vercelignore` lists (this file, `serve.bat` and
`nosp-winning-ideas/verify-imports.mjs`):

- The landing page `index.html`, `404.html`, every example page and its `css/`, `js/`, `config/`, `world/`,
  `systems/`, `ui/`, `data/` folders.
- `common/` (the shared design system `nosp.css`, the icon `favicon.svg`, `nav.js`).
- `vercel.json` (config, with basic security headers).

The landing page lists the winners and three context pages. The pages of 106, 119, 134-136, 163, 176 and the older
`nosp-winning-ideas/` viewer are still served at their own address but not linked from it.

Privacy cleanup, done 2026-11-18 before any publishing:

- The two internal briefs were moved out of this folder into the project's internal notes, so they are no longer served.
- Page texts, data-module strings and code comments were reworded. They no longer quote the owner, carry internal process labels or task ids, or name internal file paths. Source lines now name the idea and the plain file name instead. Numbers and behaviour are unchanged.
- Plain facts about decisions already taken stay as facts. A base64 data string in one mesh file was left unchanged; it is data, not a path.
- Nothing was published by this cleanup. The deploy is the owner's decision.

## How to update later

1. Edit the files.
2. Run `vercel --prod` from the same folder (or push, for option (b)).
3. Browsers may cache `.js` and `.css` for 60 seconds (set in `vercel.json`). Reload once if you do not see a change.

Rollback: Vercel dashboard, Deployments, pick the earlier one, Promote to Production.

## Checks made (2026-11-18)

- Links and imports: every `src`, `href`, `import`, `export ... from`, `import()` and `url()` in the 190 `.html`, `.js`, `.mjs`, `.css` files was checked. All local targets exist. No `file:`, `C:\`, `localhost`, or root-leading `/` paths for local files. No `../` escapes out of `.dsh/artifacts/`. Cross-page links (for example `../nosp-145-table-vs-live-occlusion/index.html`) are relative to the page, so they work from the site root and from a sub-path.
- Case: every local reference matches the file on disk exactly (case-sensitive check). No mismatches.
- Only external hosts: `cdn.babylonjs.com`, `cdn.jsdelivr.net`, `unpkg.com` (Babylon.js, with fallbacks), and `w3.org` namespace strings (not requests).
- Privacy search: no personal names, e-mail addresses, tokens, keys, passwords, or user-specific absolute paths.

## Not verified

- Whether Vercel accepts the dot-folder as Root Directory (option b).
- Whether the CLI uploads the `.vercel/` folder created in this folder.
- The `vercel.json` header pattern `/(.*)\.(js|css)` (it parses as JSON, but Vercel's matching was not tested).
- That the pages run on Vercel. No network was used, so the CDN loads were not tested.

#!/usr/bin/env node
/**
 * critical-path.mjs — dependency graph, longest open chain, and generated
 * critical-path artifacts for the backlog (.ignore/todo/todo*.md).
 *
 * READ-ONLY for the backlog: this script never writes to todo files. `--out PATH`
 * writes the artifact to PATH (refused when PATH is a todo*.md file).
 *
 * Model
 *   node  an entry (checklist line `- [ ]` / `- [x]`) whose first token is a
 *         bold name `**name**` or a backticked name `` `name` `` (lowercase id).
 *         Entries sharing an id (mirrored into a todo_*.md file) are merged.
 *   edge  `Depends on: X` on entry O  -> X precedes O     (X -> O)
 *         `Blocks: Y` on entry O      -> O precedes Y     (O -> Y)
 *         A Depends/Blocks line belongs to the nearest entry above it with a
 *         smaller indent. Only backticked (or plain) lowercase names count;
 *         `none` and prose such as "`Depends on:` / `Blocks:`" are ignored.
 *   superseded / VOID  an entry whose first 120 characters contain the uppercase
 *         word SUPERSEDED or VOID (e.g. `**SUPERSEDED (2026-10-06)**`, `**VOID**`).
 *         Heuristic: check the flagged list in the scrape report.
 *
 * Commands (default: all)
 *   scrape   dependency-scrape: nodes, edges, dangling edges, edges that touch a
 *            superseded / VOID entry
 *   path     path-compute: longest chain of OPEN entries, overall and per root.
 *            Milestones (M2/M3/M4) are not machine-readable (the Milestone Exit
 *            Gates table names no entries), so no per-milestone chain is computed.
 *            Open = `[ ]` and not superseded/VOID; closed prerequisites are ignored.
 *   emit     artifact-emit: mermaid `graph TD` block + one-line prose chain to
 *            stdout, or to the file given by --out PATH
 *   all      scrape + path
 *
 * Flags
 *   --strict        scrape: exit 1 on any dangling edge or edge touching a superseded/VOID entry
 *   --out PATH      emit: write the fenced mermaid block + prose line to PATH
 *   --check FILE    drift-check (runs alone): compare the mermaid block between
 *                   <!-- critical-path:begin --> and <!-- critical-path:end --> in FILE
 *                   with the generated one. Exit 1 on difference, 2 if markers are
 *                   missing / duplicated / out of order.
 *   -h, --help      this help
 *
 * Exit codes: 0 ok · 1 findings (--strict violation or drift) · 2 usage / IO error
 */

import { existsSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { basename, dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const TODO_DIR = join(dirname(fileURLToPath(import.meta.url)), '..', 'todo');
const BEGIN = '<!-- critical-path:begin -->';
const END = '<!-- critical-path:end -->';
const NAME_RE = /^[a-z0-9][a-z0-9_.-]*$/;
const ENTRY_RE = /^(\s*)-\s\[([ xX]?)\]\s*(.*)$/;
const ID_RE = /^(?:(?:\[(?:[^\[\]]|\[[^\]]*\])*\]|\([^)]*\))\s*)*(?:[^\w\s`*\[\]()]+\s*)*(?:\*\*|`)([a-z0-9][a-z0-9_.-]*)(?:\*\*|`)/;
const REF_MARK_RE = /(Depends on|Blocks):(?:\*\*)?/g;
const STATUS_RE = /(?<![\w-])(SUPERSEDED|VOID)(?![-\w])/;
const cmp = (a, b) => (a < b ? -1 : a > b ? 1 : 0);

const HELP = `critical-path.mjs — dependency graph + critical path for the backlog (read-only)

Usage:
  node .ignore/scripts/critical-path.mjs [scrape|path|emit|all] [--strict] [--out PATH]
  node .ignore/scripts/critical-path.mjs --check FILE

Commands (default: all = scrape + path):
  scrape   nodes / edges / dangling edges / edges to SUPERSEDED or VOID entries
  path     longest chain of OPEN entries, overall and per root
  emit     mermaid "graph TD" block + one-line prose chain (stdout, or --out PATH)

Flags:
  --strict      scrape: exit 1 on dangling or superseded/VOID edges
  --out PATH    emit: write to PATH (refused for todo*.md files)
  --check FILE  drift-check: compare the mermaid block between
                <!-- critical-path:begin --> / <!-- critical-path:end --> in FILE
                with the generated one. Exit 1 on drift, 2 if markers are bad.
  -h, --help    this help

Exit codes: 0 ok · 1 findings or drift · 2 usage / IO error`;

function fail(msg, code = 2) {
  process.stderr.write(`error: ${msg}\n`);
  process.exit(code);
}

// ---- arguments --------------------------------------------------------------
let command = null;
let strict = false;
let outPath = null;
let checkPath = null;
const argv = process.argv.slice(2);
for (let i = 0; i < argv.length; i++) {
  const a = argv[i];
  const next = () => { if (i + 1 >= argv.length) fail(`missing value for ${a}`); return argv[++i]; };
  if (a === '-h' || a === '--help') { process.stdout.write(HELP + '\n'); process.exit(0); }
  else if (a === '--strict') strict = true;
  else if (a === '--out') outPath = next();
  else if (a === '--check') checkPath = next();
  else if (['scrape', 'path', 'emit', 'all'].includes(a)) command = a;
  else fail(`unknown argument "${a}" (see --help)`);
}
if (outPath !== null && checkPath === null && command !== 'emit') fail('--out is only valid with the emit command');
if (checkPath === null && command === null) command = 'all';

// ---- parsing ----------------------------------------------------------------
const files = readdirSync(TODO_DIR).filter((f) => /^todo.*\.md$/i.test(f)).sort();
if (files.length === 0) fail(`no todo*.md files in ${TODO_DIR}`);

function parseAll() {
  const entries = [];
  const refs = [];
  const orphanRefs = [];
  let unparsedTokens = 0;

  for (const file of files) {
    const lines = readFileSync(join(TODO_DIR, file), 'utf8').split(/\r?\n/);
    const local = [];
    let inFence = false;
    lines.forEach((raw, i) => {
      if (/^\s*```/.test(raw)) { inFence = !inFence; return; }
      if (inFence) return;
      const lineNo = i + 1;
      const m = raw.match(ENTRY_RE);
      let ent = null;
      let indent;
      if (m) {
        indent = m[1].replace(/\t/g, '  ').length;
        const text = m[3];
        const idm = text.match(ID_RE);
        const st = text.slice(0, 120).match(STATUS_RE);
        ent = {
          file, line: lineNo, indent,
          id: idm ? idm[1] : null,
          open: !/^[xX]$/.test(m[2]),
          flag: st ? st[1] : null,
        };
        local.push(ent);
        entries.push(ent);
      } else {
        if (!raw.includes('Depends on:') && !raw.includes('Blocks:')) return;
        indent = raw.match(/^\s*/)[0].replace(/\t/g, '  ').length;
      }

      // owner of a Depends/Blocks mark: this entry, or the nearest entry above with smaller indent
      let owner = ent;
      if (!owner) {
        for (let j = local.length - 1; j >= 0; j--) {
          if (local[j].indent < indent) { owner = local[j]; break; }
        }
      }

      const marks = [...raw.matchAll(REF_MARK_RE)];
      marks.forEach((mk, k) => {
        const kind = mk[1] === 'Depends on' ? 'depends' : 'blocks';
        const start = mk.index + mk[0].length;
        const end = k + 1 < marks.length ? marks[k + 1].index : raw.length;
        const seg = raw.slice(start, end).split('**')[0].split(/\.\s/)[0];
        let toks = [...seg.matchAll(/`([^`]*)`/g)].map((x) => x[1].trim());
        if (toks.length === 0 && !/^\s*none\b/i.test(seg)) {
          toks = seg.split(/[,;]|\band\b/).map((s) => s.replace(/\(.*?\)/g, '').trim()).filter(Boolean);
        }
        for (const t of toks) {
          if (!NAME_RE.test(t)) { unparsedTokens++; continue; }
          if (!owner || !owner.id) { orphanRefs.push({ file, line: lineNo, kind, token: t }); continue; }
          const rec = kind === 'depends'
            ? { from: t, to: owner.id }
            : { from: owner.id, to: t };
          refs.push({ ...rec, kind, file, line: lineNo, owner: owner.id });
        }
      });
    });
  }
  return { entries, refs, orphanRefs, unparsedTokens };
}

const { entries, refs, orphanRefs, unparsedTokens } = parseAll();

// nodes: merged by id
const nodes = new Map();
for (const e of entries) {
  if (!e.id) continue;
  if (!nodes.has(e.id)) nodes.set(e.id, { id: e.id, occ: [] });
  nodes.get(e.id).occ.push(e);
}
for (const n of nodes.values()) {
  n.open = n.occ.some((o) => o.open);
  n.conflict = n.occ.some((o) => o.open) && n.occ.some((o) => !o.open);
  n.dup = n.occ.length > 1;
  const f = n.occ.find((o) => o.flag);
  n.flag = f ? f.flag : null;
  n.flagLoc = f ? `${f.file}:${f.line}` : null;
}

// edges: deduplicated, with their reference sites
const edgeMap = new Map();
for (const r of refs) {
  const k = `${r.from}\u0000${r.to}`;
  if (!edgeMap.has(k)) edgeMap.set(k, { from: r.from, to: r.to, refs: [] });
  edgeMap.get(k).refs.push(r);
}
const edges = [...edgeMap.values()].sort((a, b) => cmp(a.from, b.from) || cmp(a.to, b.to));

const dangling = edges.filter((e) => !nodes.has(e.from) || !nodes.has(e.to));
const flaggedEdges = edges.filter((e) => nodes.has(e.from) && nodes.has(e.to)
  && (nodes.get(e.from).flag || nodes.get(e.to).flag));
const selfLoops = edges.filter((e) => e.from === e.to);
const known = edges.filter((e) => nodes.has(e.from) && nodes.has(e.to));

// ---- scrape -----------------------------------------------------------------
function scrapeReport() {
  const out = [];
  const openN = [...nodes.values()].filter((n) => n.open).length;
  const flagN = [...nodes.values()].filter((n) => n.flag).length;
  const dupN = [...nodes.values()].filter((n) => n.dup);
  const depN = edges.reduce((s, e) => s + e.refs.filter((r) => r.kind === 'depends').length, 0);
  const blkN = refs.length - depN;
  out.push(`== dependency-scrape (${files.length} files: ${files.join(', ')}) ==`);
  out.push(`entries with an id: ${entries.filter((e) => e.id).length} · unique nodes: ${nodes.size} `
    + `(open ${openN}, closed ${nodes.size - openN}, superseded/VOID ${flagN})`);
  out.push(`duplicate ids merged: ${dupN.length}`
    + (dupN.length ? ` (conflicting open/closed: ${dupN.filter((n) => n.conflict).length})` : ''));
  for (const n of dupN.slice(0, 15)) {
    out.push(`    ${n.id}: ${n.occ.map((o) => `${o.file}:${o.line}${o.open ? '' : '[x]'}`).join(', ')}`);
  }
  out.push(`reference marks resolved: ${refs.length} (Depends ${depN}, Blocks ${blkN}) -> unique edges: ${edges.length}`
    + ` (resolved ${known.length})`);
  out.push(`dangling edges (endpoint is not an entry): ${dangling.length}`);
  for (const e of dangling) {
    const missing = [!nodes.has(e.from) ? e.from : null, !nodes.has(e.to) ? e.to : null].filter(Boolean);
    out.push(`    ${e.from} -> ${e.to}   missing: ${missing.join(', ')}   at ${e.refs[0].file}:${e.refs[0].line} (owner ${e.refs[0].owner})`);
  }
  out.push(`edges touching a SUPERSEDED/VOID entry: ${flaggedEdges.length}`);
  for (const e of flaggedEdges) {
    const bad = [e.from, e.to].filter((id) => nodes.get(id) && nodes.get(id).flag);
    const where = bad.map((id) => `${id} [${nodes.get(id).flag} at ${nodes.get(id).flagLoc}]`).join(', ');
    out.push(`    ${e.from} -> ${e.to}   ${where}   at ${e.refs[0].file}:${e.refs[0].line}`);
  }
  out.push(`self-references: ${selfLoops.length}`);
  out.push(`ignored: non-name tokens ${unparsedTokens}; reference marks with no owning entry: ${orphanRefs.length}`);
  for (const o of orphanRefs.slice(0, 10)) out.push(`    ${o.file}:${o.line} ${o.kind} ${o.token}`);
  return { text: out.join('\n'), violations: dangling.length + flaggedEdges.length };
}

// ---- path-compute -----------------------------------------------------------
function computePaths() {
  const openIds = new Set();
  const excluded = [];
  for (const n of nodes.values()) {
    if (!n.open) continue;
    if (n.flag) { excluded.push(n.id); continue; }
    openIds.add(n.id);
  }
  const adj = new Map();
  const indegInit = new Map();
  for (const id of openIds) { adj.set(id, []); indegInit.set(id, 0); }
  const openEdges = [];
  for (const e of edges) {
    if (!openIds.has(e.from) || !openIds.has(e.to) || e.from === e.to) continue;
    openEdges.push(e);
    adj.get(e.from).push(e.to);
    indegInit.set(e.to, indegInit.get(e.to) + 1);
  }

  // Kahn topological order (deterministic: sorted queue and sorted successors)
  const indeg = new Map(indegInit);
  const queue = [...openIds].filter((id) => indeg.get(id) === 0).sort(cmp);
  const order = [];
  while (queue.length) {
    const u = queue.shift();
    order.push(u);
    for (const v of [...adj.get(u)].sort(cmp)) {
      indeg.set(v, indeg.get(v) - 1);
      if (indeg.get(v) === 0) queue.push(v);
    }
  }
  const inOrder = new Set(order);
  const cycles = [...openIds].filter((id) => !inOrder.has(id)).sort(cmp);

  // longest chain ending at each node
  const best = new Map();
  const back = new Map();
  for (const id of order) best.set(id, 1);
  for (const u of order) {
    for (const v of adj.get(u)) {
      if (!inOrder.has(v)) continue;
      if (best.get(u) + 1 > best.get(v)) { best.set(v, best.get(u) + 1); back.set(v, u); }
    }
  }
  let end = null;
  for (const id of [...order].sort(cmp)) {
    if (end === null || best.get(id) > best.get(end)) end = id;
  }
  const chain = [];
  for (let c = end; c !== undefined && c !== null; c = back.get(c)) chain.unshift(c);

  // longest chain starting at each node
  const bf = new Map();
  const nxt = new Map();
  for (let k = order.length - 1; k >= 0; k--) {
    const u = order[k];
    let len = 1;
    let nx = null;
    for (const v of [...adj.get(u)].sort(cmp)) {
      if (!inOrder.has(v)) continue;
      if (bf.get(v) + 1 > len) { len = bf.get(v) + 1; nx = v; }
    }
    bf.set(u, len);
    if (nx) nxt.set(u, nx);
  }
  const roots = [];
  for (const id of [...openIds].sort(cmp)) {
    if (indegInit.get(id) !== 0 || !inOrder.has(id) || adj.get(id).length === 0) continue;
    const path = [id];
    for (let c = nxt.get(id); c; c = nxt.get(c)) path.push(c);
    roots.push({ root: id, len: path.length, path });
  }
  roots.sort((a, b) => b.len - a.len || cmp(a.root, b.root));

  const touched = new Set();
  for (const e of openEdges) { touched.add(e.from); touched.add(e.to); }
  return {
    openIds, excluded, openEdges, cycles, chain, roots,
    isolated: openIds.size - touched.size,
  };
}

function pathReport(p) {
  const out = [];
  out.push('== path-compute (OPEN entries only) ==');
  out.push(`open nodes: ${p.openIds.size} (no open edge: ${p.isolated}) · open edges: ${p.openEdges.length}`);
  out.push(`excluded (open but SUPERSEDED/VOID): ${p.excluded.length ? p.excluded.join(', ') : 'none'}`);
  out.push(`cycles among open entries: ${p.cycles.length ? p.cycles.join(', ') : 'none'}`);
  out.push('milestones M2/M3/M4: not machine-readable (the Milestone Exit Gates table names no entries);'
    + ' chains are computed overall and per root instead.');
  out.push(`overall longest open chain: ${p.chain.length} nodes`);
  out.push(`  ${p.chain.join(' -> ') || '(none)'}`);
  const multi = p.roots.filter((r) => r.len >= 2);
  out.push(`per-root longest chains (roots with >= 2 nodes: ${multi.length}; top ${Math.min(25, multi.length)}):`);
  for (const r of multi.slice(0, 25)) out.push(`  ${String(r.len).padStart(3)}  ${r.path.join(' -> ')}`);
  return out.join('\n');
}

// ---- artifact-emit ----------------------------------------------------------
function buildMermaid(p) {
  const used = new Set();
  for (const e of p.openEdges) { used.add(e.from); used.add(e.to); }
  const ids = [...used].sort(cmp);
  const label = new Map(ids.map((id, k) => [id, `n${k}`]));
  const lines = ['graph TD'];
  if (ids.length === 0) {
    lines.push('    none["no open dependency edges"]');
    return lines;
  }
  for (const id of ids) lines.push(`    ${label.get(id)}["${id}"]`);
  const sorted = [...p.openEdges].sort((a, b) => cmp(a.from, b.from) || cmp(a.to, b.to));
  const chainPairs = new Set();
  for (let k = 0; k + 1 < p.chain.length; k++) chainPairs.add(`${p.chain[k]}\u0000${p.chain[k + 1]}`);
  const chainEdgeIdx = [];
  sorted.forEach((e, k) => {
    lines.push(`    ${label.get(e.from)} --> ${label.get(e.to)}`);
    if (chainPairs.has(`${e.from}\u0000${e.to}`)) chainEdgeIdx.push(k);
  });
  if (p.chain.length >= 2) {
    lines.push('    classDef crit fill:#fde68a,stroke:#b45309,stroke-width:2px');
    lines.push(`    class ${p.chain.map((id) => label.get(id)).join(',')} crit`);
    if (chainEdgeIdx.length) lines.push(`    linkStyle ${chainEdgeIdx.join(',')} stroke:#b45309,stroke-width:3px`);
  }
  return lines;
}

function proseLine(p) {
  if (p.chain.length < 2) return 'Critical path: no open dependency chain.';
  return `Critical path (open entries, longest chain, ${p.chain.length} nodes): ${p.chain.join(' -> ')}`;
}

function emitArtifacts(p) {
  const mer = buildMermaid(p);
  return { mer, prose: proseLine(p), fenced: ['```mermaid', ...mer, '```'].join('\n') };
}

function guardOut(p) {
  const abs = resolve(process.cwd(), p);
  if (dirname(abs) === resolve(TODO_DIR) && /^todo.*\.md$/i.test(basename(abs))) {
    fail(`refusing to write into a backlog file: ${abs}`);
  }
  return abs;
}

// ---- drift-check ------------------------------------------------------------
function driftCheck(file, mer) {
  const abs = resolve(process.cwd(), file);
  if (!existsSync(abs)) fail(`no such file: ${abs}`);
  const lines = readFileSync(abs, 'utf8').split(/\r?\n/);
  const trimmed = lines.map((l) => l.trim());
  const b = trimmed.indexOf(BEGIN);
  const e = trimmed.indexOf(END);
  const bad = b < 0 || e < 0 || e < b
    || trimmed.indexOf(BEGIN, b + 1) >= 0 || trimmed.indexOf(END, e + 1) >= 0;
  if (bad) {
    process.stdout.write(`drift-check: markers ${BEGIN} / ${END} missing, duplicated or out of order in ${abs}\n`);
    process.exit(2);
  }
  const region = lines.slice(b + 1, e);
  const start = region.findIndex((l) => l.trim() === 'graph TD');
  const block = [];
  if (start >= 0) {
    for (let k = start; k < region.length; k++) {
      const s = region[k].trim();
      if (s === '' || s.startsWith('```')) break;
      block.push(s);
    }
  }
  const want = mer.map((s) => s.trim());
  const same = block.length === want.length && block.every((s, k) => s === want[k]);
  if (same) {
    process.stdout.write(`drift-check: OK (${abs}, ${want.length} mermaid lines)\n`);
    return 0;
  }
  let k = 0;
  while (k < Math.max(block.length, want.length) && block[k] === want[k]) k++;
  process.stdout.write([
    `drift-check: DRIFT in ${abs}`,
    start < 0 ? "  no 'graph TD' block found between the markers" : `  first difference at mermaid line ${k + 1}`,
    `    in file:   ${block[k] ?? '<end of block>'}`,
    `    generated: ${want[k] ?? '<end of block>'}`,
    '  regenerate with: node .ignore/scripts/critical-path.mjs emit --out <file> (then paste between the markers)',
    '',
  ].join('\n'));
  return 1;
}

// ---- main -------------------------------------------------------------------
let exitCode = 0;
const paths = computePaths();

if (checkPath !== null) {
  exitCode = driftCheck(checkPath, buildMermaid(paths));
} else {
  if (command === 'scrape' || command === 'all') {
    const s = scrapeReport();
    process.stdout.write(s.text + '\n');
    if (strict && s.violations > 0) exitCode = 1;
  }
  if (command === 'path' || command === 'all') {
    if (command === 'all') process.stdout.write('\n');
    process.stdout.write(pathReport(paths) + '\n');
  }
  if (command === 'emit') {
    const art = emitArtifacts(paths);
    if (outPath !== null) {
      const abs = guardOut(outPath);
      writeFileSync(abs, `${art.fenced}\n\n${art.prose}\n`, 'utf8');
      process.stdout.write(`wrote ${abs} (${art.mer.length} mermaid lines + prose)\n`);
    } else {
      process.stdout.write(`${art.fenced}\n\n${art.prose}\n`);
    }
  }
}
process.exitCode = exitCode;

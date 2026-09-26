#!/usr/bin/env node
/**
 * todo-entries.mjs — dump checklist entries from .ignore/todo/todo_*.md as JSON.
 *
 * READ-ONLY: parses backlog files, never modifies them.
 *
 * Usage:
 *   node .ignore/scripts/todo-entries.mjs [status] [flags]
 *
 * Positional status (or use --status):
 *   open | [ ]        only unchecked entries
 *   closed | [x]      only checked entries
 *   both | all        everything            (default)
 *
 * Flags:
 *   --status <s>          same as positional (last one wins)
 *   --difficulty <a,b>    comma list, case-insensitive
 *                         (small, medium, large, epic, x-large, trivial, hard, tbd, ...)
 *   --effort <a,b>        comma list, case-insensitive (low, medium, high, ...)
 *   --plan <with|without|any>   filter by presence of a "— plan: <path>" link
 *   --file <substr>       only files whose name contains substr (e.g. camera, spatial)
 *   --top                 only top-level entries (depth 0, skip nested sub-items)
 *   --stats               add a summary block for the filtered result
 *   --compact             single-line JSON instead of pretty-printed
 *   -h, --help            this help
 *
 * Examples:
 *   node .ignore/scripts/todo-entries.mjs open
 *   node .ignore/scripts/todo-entries.mjs open --difficulty Medium,Hard --plan with
 *   node .ignore/scripts/todo-entries.mjs [ ] --file camera --stats
 *   node .ignore/scripts/todo-entries.mjs both --file spatial --top --compact
 */

import { readdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const TODO_DIR = join(dirname(fileURLToPath(import.meta.url)), '..', 'todo');

const HELP = `todo-entries.mjs — list backlog checklist entries as JSON (read-only)

Usage:
  node .ignore/scripts/todo-entries.mjs [status] [flags]

Status:  open ([ ]) | closed ([x]) | both (default)   (also: --status)
Flags:   --difficulty small,large   --effort low,high   --plan with|without|any
         --file <substr>   --top   --stats   --compact   -h|--help

Examples:
  node .ignore/scripts/todo-entries.mjs open
  node .ignore/scripts/todo-entries.mjs open --difficulty Medium,Hard --plan with
  node .ignore/scripts/todo-entries.mjs [ ] --file camera --stats
  node .ignore/scripts/todo-entries.mjs both --file spatial --top --compact`;

function fail(msg) {
  process.stderr.write(`error: ${msg}\n\n${HELP}\n`);
  process.exit(1);
}

function normalizeStatus(v) {
  const s = String(v).toLowerCase().replace(/[\s[\]]/g, ''); // "[ ]" -> "", "[x]" -> "x"
  if (s === '' || s === 'open' || s === 'o') return 'open';
  if (s === 'x' || s === 'closed' || s === 'c' || s === 'done') return 'closed';
  if (s === 'both' || s === 'all' || s === 'any') return 'both';
  fail(`unknown status "${v}" (use open, closed/[x], or both)`);
}

function normalizeList(v, flag) {
  return v.split(',').map((s) => s.trim().toLowerCase()).filter(Boolean)
    .map((s) => { if (!/^[a-z][a-z0-9 -]*$/.test(s)) fail(`bad ${flag} value "${s}"`); return s; });
}

// ---- argument parsing -------------------------------------------------------
const opts = {
  status: null, difficulty: null, effort: null,
  plan: 'any', file: null, top: false, stats: false, compact: false,
};

const args = process.argv.slice(2);
for (let i = 0; i < args.length; i++) {
  const a = args[i];
  const next = () => { if (i + 1 >= args.length) fail(`missing value for ${a}`); return args[++i]; };
  switch (a) {
    case '-h': case '--help': console.log(HELP); process.exit(0);
    case '--status': opts.status = normalizeStatus(next()); break;
    case '--difficulty': opts.difficulty = normalizeList(next(), a); break;
    case '--effort': opts.effort = normalizeList(next(), a); break;
    case '--plan': {
      const v = next().toLowerCase();
      if (['with', 'yes', 'true', '1', 'has'].includes(v)) opts.plan = 'with';
      else if (['without', 'no', 'false', '0', 'none'].includes(v)) opts.plan = 'without';
      else if (['any', 'all'].includes(v)) opts.plan = 'any';
      else fail(`unknown --plan value "${v}" (use with, without, or any)`);
      break;
    }
    case '--file': opts.file = next().toLowerCase(); break;
    case '--top': opts.top = true; break;
    case '--stats': opts.stats = true; break;
    case '--compact': opts.compact = true; break;
    default:
      if (a.startsWith('-')) fail(`unknown flag "${a}"`);
      opts.status = normalizeStatus(a);
  }
}
if (opts.status === null) opts.status = 'both';

// ---- entry parsing ----------------------------------------------------------
const ENTRY_RE = /^(\s*)-\s\[([ xX]?)\]\s*(.*)$/;
const DIFF_RE = /\bDifficulty:\s*([A-Za-z]+(?:[ -][A-Za-z]+)?)/;
const EFF_RE = /\bEffort:\s*((?:Very\s+)?[A-Za-z]+)/;
const PLAN_RE = /\bplan(?:\s*\([^)]*\))?\s*:\s*(\S+?\.md)/g;
const JUNK_PREFIX = /^[\s\u2014\u2013\u2010-\u2015\u00E2\u20AC\u201C\u201D''"]+/;

function extractTarget(body, effMatch) {
  if (!effMatch) return null;
  const after = body.slice(effMatch.index + effMatch[0].length);
  if (/^\s*\)/.test(after)) return null;
  let t = after.replace(JUNK_PREFIX, '');
  t = t.split(/\s*plan\s*:/)[0];
  t = t.replace(/[\s)\u2014\u2013\u2010-\u2015\u00E2\u20AC\u201C\u201D-]+$/, '').trim();
  return t || null;
}

function extractTitle(body) {
  const bold = body.match(/\*\*([^*]+)\*\*/);
  if (bold) return bold[1].trim();
  const colon = body.indexOf(' : ');
  let t = (colon > 0 ? body.slice(0, colon) : body).trim();
  if (t.length > 120) t = t.slice(0, 117) + '...';
  return t;
}

function parseFile(file) {
  const entries = [];
  let inFence = false;
  const lines = readFileSync(join(TODO_DIR, file), 'utf8').split(/\r?\n/);
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (/^\s*```/.test(line)) { inFence = !inFence; continue; }
    if (inFence) continue;
    const m = line.match(ENTRY_RE);
    if (!m) continue;
    const body = m[3];
    const diffM = body.match(DIFF_RE);
    const effM = body.match(EFF_RE);
    const plans = [];
    for (const pm of body.matchAll(PLAN_RE)) plans.push(pm[1]);
    const checked = /^[xX]$/.test(m[2]);
    entries.push({
      file,
      line: i + 1,
      depth: m[1].replace(/\t/g, '  ').length,
      status: checked ? 'closed' : 'open',
      title: extractTitle(body),
      difficulty: diffM ? diffM[1] : null,
      effort: effM ? effM[1] : null,
      target: extractTarget(body, effM),
      plan: plans.length ? plans[0] : null,
      plans,
    });
  }
  return entries;
}

// ---- filter + emit ----------------------------------------------------------
const files = readdirSync(TODO_DIR)
  .filter((f) => /^todo.*\.md$/i.test(f))
  .filter((f) => !opts.file || f.toLowerCase().includes(opts.file))
  .sort();
if (files.length === 0) fail(`no todo files matched --file "${opts.file}"`);

let entries = [];
for (const f of files) entries = entries.concat(parseFile(f));

entries = entries.filter((e) => {
  if (opts.status !== 'both' && e.status !== opts.status) return false;
  if (opts.top && e.depth !== 0) return false;
  if (opts.difficulty && (!e.difficulty || !opts.difficulty.includes(e.difficulty.toLowerCase()))) return false;
  if (opts.effort && (!e.effort || !opts.effort.includes(e.effort.toLowerCase().replace(/\s+/g, ' ')))) return false;
  if (opts.plan === 'with' && !e.plan) return false;
  if (opts.plan === 'without' && e.plan) return false;
  return true;
});

const result = {
  filters: {
    status: opts.status,
    difficulty: opts.difficulty || 'any',
    effort: opts.effort || 'any',
    plan: opts.plan,
    file: opts.file || 'any',
    top: opts.top,
  },
  count: entries.length,
  entries,
};

if (opts.stats) {
  const byDifficulty = {};
  const byFile = {};
  let open = 0, closed = 0, withPlan = 0;
  for (const e of entries) {
    if (e.status === 'open') open++; else closed++;
    if (e.plan) withPlan++;
    const d = e.difficulty || 'UNGRADED';
    byDifficulty[d] = (byDifficulty[d] || 0) + 1;
    byFile[e.file] = (byFile[e.file] || 0) + 1;
  }
  result.summary = {
    open, closed, withPlan, withoutPlan: entries.length - withPlan, byDifficulty, byFile,
  };
}

process.stdout.write(JSON.stringify(result, null, opts.compact ? 0 : 2) + '\n');

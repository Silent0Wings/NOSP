#!/usr/bin/env node
/**
 * validate-tracker.mjs — tracker integrity routine (run after EVERY tracker edit).
 *
 * Runs the existing read-only tracker checks in order, aggregates their results,
 * and exits non-zero if any check fails ("fail closed"):
 *
 *   1. orphan-reference-check  check-orphan-references.js --json
 *                              FAILS on dead links (missing target on a ticked item).
 *                              Planned references and placeholders are reported, not failed.
 *   2. orphan-plan-check       check-orphaned-plans.js --json
 *                              FAILS on any orphaned plan in .ignore/implementation/.
 *   3. stats-snapshot          todo-entries.mjs both --stats
 *                              RECORDED (open/closed/plan counts); fails only if it cannot run.
 *
 * The underlying scripts are reused, not reimplemented. This script only spawns them
 * (with the repository root as cwd) and reads their JSON summaries.
 *
 * READ-ONLY: nothing under .ignore/ is modified.
 *
 * Usage:
 *   node .ignore/scripts/validate-tracker.mjs [--json]
 *
 * Flags:
 *   --json     print the aggregated result as JSON instead of the text report
 *   -h, --help this help
 *
 * Exit codes:
 *   0  clean: both checks report zero dead links / zero orphaned plans
 *   1  at least one check failed (or a check script could not run)
 */

import { spawnSync } from 'node:child_process';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const SCRIPTS_DIR = dirname(fileURLToPath(import.meta.url));
const ROOT = resolve(SCRIPTS_DIR, '..', '..');
const MAX_BUFFER = 256 * 1024 * 1024;
const MAX_LISTED = 50;

const HELP = `validate-tracker.mjs — tracker integrity routine (read-only)

Usage:
  node .ignore/scripts/validate-tracker.mjs [--json]

Runs, in order:
  1. orphan-reference-check  (check-orphan-references.js)  fails on dead links
  2. orphan-plan-check       (check-orphaned-plans.js)     fails on orphaned plans
  3. stats-snapshot          (todo-entries.mjs both --stats) recorded

Flags:  --json   aggregated result as JSON   -h|--help   this help
Exit:   0 = clean, 1 = a check failed`;

function runNode(script, args) {
  const r = spawnSync(process.execPath, [join(SCRIPTS_DIR, script), ...args], {
    cwd: ROOT,
    encoding: 'utf8',
    maxBuffer: MAX_BUFFER,
  });
  if (r.error) return { ok: false, detail: r.error.message, stdout: '' };
  if (r.status !== 0) {
    const firstErrLine = (r.stderr || '').trim().split(/\r?\n/)[0] || '';
    return { ok: false, detail: `exit code ${r.status}${firstErrLine ? `: ${firstErrLine}` : ''}`, stdout: '' };
  }
  return { ok: true, stdout: r.stdout || '' };
}

function runJson(script, args, id) {
  const run = runNode(script, args);
  if (!run.ok) return { error: `${id}: ${script} did not run (${run.detail})` };
  try {
    return { data: JSON.parse(run.stdout) };
  } catch (e) {
    return { error: `${id}: ${script} did not print JSON (${e.message})` };
  }
}

function checkDeadLinks() {
  const id = 'orphan-reference-check';
  const { data, error } = runJson('check-orphan-references.js', ['--json'], id);
  if (error) return { id, pass: false, error };
  const s = data.summary;
  return {
    id,
    pass: s.missingReferencesCount === 0,
    counts: {
      deadLinks: s.missingReferencesCount,
      planned: s.plannedReferencesCount,
      placeholders: s.placeholderReferencesCount,
      valid: s.validReferencesCount,
    },
    findings: data.missingReferences.map((r) => `${r.todoFile}:${r.line} -> ${r.cleanedReference}`),
  };
}

function checkOrphanedPlans() {
  const id = 'orphan-plan-check';
  const { data, error } = runJson('check-orphaned-plans.js', ['--json'], id);
  if (error) return { id, pass: false, error };
  const s = data.summary;
  return {
    id,
    pass: s.orphanedCount === 0,
    counts: {
      orphaned: s.orphanedCount,
      mentioned: s.mentionedCount,
      totalPlans: s.totalImplementationFiles,
    },
    findings: data.orphaned.map((f) => f.path),
  };
}

function statsSnapshot() {
  const id = 'stats-snapshot';
  const { data, error } = runJson('todo-entries.mjs', ['both', '--stats'], id);
  if (error) return { id, pass: false, error };
  const s = data.summary;
  return {
    id,
    pass: true,
    recorded: true,
    counts: {
      open: s.open,
      closed: s.closed,
      withPlan: s.withPlan,
      withoutPlan: s.withoutPlan,
    },
    byDifficulty: s.byDifficulty,
  };
}

function formatCounts(counts) {
  return Object.entries(counts).map(([k, v]) => `${k} ${v}`).join(' | ');
}

function printText(checks, overallPass) {
  const label = (c) => (c.error ? 'ERROR' : c.recorded ? 'RECORDED' : c.pass ? 'PASS' : 'FAIL');
  const lines = [];
  lines.push(`Tracker validation routine (repo: ${ROOT})`);
  checks.forEach((c, i) => {
    lines.push(`[${i + 1}/${checks.length}] ${c.id}: ${label(c)}${c.counts ? `  ${formatCounts(c.counts)}` : ''}`);
    if (c.error) lines.push(`    ${c.error}`);
    if (c.byDifficulty) lines.push(`    by difficulty: ${JSON.stringify(c.byDifficulty)}`);
    if (!c.pass && c.findings && c.findings.length) {
      const shown = c.findings.slice(0, MAX_LISTED);
      shown.forEach((f) => lines.push(`    - ${f}`));
      if (c.findings.length > shown.length) lines.push(`    ... ${c.findings.length - shown.length} more`);
    }
  });
  const failed = checks.filter((c) => !c.pass).length;
  lines.push('');
  lines.push(overallPass ? 'RESULT: CLEAN' : `RESULT: FAILED (${failed} check${failed === 1 ? '' : 's'})`);
  process.stdout.write(lines.join('\n') + '\n');
}

function main() {
  const args = process.argv.slice(2);
  if (args.includes('-h') || args.includes('--help')) {
    console.log(HELP);
    return 0;
  }
  const unknown = args.filter((a) => a !== '--json');
  if (unknown.length) {
    process.stderr.write(`error: unknown argument "${unknown[0]}"\n\n${HELP}\n`);
    return 1;
  }

  const checks = [checkDeadLinks(), checkOrphanedPlans(), statsSnapshot()];
  const overallPass = checks.every((c) => c.pass);

  if (args.includes('--json')) {
    process.stdout.write(JSON.stringify({ root: ROOT, pass: overallPass, checks }, null, 2) + '\n');
  } else {
    printText(checks, overallPass);
  }
  return overallPass ? 0 : 1;
}

process.exitCode = main();

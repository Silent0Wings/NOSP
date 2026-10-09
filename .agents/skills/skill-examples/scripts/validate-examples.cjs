#!/usr/bin/env node
/**
 * Validate (and optionally regenerate) skill example catalogs.
 *
 *   node validate-examples.cjs [<skill> ...] [--write] [--run]
 *
 * With no skill arguments every skill under the skills root that has an
 * `examples/` folder in the shared schema is checked. Checks: each example
 * folder has a well-formed `example.json`, listed files exist, `catalog.json`
 * matches the folders (`--write` regenerates it), and `skills[]` names exist.
 * `--run` also re-executes every example that carries a `command` and compares
 * trimmed stdout to `expected.stdout`, or checks that stdout contains every
 * `expected.contains` fragment when the output has machine-specific paths.
 *
 * `expected.exitCode` (default 0) is compared with the process status; `{tmp}` in `command`
 * expands to a scratch directory and `expected.files: [{ path, objStats: { v, f, vn } }]`
 * counts Wavefront OBJ lines in a file the command wrote.
 *
 * A catalog with a top-level `"generated": true` is a different shape: a
 * wider, machine-built index over files that already exist elsewhere (e.g.
 * a third-party example tree), addressed by `path` rather than a per-label
 * `<label>/example.json` folder. For these, the 3-6-entry folder scan and
 * `--write` regeneration are skipped entirely; validation is structural only
 * (every entry has `title`/`description`/`tags`/`kind`/`path`, `kind` is
 * valid, and `path` resolves to a real file under the repo root) and the
 * catalog itself — built by the skill's own generator script, not this
 * tool — is treated as the source of truth.
 *
 * Exit code 0 when clean, 1 when any problem was found.
 */

'use strict'

const fs = require('node:fs')
const path = require('node:path')
const os = require('node:os')
const { spawnSync } = require('node:child_process')

const SKILLS_ROOT = path.resolve(__dirname, '..', '..')
const REPO_ROOT = path.resolve(SKILLS_ROOT, '..', '..')
const KINDS = new Set(['input-output', 'recipe', 'artifact'])
const LABEL = /^[a-z0-9]+(?:-[a-z0-9]+)*$/
const MAX_EXAMPLE_BYTES = 64 * 1024

const problems = []
const problem = (skill, message) => problems.push(`${skill}: ${message}`)

function listExampleDirs(examplesDir) {
  return fs.readdirSync(examplesDir, { withFileTypes: true })
    .filter(entry => entry.isDirectory() && fs.existsSync(path.join(examplesDir, entry.name, 'example.json')))
    .map(entry => entry.name)
    .sort()
}

function readExample(skill, dir, label) {
  const file = path.join(dir, 'example.json')
  const size = fs.statSync(file).size
  if (size > MAX_EXAMPLE_BYTES) problem(skill, `${label}/example.json is ${size} bytes (limit ${MAX_EXAMPLE_BYTES})`)
  let example
  try {
    example = JSON.parse(fs.readFileSync(file, 'utf8'))
  } catch (error) {
    problem(skill, `${label}/example.json is not valid JSON: ${error.message}`)
    return undefined
  }
  if (example.label !== label) problem(skill, `${label}: "label" must equal the folder name`)
  if (!LABEL.test(label)) problem(skill, `${label}: label must be kebab-case`)
  for (const field of ['title', 'description']) {
    if (typeof example[field] !== 'string' || example[field].trim() === '') problem(skill, `${label}: "${field}" is required`)
  }
  if (!Array.isArray(example.tags) || example.tags.length === 0) problem(skill, `${label}: "tags" needs at least one tag`)
  if (!KINDS.has(example.kind)) problem(skill, `${label}: "kind" must be one of ${[...KINDS].join(', ')}`)
  if (example.kind === 'input-output' && (example.input === undefined || example.expected === undefined)) {
    problem(skill, `${label}: input-output examples need "input" and "expected"`)
  }
  for (const file of example.files ?? []) {
    if (!fs.existsSync(path.join(dir, file))) problem(skill, `${label}: listed file "${file}" is missing`)
  }
  for (const related of example.skills ?? []) {
    if (!fs.existsSync(path.join(SKILLS_ROOT, related, 'SKILL.md'))) problem(skill, `${label}: skills[] names unknown skill "${related}"`)
  }
  return example
}

function objStats(text) {
  const count = pattern => (text.match(pattern) ?? []).length
  return { v: count(/^v /gm), f: count(/^f /gm), vn: count(/^vn /gm) }
}

function runExample(skill, skillDir, label, example) {
  if (!Array.isArray(example.command)) return
  // `{tmp}` expands to a per-run scratch directory (forward slashes, safe to pass to Python).
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'skill-example-')).replaceAll('\\', '/')
  try {
    runCommand(skill, skillDir, label, example, tmp)
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true })
  }
}

function runCommand(skill, skillDir, label, example, tmp) {
  const expand = part => String(part).replaceAll('{skill}', skillDir).replaceAll('{tmp}', tmp)
  const argv = example.command.map(expand)
  const env = { ...process.env }
  for (const [key, value] of Object.entries(example.env ?? {})) {
    if (value === null) delete env[key]
    else env[key] = String(value)
  }
  const result = spawnSync(argv[0], argv.slice(1), { encoding: 'utf8', timeout: 60000, env })
  if (result.error !== undefined) {
    problem(skill, `${label}: command failed to start (${result.error.message})`)
    return
  }
  const expectedExit = example.expected?.exitCode ?? 0
  if (result.status !== expectedExit) problem(skill, `${label}: exit code ${result.status}, expected ${expectedExit}`)
  for (const check of example.expected?.files ?? []) {
    const file = expand(check.path)
    if (!fs.existsSync(file)) {
      problem(skill, `${label}: expected output file "${check.path}" was not written`)
      continue
    }
    const stats = objStats(fs.readFileSync(file, 'utf8'))
    for (const [key, value] of Object.entries(check.objStats ?? {})) {
      if (stats[key] !== value) problem(skill, `${label}: ${check.path} has ${stats[key]} "${key}" lines, expected ${value}`)
    }
  }
  const normalize = text => String(text).replace(/\r\n/g, '\n').trim()
  const actual = normalize(`${result.stdout}${example.expected?.stream === 'stderr' ? result.stderr : ''}`)
  if (Array.isArray(example.expected?.contains)) {
    // Output that carries machine-specific paths: check the stable fragments only.
    for (const fragment of example.expected.contains) {
      if (!actual.includes(fragment)) problem(skill, `${label}: output lost "${fragment}".\n    actual: ${JSON.stringify(actual.slice(0, 400))}`)
    }
    return
  }
  if (example.expected?.stdout === undefined) return
  const expected = normalize(example.expected.stdout)
  if (actual !== expected) problem(skill, `${label}: output drifted.\n    expected: ${JSON.stringify(expected)}\n    actual:   ${JSON.stringify(actual)}`)
}

/**
 * Structural-only validation for a `"generated": true` catalog: no folder
 * scan, no 3-6 count rule, no `--write` regeneration — the catalog is built
 * by the skill's own generator script and this only checks its shape.
 */
function validateGeneratedCatalog(skillName, catalog) {
  const entries = Object.entries(catalog.examples)
  if (entries.length === 0) problem(skillName, 'generated catalog has no entries')
  for (const [label, entry] of entries) {
    for (const field of ['title', 'description', 'path']) {
      if (typeof entry[field] !== 'string' || entry[field].trim() === '') problem(skillName, `${label}: "${field}" is required`)
    }
    if (!Array.isArray(entry.tags) || entry.tags.length === 0) problem(skillName, `${label}: "tags" needs at least one tag`)
    if (!KINDS.has(entry.kind)) problem(skillName, `${label}: "kind" must be one of ${[...KINDS].join(', ')}`)
    if (typeof entry.path === 'string') {
      const resolved = path.resolve(REPO_ROOT, entry.path)
      if (!fs.existsSync(resolved)) problem(skillName, `${label}: path "${entry.path}" does not exist (resolved ${resolved})`)
    }
  }
}

function validateSkill(skill, { write, run }) {
  const skillDir = fs.existsSync(path.join(SKILLS_ROOT, skill)) ? path.join(SKILLS_ROOT, skill) : path.resolve(skill)
  const examplesDir = path.join(skillDir, 'examples')
  if (!fs.existsSync(examplesDir)) return problem(skill, 'has no examples/ folder')
  const skillName = path.basename(skillDir)
  const catalogFile = path.join(examplesDir, 'catalog.json')
  if (fs.existsSync(catalogFile)) {
    let existing
    try {
      existing = JSON.parse(fs.readFileSync(catalogFile, 'utf8'))
    } catch (error) {
      return problem(skillName, `catalog.json is not valid JSON: ${error.message}`)
    }
    if (existing.generated === true) return validateGeneratedCatalog(skillName, existing)
  }
  const generated = { version: '1.0', skill: skillName, examples: {} }
  for (const label of listExampleDirs(examplesDir)) {
    const example = readExample(skillName, path.join(examplesDir, label), label)
    if (example === undefined) continue
    generated.examples[label] = {
      title: example.title,
      description: example.description,
      tags: example.tags,
      kind: example.kind,
      ...(example.keywords === undefined ? {} : { keywords: example.keywords }),
      path: label,
    }
    if (run) runExample(skillName, skillDir, label, example)
  }
  const count = Object.keys(generated.examples).length
  if (count < 3 || count > 6) problem(skillName, `${count} examples (expected 3-6)`)
  const text = `${JSON.stringify(generated, null, 2)}\n`
  if (write) {
    fs.writeFileSync(catalogFile, text)
  } else if (!fs.existsSync(catalogFile) || fs.readFileSync(catalogFile, 'utf8').replace(/\r\n/g, '\n') !== text) {
    problem(skillName, 'catalog.json is out of sync with the example folders (run with --write)')
  }
}

function usesSharedSchema(skillDir) {
  const catalog = path.join(skillDir, 'examples', 'catalog.json')
  if (!fs.existsSync(catalog)) return fs.existsSync(path.join(skillDir, 'examples')) && listExampleDirs(path.join(skillDir, 'examples')).length > 0
  try {
    return typeof JSON.parse(fs.readFileSync(catalog, 'utf8')).examples === 'object'
  } catch {
    return true
  }
}

function main() {
  const args = process.argv.slice(2)
  const flags = { write: args.includes('--write'), run: args.includes('--run') }
  let skills = args.filter(arg => !arg.startsWith('--'))
  if (skills.length === 0) {
    skills = fs.readdirSync(SKILLS_ROOT, { withFileTypes: true })
      .filter(entry => entry.isDirectory() && usesSharedSchema(path.join(SKILLS_ROOT, entry.name)))
      .map(entry => entry.name)
  }
  for (const skill of skills) validateSkill(skill, flags)
  if (problems.length > 0) {
    process.stderr.write(`${problems.join('\n')}\n`)
    process.exit(1)
  }
  process.stdout.write(`OK: ${skills.length} skill(s) validated${flags.run ? ' (commands re-run)' : ''}.\n`)
}

main()

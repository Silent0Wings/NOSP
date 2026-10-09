#!/usr/bin/env node
/**
 * Shared example lookup for any skill that ships `examples/catalog.json`.
 *
 *   node lookup-example.cjs <skill> search "<query>" [--limit N] [--json]
 *   node lookup-example.cjs <skill> get <label> [--json]
 *
 * <skill> is a skill directory name under the skills root (the parent of this
 * skill) or a path to a skill directory. `search` prints at most 5 one-line
 * hits (label, title, tags, description); `get` prints the example.json plus
 * the absolute paths of its files, so the agent reads only what it adapts.
 *
 * Exit codes: 0 hit, 1 no match (nearest labels suggested), 2 usage or catalog error.
 */

'use strict'

const fs = require('node:fs')
const path = require('node:path')

const SKILLS_ROOT = path.resolve(__dirname, '..', '..')
const REPO_ROOT = path.resolve(SKILLS_ROOT, '..', '..')
const DEFAULT_LIMIT = 5

function fail(message, code = 2) {
  process.stderr.write(`${message}\n`)
  process.exit(code)
}

function resolveSkillDir(skill) {
  const direct = path.resolve(skill)
  if (fs.existsSync(path.join(direct, 'examples', 'catalog.json'))) return direct
  const named = path.join(SKILLS_ROOT, skill)
  if (fs.existsSync(path.join(named, 'examples', 'catalog.json'))) return named
  return fail(`No examples/catalog.json for skill "${skill}" (looked in ${direct} and ${named}).`)
}

function loadCatalog(skillDir) {
  const file = path.join(skillDir, 'examples', 'catalog.json')
  let catalog
  try {
    catalog = JSON.parse(fs.readFileSync(file, 'utf8'))
  } catch (error) {
    return fail(`Cannot read ${file}: ${error.message}`)
  }
  if (typeof catalog.examples !== 'object' || catalog.examples === null) {
    return fail(`${file} is not in the shared schema (no "examples" map). See skill-examples/schema.md.`)
  }
  return catalog
}

function tokens(text) {
  return String(text).toLowerCase().split(/[^a-z0-9+#.]+/).filter(token => token.length > 1)
}

function score(entry, label, queryTokens) {
  const fields = [
    [label, 6],
    [entry.title, 5],
    [(entry.tags ?? []).join(' '), 4],
    [entry.description, 2],
    [(entry.keywords ?? []).join(' '), 3],
  ]
  let total = 0
  for (const token of queryTokens) {
    for (const [text, weight] of fields) {
      if (String(text ?? '').toLowerCase().includes(token)) total += weight
    }
  }
  return total
}

function oneLine(label, entry) {
  const tags = (entry.tags ?? []).length > 0 ? ` [${entry.tags.join(', ')}]` : ''
  const description = String(entry.description ?? '').replace(/\s+/g, ' ')
  const short = description.length > 110 ? `${description.slice(0, 107)}...` : description
  return `${label} - ${entry.title}${tags}: ${short}`
}

function parseArgs(argv) {
  const positional = []
  const flags = { limit: DEFAULT_LIMIT, json: false }
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i]
    if (arg === '--json') flags.json = true
    else if (arg === '--limit') flags.limit = Math.max(1, Number.parseInt(argv[++i], 10) || DEFAULT_LIMIT)
    else positional.push(arg)
  }
  return { positional, flags }
}

function main() {
  const { positional, flags } = parseArgs(process.argv.slice(2))
  const [skill, command, ...rest] = positional
  if (skill === undefined || command === undefined) {
    return fail('Usage: lookup-example.cjs <skill> search "<query>" [--limit N] [--json] | get <label> [--json]')
  }
  const skillDir = resolveSkillDir(skill)
  const catalog = loadCatalog(skillDir)
  const labels = Object.keys(catalog.examples)

  if (command === 'search') {
    const queryTokens = tokens(rest.join(' '))
    if (queryTokens.length === 0) return fail('search needs a query.')
    const hits = labels
      .map(label => ({ label, entry: catalog.examples[label], score: score(catalog.examples[label], label, queryTokens) }))
      .filter(hit => hit.score > 0)
      .sort((a, b) => b.score - a.score || a.label.localeCompare(b.label))
      .slice(0, Math.min(flags.limit, DEFAULT_LIMIT))
    if (hits.length === 0) {
      process.stdout.write(`No example matches "${rest.join(' ')}". Available: ${labels.join(', ')}\n`)
      process.exit(1)
    }
    process.stdout.write(flags.json
      ? `${JSON.stringify(hits.map(hit => ({ label: hit.label, ...hit.entry })), null, 2)}\n`
      : `${hits.map(hit => oneLine(hit.label, hit.entry)).join('\n')}\n`)
    return
  }

  if (command === 'get') {
    const label = rest[0]
    if (label === undefined) return fail('get needs a label.')
    const entry = catalog.examples[label]
    if (entry === undefined) {
      const near = labels.filter(candidate => candidate.includes(label) || label.includes(candidate))
      process.stdout.write(`No example "${label}". ${near.length > 0 ? `Did you mean: ${near.join(', ')}?` : `Available: ${labels.join(', ')}`}\n`)
      process.exit(1)
    }
    if (catalog.generated === true) {
      // A generated, path-only catalog has no per-label example.json folder —
      // the entry itself (title/description/tags/kind/path) is the whole record.
      const resolved = path.resolve(REPO_ROOT, entry.path)
      process.stdout.write(`${JSON.stringify(entry, null, 2)}\n`)
      process.stdout.write(`\nFile:\n  ${resolved}\n`)
      return
    }
    const dir = path.join(skillDir, 'examples', entry.path ?? label)
    const exampleFile = path.join(dir, 'example.json')
    let example
    try {
      example = JSON.parse(fs.readFileSync(exampleFile, 'utf8'))
    } catch (error) {
      return fail(`Cannot read ${exampleFile}: ${error.message}`)
    }
    const files = (example.files ?? []).map(file => path.join(dir, file))
    if (flags.json) {
      process.stdout.write(`${JSON.stringify({ ...example, dir, filePaths: files }, null, 2)}\n`)
    } else {
      process.stdout.write(`${JSON.stringify(example, null, 2)}\n`)
      if (files.length > 0) process.stdout.write(`\nFiles:\n${files.map(file => `  ${file}`).join('\n')}\n`)
    }
    return
  }

  return fail(`Unknown command "${command}" (expected search or get).`)
}

main()

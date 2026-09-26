/**
 * Missing Todo Reference Checker & Report Generator for NOSP
 *
 * Scans all `todo*.md` files in `.ignore/todo` for references to `.md` files
 * and reports any references pointing to files that do not exist on disk.
 *
 * Usage:
 *   node .ignore/scripts/check-orphan-references.js [--json] [--verbose] [--output <file>]
 */

import { existsSync, readdirSync, readFileSync, writeFileSync } from 'node:fs'
import { basename, join, relative, resolve } from 'node:path'

const ROOT = resolve(process.cwd())
const TODO_DIR = join(ROOT, '.ignore', 'todo')
const IMPL_DIR = join(ROOT, '.ignore', 'implementation')

/** Recursively collect all `.md` files in the repository for fast index matching */
function buildMdFileIndex(dir) {
  const index = new Map()

  function scan(currentDir) {
    if (!existsSync(currentDir)) return
    const entries = readdirSync(currentDir, { withFileTypes: true })
    for (const entry of entries) {
      if (entry.name === 'node_modules' || entry.name === '.git' || entry.name === 'build' || entry.name === 'external') continue

      const fullPath = join(currentDir, entry.name)
      if (entry.isDirectory()) {
        scan(fullPath)
      } else if (entry.isFile() && (entry.name.endsWith('.md') || entry.name.endsWith('.MD'))) {
        const relPath = relative(ROOT, fullPath).replace(/\\/g, '/')
        index.set(relPath.toLowerCase(), relPath)
        index.set(entry.name.toLowerCase(), relPath)
      }
    }
  }

  scan(dir)
  return index
}

/** Recursively get all `todo*.md` files in `.ignore/todo` */
function getTodoFiles(dir) {
  if (!existsSync(dir)) return []
  return readdirSync(dir)
    .filter(name => name.startsWith('todo') && name.endsWith('.md'))
    .map(name => join(dir, name))
}

/** Extract all .md references from a single line of Markdown text */
function extractMdReferencesFromLine(lineText) {
  const refs = new Set()

  // 1. Backticked code blocks: `path/to/file.md` or `file name.md`
  const backtickRegex = /`([^`\r\n]+\.(?:md|MD)(?:#[^`\r\n]*)?)`\s*/gi
  let match
  while ((match = backtickRegex.exec(lineText)) !== null) {
    refs.add(match[1].trim())
  }

  // 2. Markdown links: [label](path/to/file.md) or [label](file:///...)
  const linkRegex = /\]\(([^)\r\n]+\.(?:md|MD)(?:#[^)\r\n]*)?|file:\/\/\/[^)\r\n]+)\)/gi
  while ((match = linkRegex.exec(lineText)) !== null) {
    refs.add(match[1].trim())
  }

  // 3. Plain relative paths or filenames ending in .md
  const plainRegex = /(?:file:\/\/\/[^\s)"]+|(?:[a-zA-Z0-9_\-\.\/]+\/)*[a-zA-Z0-9_\-\.]+\.(?:md|MD)(?:#[a-zA-Z0-9_\-]+)?)/gi
  while ((match = plainRegex.exec(lineText)) !== null) {
    const token = match[0].trim()

    if (token.startsWith('*') || token.startsWith('.zh') || token.startsWith('.skill')) continue

    let alreadyCovered = false
    for (const existing of refs) {
      if (existing.endsWith(token) && existing !== token) {
        alreadyCovered = true
        break
      }
    }

    if (!alreadyCovered) {
      refs.add(token)
    }
  }

  return Array.from(refs)
}

/** Clean extracted reference tokens */
function cleanReferenceToken(token) {
  let cleaned = token.trim()

  // Strip file:/// protocol
  if (cleaned.startsWith('file:///')) {
    cleaned = cleaned.replace(/^file:\/\/\//, '')
    if (/^\/[a-zA-Z]:/.test(cleaned)) {
      cleaned = cleaned.slice(1)
    }
  }

  // Decode URI encoding if present
  try {
    cleaned = decodeURIComponent(cleaned)
  } catch (e) {}

  // Strip anchor fragments (e.g. #31-orbit-camera-rig)
  if (cleaned.includes('#')) {
    cleaned = cleaned.split('#')[0]
  }

  // Trim trailing punctuation or markdown formatting characters
  cleaned = cleaned.replace(/^[`'"]+|[`'",;:)\s]+$/g, '')

  return cleaned
}

function checkOrphanReferences() {
  const args = process.argv.slice(2)
  const jsonMode = args.includes('--json')
  const verboseMode = args.includes('--verbose')
  const outputIdx = args.indexOf('--output')
  const outputFile = outputIdx !== -1 && args[outputIdx + 1] ? args[outputIdx + 1] : null

  if (!existsSync(TODO_DIR)) {
    console.error(`❌ Todo directory not found: ${TODO_DIR}`)
    process.exit(1)
  }

  const todoFiles = getTodoFiles(TODO_DIR)
  const mdIndex = buildMdFileIndex(ROOT)

  const missingReferences = []
  const validReferences = []

  for (const todoPath of todoFiles) {
    const todoRelPath = relative(ROOT, todoPath).replace(/\\/g, '/')
    const content = readFileSync(todoPath, 'utf8')
    const lines = content.split(/\r?\n/)

    lines.forEach((lineText, lineIdx) => {
      const extractedTokens = extractMdReferencesFromLine(lineText)

      for (const rawToken of extractedTokens) {
        const cleanedRef = cleanReferenceToken(rawToken)

        if (!cleanedRef || (!cleanedRef.endsWith('.md') && !cleanedRef.endsWith('.MD'))) continue

        const refBasename = basename(cleanedRef)

        // Ignore self-references or generic files
        if (refBasename.startsWith('todo') || refBasename === 'AGENTS.md' || refBasename === 'SKILL.md' || refBasename === 'README.md') {
          continue
        }

        const candidatePaths = []

        if (cleanedRef.startsWith('.ignore/') || cleanedRef.startsWith('.agents/') || cleanedRef.startsWith('docs/')) {
          candidatePaths.push(resolve(ROOT, cleanedRef))
        } else if (cleanedRef.startsWith('implementation/')) {
          candidatePaths.push(resolve(ROOT, '.ignore', cleanedRef))
        } else if (cleanedRef.includes('/') || cleanedRef.includes('\\')) {
          candidatePaths.push(resolve(ROOT, cleanedRef))
          candidatePaths.push(resolve(IMPL_DIR, cleanedRef))
          candidatePaths.push(resolve(TODO_DIR, cleanedRef))
        } else {
          // Bare filename
          candidatePaths.push(resolve(IMPL_DIR, refBasename))
          candidatePaths.push(resolve(TODO_DIR, refBasename))
          candidatePaths.push(resolve(ROOT, '.ignore', refBasename))
          candidatePaths.push(resolve(ROOT, refBasename))
        }

        let resolvedPath = candidatePaths.find(p => existsSync(p))

        if (!resolvedPath) {
          const indexHit = mdIndex.get(cleanedRef.toLowerCase()) || mdIndex.get(refBasename.toLowerCase())
          if (indexHit) {
            resolvedPath = resolve(ROOT, indexHit)
          }
        }

        const record = {
          todoFile: todoRelPath,
          line: lineIdx + 1,
          rawReference: rawToken,
          cleanedReference: cleanedRef,
          resolvedPath: resolvedPath ? relative(ROOT, resolvedPath).replace(/\\/g, '/') : null,
          lineContent: lineText.trim(),
        }

        if (resolvedPath && existsSync(resolvedPath)) {
          validReferences.push(record)
        } else {
          missingReferences.push(record)
        }
      }
    })
  }

  missingReferences.sort((a, b) => a.todoFile.localeCompare(b.todoFile) || a.line - b.line)
  validReferences.sort((a, b) => a.todoFile.localeCompare(b.todoFile) || a.line - b.line)

  const summary = {
    timestamp: new Date().toISOString(),
    totalTodoFilesScanned: todoFiles.length,
    totalMdReferencesFound: validReferences.length + missingReferences.length,
    validReferencesCount: validReferences.length,
    missingReferencesCount: missingReferences.length,
  }

  if (jsonMode) {
    const jsonOutput = JSON.stringify({ summary, missingReferences, validReferences: verboseMode ? validReferences : undefined }, null, 2)
    if (outputFile) {
      writeFileSync(resolve(ROOT, outputFile), jsonOutput, 'utf8')
      console.log(`✅ JSON report written to ${outputFile}`)
    } else {
      console.log(jsonOutput)
    }
    return
  }

  let lines = []
  lines.push('# Todo Backlog Missing Target References Report (NOSP)')
  lines.push('')
  lines.push(`- **Generated at**: ${summary.timestamp}`)
  lines.push(`- **Todo Backlog Files Scanned**: ${summary.totalTodoFilesScanned}`)
  lines.push(`- **Total Markdown File References Evaluated**: ${summary.totalMdReferencesFound}`)
  lines.push(`- **Valid Existing Target References**: ${summary.validReferencesCount}`)
  lines.push(`- **Missing / Broken Target References**: ${summary.missingReferencesCount}`)
  lines.push('')
  lines.push('---')
  lines.push('')
  lines.push('## ⚠️ Broken / Non-Existent Markdown References in Todo Backlog')
  lines.push('')

  if (missingReferences.length === 0) {
    lines.push('🎉 *No broken references found! All referenced markdown files exist on disk.*')
  } else {
    lines.push('| # | Backlog Location | Referenced Path | Line Snippet |')
    lines.push('|---|---|---|---|')
    missingReferences.forEach((item, idx) => {
      const snippetEscaped = item.lineContent.replace(/\|/g, '\\|').slice(0, 90)
      lines.push(`| ${idx + 1} | \`${item.todoFile}:${item.line}\` | \`${item.cleanedReference}\` | \`${snippetEscaped}\` |`)
    })
  }

  if (verboseMode && validReferences.length > 0) {
    lines.push('')
    lines.push('---')
    lines.push('')
    lines.push('## ✅ Verified Existing Markdown References')
    lines.push('')
    lines.push('| # | Backlog Location | Referenced Path | Resolved Path |')
    lines.push('|---|---|---|---|')
    validReferences.forEach((item, idx) => {
      lines.push(`| ${idx + 1} | \`${item.todoFile}:${item.line}\` | \`${item.cleanedReference}\` | \`${item.resolvedPath}\` |`)
    })
  }

  const reportContent = lines.join('\n')

  if (outputFile) {
    writeFileSync(resolve(ROOT, outputFile), reportContent, 'utf8')
    console.log(`✅ Report successfully written to ${outputFile}`)
  } else {
    console.log(reportContent)
  }
}

checkOrphanReferences()

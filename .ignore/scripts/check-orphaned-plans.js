/**
 * Orphaned Implementation Plans Report Generator for NOSP
 *
 * Scans all `.md` files inside `.ignore/implementation` (recursively)
 * and checks if they are referenced anywhere within `.ignore/todo/*.md` files.
 *
 * Usage:
 *   node .ignore/scripts/check-orphaned-plans.js [--json] [--verbose] [--output <file>]
 */

import { existsSync, readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs'
import { basename, join, relative, resolve } from 'node:path'

const ROOT = resolve(process.cwd())
const IMPL_DIR = join(ROOT, '.ignore', 'implementation')
const TODO_DIR = join(ROOT, '.ignore', 'todo')

/** Recursively collect all `.md` files in a directory */
function getMarkdownFiles(dir) {
  let files = []
  if (!existsSync(dir)) return files

  const entries = readdirSync(dir, { withFileTypes: true })
  for (const entry of entries) {
    const fullPath = join(dir, entry.name)
    if (entry.isDirectory()) {
      files = files.concat(getMarkdownFiles(fullPath))
    } else if (entry.isFile() && entry.name.endsWith('.md')) {
      files.push(fullPath)
    }
  }
  return files
}

/** Format file size in human-readable units */
function formatSize(bytes) {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

function generateReport() {
  const args = process.argv.slice(2)
  const jsonMode = args.includes('--json')
  const verboseMode = args.includes('--verbose')
  const outputIdx = args.indexOf('--output')
  const outputFile = outputIdx !== -1 && args[outputIdx + 1] ? args[outputIdx + 1] : null

  if (!existsSync(IMPL_DIR)) {
    console.error(`❌ Implementation directory not found: ${IMPL_DIR}`)
    process.exit(1)
  }

  if (!existsSync(TODO_DIR)) {
    console.error(`❌ Todo directory not found: ${TODO_DIR}`)
    process.exit(1)
  }

  const implFiles = getMarkdownFiles(IMPL_DIR)
  const todoFiles = getMarkdownFiles(TODO_DIR)

  // Load all todo files and their contents
  const todoData = todoFiles.map(filePath => {
    const relPath = relative(ROOT, filePath).replace(/\\/g, '/')
    const name = basename(filePath)
    const content = readFileSync(filePath, 'utf8')
    return { filePath, relPath, name, content }
  })

  const orphaned = []
  const mentioned = []

  for (const implFile of implFiles) {
    const relPathFromRoot = relative(ROOT, implFile).replace(/\\/g, '/')
    const relPathFromImpl = relative(IMPL_DIR, implFile).replace(/\\/g, '/')
    const relPathFromIgnore = relative(join(ROOT, '.ignore'), implFile).replace(/\\/g, '/')
    const fileBasename = basename(implFile)
    const fileStem = fileBasename.replace(/\.md$/, '')
    const stats = statSync(implFile)

    const matchingTodos = []

    for (const todo of todoData) {
      if (
        todo.content.includes(fileBasename) ||
        todo.content.includes(relPathFromImpl) ||
        todo.content.includes(relPathFromIgnore) ||
        todo.content.includes(relPathFromRoot)
      ) {
        matchingTodos.push(todo.name)
      }
    }

    const fileRecord = {
      path: relPathFromRoot,
      relPathFromImpl,
      basename: fileBasename,
      stem: fileStem,
      sizeBytes: stats.size,
      formattedSize: formatSize(stats.size),
      mentionedIn: matchingTodos,
    }

    if (matchingTodos.length > 0) {
      mentioned.push(fileRecord)
    } else {
      orphaned.push(fileRecord)
    }
  }

  orphaned.sort((a, b) => a.path.localeCompare(b.path))
  mentioned.sort((a, b) => a.path.localeCompare(b.path))

  const summary = {
    timestamp: new Date().toISOString(),
    totalImplementationFiles: implFiles.length,
    totalTodoFilesScanned: todoFiles.length,
    mentionedCount: mentioned.length,
    orphanedCount: orphaned.length,
    orphanPercentage: `${((orphaned.length / implFiles.length) * 100).toFixed(1)}%`,
  }

  if (jsonMode) {
    const jsonOutput = JSON.stringify({ summary, orphaned, mentioned: verboseMode ? mentioned : undefined }, null, 2)
    if (outputFile) {
      writeFileSync(resolve(ROOT, outputFile), jsonOutput, 'utf8')
      console.log(`✅ JSON report written to ${outputFile}`)
    } else {
      console.log(jsonOutput)
    }
    return
  }

  let lines = []
  lines.push('# Orphaned Implementation Plans Report (NOSP)')
  lines.push('')
  lines.push(`- **Generated at**: ${summary.timestamp}`)
  lines.push(`- **Total Implementation Plans Scanned**: ${summary.totalImplementationFiles}`)
  lines.push(`- **Todo Backlog Files Scanned**: ${summary.totalTodoFilesScanned}`)
  lines.push(`- **Mentioned Plans**: ${summary.mentionedCount}`)
  lines.push(`- **Orphaned Plans**: ${summary.orphanedCount} (${summary.orphanPercentage})`)
  lines.push('')
  lines.push('---')
  lines.push('')
  lines.push('## ⚠️ Orphaned Implementation Plans')
  lines.push('')

  if (orphaned.length === 0) {
    lines.push('🎉 *No orphaned implementation plans found! All plans are referenced in the todo backlog.*')
  } else {
    lines.push('| # | Implementation File Path | Size |')
    lines.push('|---|---|---|')
    orphaned.forEach((file, idx) => {
      lines.push(`| ${idx + 1} | \`${file.path}\` | ${file.formattedSize} |`)
    })
  }

  if (verboseMode && mentioned.length > 0) {
    lines.push('')
    lines.push('---')
    lines.push('')
    lines.push('## ✅ Mentioned Implementation Plans')
    lines.push('')
    lines.push('| # | Implementation File Path | Size | Referenced In |')
    lines.push('|---|---|---|---|')
    mentioned.forEach((file, idx) => {
      lines.push(`| ${idx + 1} | \`${file.path}\` | ${file.formattedSize} | ${file.mentionedIn.join(', ')} |`)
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

generateReport()

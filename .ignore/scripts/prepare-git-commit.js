/**
 * Helper script for NOSP repository to clean build residue,
 * verify staged files (ensure no accidental large binaries or DLLs),
 * normalize trailing whitespace/newlines, and execute clean git commits.
 *
 * Usage: node .ignore/scripts/prepare-git-commit.js [commit message]
 */

import { execSync } from 'node:child_process'
import { existsSync, readdirSync, readFileSync, statSync, unlinkSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'

const ROOT = resolve(process.cwd())

function run(cmd) {
  try {
    return execSync(cmd, { cwd: ROOT, encoding: 'utf8' }).trim()
  } catch (err) {
    return err.stdout?.toString?.() || ''
  }
}

/** Recursively find and remove stray build residue inside src/ or include/ or tools/ directories. */
function cleanBuildResidue(dir) {
  let count = 0
  if (!existsSync(dir)) return 0

  const entries = readdirSync(dir, { withFileTypes: true })

  for (const entry of entries) {
    const fullPath = join(dir, entry.name)
    if (entry.isDirectory()) {
      if (entry.name === '.venv' || entry.name === 'venv' || entry.name === 'node_modules') {
        continue
      }
      if (entry.name === '__pycache__' || entry.name === '.pytest_cache') {
        try {
          execSync(`rmdir /s /q "${fullPath}"`, { cwd: ROOT })
          count++
        } catch (e) {}
      } else {
        count += cleanBuildResidue(fullPath)
      }
    } else {
      const name = entry.name.toLowerCase()
      if (name.endsWith('.obj') || name.endsWith('.o') || name.endsWith('.pyc') || name.endsWith('.pdb') || name.endsWith('.ilk')) {
        unlinkSync(fullPath)
        count++
      }
    }
  }
  return count
}

/** Sanitize trailing whitespace and EOF newline for a staged file. */
function sanitizeFile(filePath) {
  const fullPath = join(ROOT, filePath)
  if (!existsSync(fullPath) || statSync(fullPath).isDirectory()) return false

  // Skip binary files and vendor libraries
  if (filePath.startsWith('external/') || filePath.endsWith('.pdf') || filePath.endsWith('.png') || filePath.endsWith('.onnx')) {
    return false
  }

  let content
  try {
    content = readFileSync(fullPath, 'utf8')
  } catch (e) {
    return false
  }

  if (content.includes('\0')) return false

  const lines = content.split(/\r?\n/)
  const cleanedLines = lines.map(line => line.trimEnd())
  while (cleanedLines.length > 0 && cleanedLines[cleanedLines.length - 1] === '') {
    cleanedLines.pop()
  }
  const newContent = cleanedLines.join('\n') + '\n'

  if (newContent !== content) {
    writeFileSync(fullPath, newContent, 'utf8')
    return true
  }
  return false
}

console.log('🧹 [git-prepare] Checking for stray build residue in src/, include/, and tools/...')
let cleanedCount = 0
for (const sub of ['src', 'include', 'tools']) {
  cleanedCount += cleanBuildResidue(join(ROOT, sub))
}
if (cleanedCount > 0) {
  console.log(`   Removed ${cleanedCount} build artifact(s).`)
} else {
  console.log('   No stray build artifacts found.')
}

console.log('🔍 [git-prepare] Inspecting staged files...')
const stagedFilesRaw = run('git diff --cached --name-only')
const stagedFiles = stagedFilesRaw ? stagedFilesRaw.split(/\r?\n/).filter(Boolean) : []

if (stagedFiles.length === 0) {
  console.log('ℹ️  No files currently staged.')
} else {
  console.log(`   ${stagedFiles.length} file(s) staged.`)
}

// Banned extensions check
const bannedExtensions = ['.exe', '.dll', '.lib', '.zip', '.tar.gz', '.7z']
const disallowed = stagedFiles.filter(f => bannedExtensions.some(ext => f.toLowerCase().endsWith(ext)))
if (disallowed.length > 0) {
  console.error('❌ BANNED BINARY FILES STAGED FOR COMMIT:')
  disallowed.forEach(f => console.error(`   - ${f}`))
  console.error('   Please unstage these using `git reset HEAD <file>` before committing.')
  process.exit(1)
}

let sanitizedCount = 0
for (const file of stagedFiles) {
  if (sanitizeFile(file)) {
    run(`git add "${file}"`)
    sanitizedCount++
  }
}

if (sanitizedCount > 0) {
  console.log(`✨ [git-prepare] Normalized whitespace & newlines for ${sanitizedCount} file(s).`)
} else if (stagedFiles.length > 0) {
  console.log('✨ [git-prepare] All staged files adhere to whitespace standards.')
}

// Perform commit if commit message provided as CLI argument
const commitMsg = process.argv.slice(2).join(' ')
if (commitMsg) {
  console.log(`🚀 [git-prepare] Running git commit with message: "${commitMsg}"`)
  try {
    const commitOutput = execSync(`git commit -m "${commitMsg}"`, { cwd: ROOT, encoding: 'utf8' })
    console.log(commitOutput)
  } catch (err) {
    console.error('❌ Commit failed:', err.stdout || err.message)
    process.exit(1)
  }
} else {
  console.log('✅ Staging area verified & clean. Ready to commit.')
}

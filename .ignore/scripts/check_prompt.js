/**
 * Inspect conversation transcripts from the Antigravity IDE brain logs.
 *
 * Usage:
 *   node .ignore/scripts/check_prompt.js [optional_path_to_transcript.jsonl]
 */

import { existsSync, readdirSync, createReadStream } from 'node:fs'
import { join } from 'node:path'
import readline from 'node:readline'

const DEFAULT_BRAIN_DIR = 'C:\\Users\\silent\\.gemini\\antigravity-ide\\brain'

function findLatestTranscript() {
  if (!existsSync(DEFAULT_BRAIN_DIR)) return null
  const dirs = readdirSync(DEFAULT_BRAIN_DIR, { withFileTypes: true })
    .filter(d => d.isDirectory())
    .map(d => join(DEFAULT_BRAIN_DIR, d.name, '.system_generated', 'logs', 'transcript_full.jsonl'))
    .filter(p => existsSync(p))

  if (dirs.length === 0) return null
  // Return the most recently modified transcript
  return dirs[dirs.length - 1]
}

const targetPath = process.argv[2] || findLatestTranscript()

if (!targetPath || !existsSync(targetPath)) {
  console.error('❌ No transcript found. Provide path explicitly: node .ignore/scripts/check_prompt.js <path>')
  process.exit(1)
}

console.log(`🔍 Inspecting transcript: ${targetPath}`)

const stream = createReadStream(targetPath)
const rl = readline.createInterface({ input: stream, crlfDelay: Infinity })

let lastUserInput = null
let totalLines = 0

rl.on('line', (line) => {
  totalLines++
  if (!line.trim()) return
  try {
    const data = JSON.parse(line)
    if (data.type === 'USER_INPUT') {
      lastUserInput = data.content
    }
  } catch (e) {}
})

rl.on('close', () => {
  console.log(`Total transcript lines: ${totalLines}`)
  if (lastUserInput) {
    console.log(`Last user input length: ${lastUserInput.length} characters`)
    console.log('Snippet (first 300 chars):')
    console.log(lastUserInput.slice(0, 300))
    console.log('...')
    console.log('Snippet (last 300 chars):')
    console.log(lastUserInput.slice(-300))
  } else {
    console.log('No user input records found.')
  }
})

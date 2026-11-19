import fs from 'node:fs'
import path from 'node:path'
const root = process.cwd()
const seen = new Set()
const problems = []
function walk(file){
  if(seen.has(file)) return
  seen.add(file)
  if(!fs.existsSync(file)){ problems.push('missing: '+file); return }
  const src = fs.readFileSync(file,'utf8')
  const re = /from\s*['"](\.[^'"]+)['"]/g
  let m
  while((m = re.exec(src))){
    walk(path.resolve(path.dirname(file), m[1]))
  }
  console.log('ok', path.relative(root, file))
}
walk(path.resolve('main.js'))
console.log('---')
const index = fs.readFileSync('index.html','utf8')
// index.html is self-contained: it must not load any external module or stylesheet
for(const [tag, attr] of [['link','href'],['script','src']]){
  const re = new RegExp('<' + tag + '[^>]*' + attr + '="([^"]+)"','g')
  let m
  while((m = re.exec(index))){
    problems.push('index.html loads external file: ' + m[1])
  }
}
// the per-mesh counted values inline in index.html must equal config/dataset.js
const rowRe = /key:\s*'([^']+)'[^}]*?counted:\s*([0-9.]+)/g
function rows(src){
  const out = new Map()
  let m
  while((m = rowRe.exec(src))) out.set(m[1], Number(m[2]))
  rowRe.lastIndex = 0
  return out
}
const want = rows(fs.readFileSync('config/dataset.js','utf8'))
const got = rows(index)
for(const [key, value] of want){
  if(!got.has(key)) problems.push('index.html lacks row ' + key)
  else if(got.get(key) !== value) problems.push('index.html ' + key + ' = ' + got.get(key) + ', config/dataset.js = ' + value)
}
console.log('dataset rows checked: ' + want.size)
// the 8 per-mesh modules must exist and export MESH; index.html must load them by dynamic import
const meshKeys = ['crytek_sponza', 'suzane_lvl_1', 'high_depth_complexity', 'curved_torus', 'dragon_res4', 'dragon_res3', 'ellipsoid_cluster', 'elongated_diagonal']
for (const key of meshKeys) {
  const mp = path.join('data', 'meshes', key + '.js')
  if (!fs.existsSync(mp)) { problems.push('missing mesh module: ' + mp); continue }
  const msrc = fs.readFileSync(mp, 'utf8')
  if (!msrc.includes("window.NOSP_MESHES['" + key + "'] =")) problems.push(mp + " does not register window.NOSP_MESHES['" + key + "']")
  if (!msrc.includes('"name":"' + key + '"')) problems.push(mp + ' name field is not ' + key)
  if (/^\s*export\s/m.test(msrc)) problems.push(mp + ' still uses export (must be a classic script for file://)')
}
if (!index.includes("tag.src = 'data/meshes/' + key + '.js'")) problems.push('index.html does not load the mesh scripts by a script tag')
if (/import\(/.test(index)) problems.push('index.html uses import() which file:// blocks')
// named imports must resolve to a named export of the target module
const importRe = /import\s*\{([^}]*)\}\s*from\s*['"](\.[^'"]+)['"]/g
for (const file of [...seen]) {
  const src = fs.readFileSync(file, 'utf8')
  let m
  while ((m = importRe.exec(src))) {
    const target = path.resolve(path.dirname(file), m[2])
    if (!fs.existsSync(target)) continue
    const tsrc = fs.readFileSync(target, 'utf8')
    for (const raw of m[1].split(',')) {
      const name = raw.trim().split(/\s+/)[0]
      if (!name) continue
      const declared = new RegExp('export\\s+(const|let|var|function|class|async\\s+function)\\s+' + name + '\\b').test(tsrc)
      const listed = new RegExp('export\\s*\\{[^}]*\\b' + name + '\\b[^}]*\\}').test(tsrc)
      if (!declared && !listed) problems.push(path.relative(root, file) + ' imports ' + name + ' which ' + path.relative(root, target) + ' does not export')
    }
  }
  importRe.lastIndex = 0
}
// the bunny view data inlined in index.html must equal data/bunny_views.js
const viewsFile = fs.readFileSync('data/bunny_views.js', 'utf8').replace(/export const/g, 'const').replace(/\r/g, '').trimEnd()
if (!index.replace(/\r/g, '').includes(viewsFile)) problems.push('index.html does not contain data/bunny_views.js verbatim')
console.log(problems.length ? 'PROBLEMS:\n'+problems.join('\n') : 'all imports resolve and index.html matches config/dataset.js')

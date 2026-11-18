import { CONFIG, palette } from '../config/constants.js'
import { loadBabylon, createEngine } from '../core/engine.js'
import { createScene } from '../core/scene.js'
import { startLoop } from '../core/loop.js'
import { initialTheme, applyTheme, storeTheme } from '../core/theme.js'
import { MESH } from '../world/data_groups.js'
import { VIEWS } from '../world/data_views.js'
import { buildGroups } from '../world/groups.js'
import { buildViewDots } from '../world/views.js'
import { buildTree } from '../world/tree.js'
import { classify, removedPerView, drawNumbers, groupInfo, CAT } from '../systems/state.js'
import { createPanel } from '../ui/panel.js'
import { createReadout, createStatusBar } from '../ui/readout.js'

function fail(message) {
  const box = document.getElementById('stage')
  const note = document.createElement('div')
  note.className = 'b3d-error'
  note.textContent = message
  box.appendChild(note)
}

async function main() {
  const canvas = document.getElementById('renderCanvas')
  const panelWrap = document.getElementById('panelHost')
  const stage = document.getElementById('stage')
  const statusHost = document.getElementById('statusHost')

  const source = await loadBabylon()
  console.info('[scene3d] Babylon.js loaded from ' + source)
  const { engine, kind } = await createEngine(canvas)

  let theme = initialTheme()
  applyTheme(theme)
  const scene = createScene(engine, canvas)
  scene.clearColor = BABYLON.Color4.FromHexString(palette(theme).clear + 'ff')
  const cam = scene.activeCamera
  const centre = new BABYLON.Vector3(MESH.rigCentre[0], MESH.rigCentre[1], MESH.rigCentre[2])

  const groups = buildGroups(scene)
  const dots = buildViewDots(scene)
  const tree = buildTree(scene)
  dots.setTheme(theme)
  tree.setTheme(theme)

  // The page opens on idea 136, seed 1337: the one network that the three ideas treat differently.
  const state = { idea: '136', seed: '1337', arm: 'net', view: 0, show: CONFIG.categories.map(() => true), picked: -1 }
  state.view = removedPerView(state.idea, state.seed).best

  let panel = null
  let readout = null
  const STATE_LABELS = [
    'sent to draw, marked visible',
    'sent to draw, not marked visible',
    'removed by the network',
    'removed though marked visible (hole)',
    'drawn (whole mesh)'
  ]

  function refresh() {
    const result = classify(state.idea, state.seed, state.arm, state.view)
    const net = state.arm === 'net' ? result : classify(state.idea, state.seed, 'net', state.view)
    const perView = removedPerView(state.idea, state.seed)
    groups.update(result.cat, state.show)
    dots.update(perView.counts, state.view)
    panel.update(state, result.counts)
    let picked = null
    if (state.picked >= 0) {
      picked = groupInfo(state.picked)
      picked.stateLabel = STATE_LABELS[result.cat[state.picked]]
    }
    readout.update({
      state,
      visible: net.counts[CAT.visKept] + net.counts[CAT.hole],
      removed: net.counts[CAT.removed] + net.counts[CAT.hole],
      holes: net.counts[CAT.hole],
      draw: drawNumbers(state.idea, state.seed, state.view),
      perView,
      picked
    })
  }

  function orbitTo(radius) {
    cam.setTarget(centre.clone())
    cam.alpha = CONFIG.camera.alpha
    cam.beta = CONFIG.camera.beta
    cam.radius = radius
  }

  function standAtView() {
    const p = VIEWS[state.view].pos
    cam.setTarget(centre.clone())
    cam.setPosition(new BABYLON.Vector3(p[0], p[1], p[2]))
  }

  function setTheme(name) {
    theme = name
    applyTheme(name)
    storeTheme(name)
    scene.clearColor = BABYLON.Color4.FromHexString(palette(name).clear + 'ff')
    dots.setTheme(name)
    tree.setTheme(name)
    panel.setTheme(name)
  }

  readout = createReadout(stage, {
    onClear: () => {
      state.picked = -1
      refresh()
    }
  })
  const status = createStatusBar(statusHost)
  status.setEngine(kind)

  panel = createPanel(
    panelWrap,
    {
      onIdea: (id) => {
        state.idea = id
        refresh()
      },
      onSeed: (seed) => {
        state.seed = seed
        refresh()
      },
      onArm: (arm) => {
        state.arm = arm
        refresh()
      },
      onView: (index) => {
        state.view = index
        refresh()
      },
      onMostRemoved: () => {
        state.view = removedPerView(state.idea, state.seed).best
        state.arm = 'net'
        refresh()
      },
      onStand: standAtView,
      onClose: () => orbitTo(CONFIG.camera.closeRadius),
      onOverview: () => orbitTo(CONFIG.camera.overviewRadius),
      onShow: (category, on) => {
        state.show[category] = on
        refresh()
      },
      onDepth: (d) => tree.setDepth(d),
      onTheme: () => setTheme(theme === 'dark' ? 'light' : 'dark')
    },
    tree.maxDepth
  )
  panel.setTheme(theme)
  refresh()

  // A click (no drag) on a camera sphere selects that recorded view; on a disc it opens the group inspector.
  scene.onPointerObservable.add((info) => {
    if (info.type !== BABYLON.PointerEventTypes.POINTERPICK) return
    const v = dots.viewOfPick(info.pickInfo)
    if (v >= 0) {
      state.view = v
      refresh()
      return
    }
    const g = groups.groupOfPick(info.pickInfo)
    if (g >= 0) {
      state.picked = g
      refresh()
    }
  })

  scene.onAfterRenderObservable.add(() => status.tick())

  const stopLoop = startLoop(engine, scene, canvas)
  console.info('[scene3d] ready with ' + groups.count + ' group discs and ' + VIEWS.length + ' recorded cameras')

  window.addEventListener('beforeunload', () => {
    stopLoop()
    panel.dispose()
    readout.dispose()
    status.dispose()
    scene.dispose()
    engine.dispose()
  })
}

main().catch((error) => {
  const detail = error && error.message ? error.message : String(error) + ' (no message)'
  console.error('[scene3d] failed to start: ' + detail)
  fail('3D scene failed to start: ' + detail)
})

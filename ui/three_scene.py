"""Interactive Three.js terrain-cost graph and delivery replay."""
import json
from html import escape

import streamlit.components.v1 as components
from team import STAMP
from ui.map_palette import COURIER_COLOR, RIVAL_COLOR, TERRAIN_COLORS


def show_delivery_scene(world, route, height=690, opponent_route=None, game_result=None, autoplay=False):
    """Plot terrain entry costs and replay the courier or rival trajectories."""
    game_mode = opponent_route is not None
    grid = world.grid.tolist()
    size = len(grid)
    if not size or any(len(row) != size for row in grid):
        raise ValueError("The 3D scene requires a non-empty square terrain grid.")

    def pack_cells(cells, name):
        packed = []
        for index, cell in enumerate(cells):
            if len(cell) != 2:
                raise ValueError(f"Invalid {name} grid position at step {index}: expected (row, column).")
            row, col = int(cell[0]), int(cell[1])
            if not (0 <= row < size and 0 <= col < size):
                raise ValueError(f"Invalid {name} grid position at step {index}: ({row}, {col}) is outside the map.")
            if grid[row][col] < 0:
                raise ValueError(f"Invalid {name} grid position at step {index}: ({row}, {col}) is a wall.")
            packed.append([row, col])
        return packed

    route_cells = pack_cells(route, "courier route")
    opponent_cells = pack_cells(opponent_route, "rival route") if game_mode else []
    if not route_cells or (game_mode and not opponent_cells):
        raise ValueError("Each replay agent needs at least one grid position.")
    if any(abs(row - old_row) + abs(col - old_col) > 1
           for (old_row, old_col), (row, col) in zip(opponent_cells, opponent_cells[1:])):
        raise ValueError("The rival replay must move between neighboring grid cells.")
    payload = {
        "grid": grid,
        "size": size,
        "terrainNames": list(world.inst["terrain_cost"]),
        "terrainCosts": world.inst["terrain_cost"],
        "start": pack_cells([world.start], "depot")[0],
        "stops": pack_cells(world.stops, "delivery stops"),
        "stations": pack_cells(world.stations, "charging stations"),
        "route": route_cells,
        "opponentRoute": opponent_cells,
        "gameMode": game_mode,
        "autoPlay": bool(autoplay),
        "gameResult": game_result or {},
        "terrainColors": [TERRAIN_COLORS[kind] for kind in range(4)],
        "wallColor": TERRAIN_COLORS[-1],
        "courierColor": COURIER_COLOR,
        "rivalColor": RIVAL_COLOR,
    }
    data = json.dumps(payload, separators=(",", ":")).replace("</", "<\\/")
    html = r'''<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{color-scheme:dark;--panel:#211713;--edge:#684b3c;--ink:#ffffff;--muted:#e2d3c7;--accent:#f8e6d6}
*{box-sizing:border-box}
html,body{margin:0;width:100%;height:100%;overflow:hidden;color:var(--ink);font:14px/1.35 system-ui,sans-serif}
body{display:grid;grid-template-rows:auto minmax(0,1fr) auto;background:var(--panel);border:1px solid var(--edge);border-radius:14px}
header{position:relative;z-index:3;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px 16px;padding:10px 14px;border-bottom:1px solid var(--edge)}
h1{font:400 clamp(18px,3vw,24px)/1.1 Georgia,serif;margin:0}
.header-tools,.buttons,.speed{display:flex;align-items:center;gap:8px}
.buttons{flex-wrap:wrap}
#run-state{color:var(--accent);font:700 11px ui-monospace,monospace;white-space:nowrap}
details{position:relative}
summary,button{border:1px solid var(--edge);border-radius:7px;background:#38251c;color:var(--ink);padding:7px 9px;font:650 12px/1.25 system-ui,sans-serif;cursor:pointer;white-space:nowrap}
summary:hover,button:hover,button.active{background:#593a2a}
summary:focus-visible,button:focus-visible,input:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
#play{background:var(--accent);border-color:var(--accent);color:#151515}
#play:hover{background:#edccb1}
#settings-panel,.legend-panel{position:absolute;z-index:3;width:max-content;max-width:calc(100vw - 24px);padding:12px;border:1px solid var(--edge);border-radius:9px;background:var(--panel);box-shadow:0 6px 18px #00000045}
#settings-panel{right:0;top:calc(100% + 8px);width:205px;display:grid;gap:9px}
.setting-row{display:flex;align-items:center;justify-content:space-between;gap:8px}
.setting-size{display:grid;grid-template-columns:1fr auto;gap:4px 8px}
.setting-size input{grid-column:1/-1;width:100%;margin:0}
input{accent-color:var(--accent)}
.viewport{position:relative;min-width:0;min-height:0;isolation:isolate}
#stage{position:absolute;inset:0}
canvas{display:block;width:100%;height:100%}
#legend{position:absolute;z-index:2;top:10px;left:10px}
.legend-panel{top:calc(100% + 6px);left:0;display:grid;grid-template-columns:repeat(2,max-content);gap:6px 12px;font-size:11px}
.legend-item[hidden]{display:none}
.legend-item{display:flex;align-items:center;gap:6px}
.swatch{width:11px;height:11px;border-radius:3px;background:var(--swatch)}
#cell-readout{position:absolute;z-index:2;top:10px;right:10px;margin:0;padding:6px 8px;border-radius:6px;background:#211713ed;color:var(--ink);font:11px ui-monospace,monospace;pointer-events:none}
#hint{position:absolute;right:10px;bottom:10px;margin:0;color:var(--ink);background:#211713e8;padding:5px 8px;border-radius:6px;font-size:11px;pointer-events:none}
#error,#finish{display:none;position:absolute;z-index:2;top:50%;left:50%;transform:translate(-50%,-50%);width:min(400px,calc(100% - 24px));padding:16px;background:var(--panel);border:1px solid var(--edge);border-radius:10px;text-align:center}
#finish-title{font:400 24px/1.15 Georgia,serif;color:var(--accent)}
#finish-detail,#error-text{margin:6px 0;color:var(--muted);overflow-wrap:anywhere}
#finish-stats{display:flex;justify-content:center;flex-wrap:wrap;gap:7px;margin-top:10px}
#finish-stats span{padding:4px 7px;border-radius:5px;background:#38251c}
footer{display:grid;gap:8px;padding:10px 14px 8px;border-top:1px solid var(--edge)}
.timeline,.playback{display:flex;align-items:center;justify-content:space-between;gap:6px 14px;flex-wrap:wrap}
#progress-wrap{position:relative;flex:1;min-width:55px;height:4px;border-radius:50px;background:#775442;overflow:hidden}
#progress{height:100%;width:0;background:var(--accent)}
#step,.coordinates{font:12px ui-monospace,monospace;color:var(--muted)}
.coordinates{display:flex;gap:5px 12px;flex-wrap:wrap}
#rival-coords{display:none;color:#ff9b9f}
.speed{color:var(--muted);font-size:12px}
#speed{width:75px;margin:0}
#team-credit{margin:0;color:var(--muted);font-size:11px}
@media(max-width:420px){
 header,footer{padding-left:9px;padding-right:9px}
 .legend-panel{grid-template-columns:1fr 1fr}
 #hint{display:none}
}
</style></head><body>
<header>
  <h1 id="scene-title">Terrain Cost Atlas</h1>
  <div class="header-tools">
    <span id="run-state">READY</span>
    <details>
      <summary>Display</summary>
      <div id="settings-panel">
        <label class="setting-row">Map labels<input id="show-tags" type="checkbox" checked></label>
        <label class="setting-size">Marker size <output id="size-value">125%</output><input id="visual-size" type="range" min="1" max="1.75" step="0.25" value="1.25"></label>
      </div>
    </details>
  </div>
</header>
<main class="viewport" aria-label="Interactive 3D delivery map">
  <div id="stage"></div>
  <details id="legend">
    <summary>Terrain key</summary>
    <div class="legend-panel">
      <span class="legend-item" data-terrain="0"><i class="swatch"></i>Road</span>
      <span class="legend-item" data-terrain="1"><i class="swatch"></i>Grass</span>
      <span class="legend-item" data-terrain="2"><i class="swatch"></i>Mud</span>
      <span class="legend-item" data-terrain="3"><i class="swatch"></i>Water</span>
      <span class="legend-item" id="wall-key"><i class="swatch"></i>Wall</span>
      <span class="legend-item" id="courier-key"><i class="swatch"></i>Courier route</span>
      <span class="legend-item" id="rival-key" hidden><i class="swatch"></i>Rival route</span>
    </div>
  </details>
  <p id="cell-readout" aria-live="off" hidden></p>
  <p id="hint">Height shows base entry cost · Drag to orbit</p>
  <div id="error" role="alert"><strong>3D scene could not start</strong><p id="error-text">Check that WebGL is enabled and the Three.js CDN is reachable.</p></div>
  <div id="finish" role="status" aria-live="polite"><div id="finish-title"></div><div id="finish-detail"></div><div id="finish-stats"></div></div>
</main>
<footer>
  <div class="timeline">
    <div class="coordinates"><span id="coords">Preparing…</span><span id="rival-coords"></span></div>
    <div id="progress-wrap" aria-hidden="true"><div id="progress"></div></div>
    <span id="step"></span>
  </div>
  <div class="playback">
    <div class="buttons">
      <button type="button" id="play">▶ Start route</button>
      <button type="button" id="reset">Reset</button>
      <button type="button" id="overview">Overview</button>
      <button type="button" id="follow" aria-pressed="false">Follow courier</button>
    </div>
    <label class="speed"><span id="speed-label">Moves / sec</span><input id="speed" type="range" min="0.5" max="5" step="0.25" value="2.5"></label>
  </div>
  <p id="team-credit">__TEAM_CREDIT__</p>
</footer>
<script type="importmap">{"imports":{"three":"https://cdn.jsdelivr.net/npm/three@0.180.0/build/three.module.js","three/addons/":"https://cdn.jsdelivr.net/npm/three@0.180.0/examples/jsm/"}}</script>
<script>
const DATA = __DATA__;
</script>
<script type="module">
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

if (DATA.gameMode) {
  document.querySelector('#scene-title').textContent = 'Terrain Cost Atlas · Rival match';
  document.querySelector('#rival-coords').style.display = 'inline';
  document.querySelector('#rival-key').hidden = false;
}

const stage = document.querySelector('#stage');
const scene = new THREE.Scene();
scene.background = new THREE.Color('#181312');
const renderer = new THREE.WebGLRenderer({antialias: true, powerPreference: 'high-performance'});
renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5));
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
stage.appendChild(renderer.domElement);

const N = DATA.size;
const spacing = 2;
const span = N * spacing;
const center = (N - 1) * spacing / 2;
const {terrainColors, wallColor, courierColor: routeColor, rivalColor} = DATA;
const costs = DATA.terrainNames.map(name => DATA.terrainCosts[name]);
const maxCost = Math.max(...costs);
const tileHeights = DATA.grid.map(row => row.map(kind =>
  kind < 0 ? 3.4 : .25 + 4.4 * costs[kind] / maxCost
));
const railY = 5.75;

document.querySelectorAll('[data-terrain]').forEach(item => {
  const kind = Number(item.dataset.terrain);
  item.style.setProperty('--swatch', terrainColors[kind]);
  item.append(` · ${costs[kind]}`);
});
document.querySelector('#wall-key').style.setProperty('--swatch', wallColor);
document.querySelector('#courier-key').style.setProperty('--swatch', routeColor);
document.querySelector('#rival-key').style.setProperty('--swatch', rivalColor);

const camera = new THREE.PerspectiveCamera(45, 1, .1, 1000);
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.dampingFactor = .09;
controls.minDistance = 7;
controls.maxDistance = 440;
controls.minPolarAngle = .05;
controls.maxPolarAngle = 1.48;
scene.add(new THREE.HemisphereLight('#fff4e9', '#614f47', 2.2));

const keyLight = new THREE.DirectionalLight('#ffffff', 2.1);
keyLight.position.set(-24, 45, 30);
scene.add(keyLight);

const board = new THREE.Mesh(
  new THREE.BoxGeometry(span + 1, .65, span + 1),
  new THREE.MeshStandardMaterial({color: '#4c3529', roughness: .86})
);
board.position.set(center, -.36, center);
scene.add(board);

const terrainSpecs = [
  { // 0: Road — wide flat asphalt slab
    geometry: new THREE.BoxGeometry(1.88, 1, 1.88),
    material: new THREE.MeshStandardMaterial({color: terrainColors[0], roughness: .92, metalness: .05}),
    rotY: 0,
  },
  { // 1: Grass — hexagonal turf prism
    geometry: new THREE.CylinderGeometry(.86, .94, 1, 6),
    material: new THREE.MeshStandardMaterial({color: terrainColors[1], roughness: .75, metalness: .02}),
    rotY: Math.PI / 6,
  },
  { // 2: Mud — tapered rough pyramid/mound
    geometry: new THREE.CylinderGeometry(.52, .96, 1, 4),
    material: new THREE.MeshStandardMaterial({color: terrainColors[2], roughness: .96, metalness: .0}),
    rotY: Math.PI / 4,
  },
  { // 3: Water — glossy smooth cylinder
    geometry: new THREE.CylinderGeometry(.82, .82, 1, 16),
    material: new THREE.MeshStandardMaterial({
      color: terrainColors[3], roughness: .14, metalness: .3, emissive: new THREE.Color('#0a3d62'), emissiveIntensity: .35
    }),
    rotY: 0,
  },
  { // 4: Wall — tall metallic-slate octagonal barrier
    geometry: new THREE.CylinderGeometry(.56, .78, 1, 8),
    material: new THREE.MeshStandardMaterial({
      color: '#4a4e59', roughness: .38, metalness: .55, emissive: new THREE.Color('#1c1418'), emissiveIntensity: .25
    }),
    rotY: Math.PI / 8,
  },
];

const buckets = terrainSpecs.map(() => []);
for (let row = 0; row < N; row++) {
  for (let col = 0; col < N; col++) {
    const kind = DATA.grid[row][col];
    buckets[kind < 0 ? 4 : kind].push([row, col]);
  }
}

const tile = new THREE.Object3D();
const terrainMeshes = [];
terrainSpecs.forEach((spec, bucketIdx) => {
  const cells = buckets[bucketIdx];
  if (!cells.length) return;
  const mesh = new THREE.InstancedMesh(spec.geometry, spec.material, cells.length);
  mesh.userData.cells = cells;
  cells.forEach(([row, col], idx) => {
    const height = tileHeights[row][col];
    tile.position.set(col * spacing, height / 2, row * spacing);
    tile.rotation.set(0, spec.rotY, 0);
    tile.scale.set(1, height, 1);
    tile.updateMatrix();
    mesh.setMatrixAt(idx, tile.matrix);
  });
  mesh.instanceMatrix.needsUpdate = true;
  scene.add(mesh);
  terrainMeshes.push(mesh);
});

const readout = document.querySelector('#cell-readout');
const ray = new THREE.Raycaster();
const pointer = new THREE.Vector2();
let pendingPointer = null;
let raycastRaf = 0;
function runRaycast() {
  raycastRaf = 0;
  if (!pendingPointer) return;
  const bounds = renderer.domElement.getBoundingClientRect();
  if (!bounds.width || !bounds.height) return;
  pointer.set((pendingPointer.x - bounds.left) / bounds.width * 2 - 1,
    1 - (pendingPointer.y - bounds.top) / bounds.height * 2);
  ray.setFromCamera(pointer, camera);
  const hit = ray.intersectObjects(terrainMeshes, false)[0];
  readout.hidden = !hit;
  if (!hit) return;
  const [row, col] = hit.object.userData.cells[hit.instanceId];
  const kind = DATA.grid[row][col];
  const terrain = kind < 0 ? 'Wall' : `${kind === 3 ? 'Water' : DATA.terrainNames[kind]} · cost ${costs[kind]}`;
  readout.textContent = `(${row}, ${col}) · ${terrain}`;
}
renderer.domElement.addEventListener('pointermove', event => {
  pendingPointer = {x: event.clientX, y: event.clientY};
  if (!raycastRaf) raycastRaf = requestAnimationFrame(runRaycast);
});
renderer.domElement.addEventListener('pointerleave', () => {
  pendingPointer = null;
  readout.hidden = true;
});

function labelSprite(text, color) {
  const canvas = document.createElement('canvas');
  canvas.width = 256;
  canvas.height = 64;
  const context = canvas.getContext('2d');
  context.fillStyle = '#181312';
  context.beginPath();
  context.roundRect(4, 4, 248, 56, 12);
  context.fill();
  context.font = '700 30px system-ui';
  context.fillStyle = color;
  context.textAlign = 'center';
  context.textBaseline = 'middle';
  context.fillText(text, 128, 32);

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  const label = new THREE.Sprite(new THREE.SpriteMaterial({map: texture, transparent: true, depthTest: false}));
  label.scale.set(3.6, .9, 1);
  label.renderOrder = 2;
  return label;
}

const labels = [];
const markers = [];
function addPin([row, col], text, color, geometry) {
  const pin = new THREE.Group();
  pin.position.set(col * spacing, railY, row * spacing);
  const material = new THREE.MeshBasicMaterial({color});
  const head = new THREE.Mesh(geometry, material);
  head.position.y = .6;
  const tag = labelSprite(text, color);
  tag.position.y = 1.65;
  pin.add(head, tag);
  scene.add(pin);
  labels.push(tag);
  markers.push(pin);

  const bottom = tileHeights[row][col];
  const stem = new THREE.Mesh(
    new THREE.CylinderGeometry(.045, .045, railY - bottom + .6, 6), material
  );
  stem.position.set(pin.position.x, (bottom + railY + .6) / 2, pin.position.z);
  scene.add(stem);
}

addPin(DATA.start, 'DEPOT', '#e4c4a9', new THREE.BoxGeometry(.64, .42, .64));
DATA.stops.forEach((cell, index) => {
  addPin(cell, `STOP ${index + 1}`, '#f8e6d6', new THREE.OctahedronGeometry(.46));
});
DATA.stations.forEach((cell, index) => {
  addPin(cell, `CHARGE ${index + 1}`, '#edccb1', new THREE.SphereGeometry(.35, 12, 8));
});

function railPoint([row, col]) {
  return new THREE.Vector3(col * spacing, railY, row * spacing);
}

const surfaceClearance = .09;
function surfacePoint([row, col]) {
  return new THREE.Vector3(col * spacing, tileHeights[row][col] + surfaceClearance, row * spacing);
}

const courierPath = DATA.route.map(DATA.gameMode ? surfacePoint : railPoint);
const rivalPath = DATA.opponentRoute.map(surfacePoint);
function drawRoute(points) {
  if (points.length < 2) return;
  const segments = [];
  const up = new THREE.Vector3(0, 1, 0);
  const delta = new THREE.Vector3();
  for (let i = 1; i < points.length; i++) {
    delta.subVectors(points[i], points[i - 1]);
    const length = delta.length();
    if (length > 0) segments.push([points[i - 1], points[i], length]);
  }
  if (!segments.length) return;
  const geometry = new THREE.CylinderGeometry(.095, .095, 1, 8);
  const material = new THREE.MeshBasicMaterial({color: routeColor});
  const mesh = new THREE.InstancedMesh(geometry, material, segments.length);
  const dummy = new THREE.Object3D();
  segments.forEach(([start, end, length], idx) => {
    delta.subVectors(end, start).normalize();
    dummy.position.copy(start).lerp(end, .5);
    dummy.scale.set(1, length + .04, 1);
    dummy.quaternion.setFromUnitVectors(up, delta);
    dummy.updateMatrix();
    mesh.setMatrixAt(idx, dummy.matrix);
  });
  mesh.instanceMatrix.needsUpdate = true;
  scene.add(mesh);
}

if (!DATA.gameMode) drawRoute(courierPath);
function makeTrail(points, color) {
  const geometry = new THREE.BufferGeometry().setFromPoints(points);
  geometry.setDrawRange(0, 0);
  const line = new THREE.Line(geometry, new THREE.LineBasicMaterial({color}));
  line.frustumCulled = false;
  scene.add(line);
  return geometry;
}
const agentTrail = DATA.gameMode ? makeTrail(courierPath, routeColor) : null;
const rivalTrail = DATA.gameMode ? makeTrail(rivalPath, rivalColor) : null;

function makeBeacon(color, geometry) {
  const group = new THREE.Group();
  const material = new THREE.MeshBasicMaterial({color});
  const ring = new THREE.Mesh(new THREE.TorusGeometry(.55, .06, 10, 28), material);
  ring.rotation.x = -Math.PI / 2;
  const gem = new THREE.Mesh(geometry, material);
  gem.position.y = .7;
  group.add(ring, gem);
  scene.add(group);
  markers.push(group);
  return {group, gem};
}

const courier = makeBeacon(routeColor, new THREE.OctahedronGeometry(.5));
const rival = DATA.gameMode ? makeBeacon(rivalColor, new THREE.IcosahedronGeometry(.46)) : null;
const nRoute = courierPath.length - 1;
let routeProgress = 0;
let playing = DATA.autoPlay;
let last = null;
let pace = DATA.gameMode ? 6 : 2.5;
let follow = DATA.autoPlay;
let previousFollowPoint = null;
const playBtn = document.querySelector('#play');
const progressEl = document.querySelector('#progress');
const stepEl = document.querySelector('#step');
const coordsEl = document.querySelector('#coords');
const rivalCoordsEl = document.querySelector('#rival-coords');
const stateEl = document.querySelector('#run-state');
const followBtn = document.querySelector('#follow');
const speedInput = document.querySelector('#speed');
const finish = document.querySelector('#finish');

if (DATA.gameMode) {
  speedInput.min = '1';
  speedInput.max = '30';
  speedInput.step = '1';
  speedInput.value = '6';
  document.querySelector('#speed-label').textContent = 'Replay steps / sec';
}
if (playing) {
  playBtn.textContent = DATA.gameMode ? '❚❚ Pause match' : '❚❚ Pause route';
  stateEl.textContent = DATA.gameMode ? 'LIVE' : 'IN TRANSIT';
}

function updateFollow() {
  followBtn.classList.toggle('active', follow);
  followBtn.setAttribute('aria-pressed', String(follow));
  followBtn.textContent = follow
    ? (rival ? 'Following both' : 'Following courier')
    : (rival ? 'Follow both' : 'Follow courier');
}

const overviewTarget = new THREE.Vector3(center, 1.4, center);
const overviewDirection = new THREE.Vector3(.82, 1.08, .96).normalize();
const followDirection = new THREE.Vector3(.72, .88, .92).normalize();
function overview() {
  follow = false;
  previousFollowPoint = null;
  updateFollow();
  const distance = Math.max(20, span * 1.45 / Math.min(1, camera.aspect));
  controls.target.copy(overviewTarget);
  camera.position.copy(overviewTarget).addScaledVector(overviewDirection, Math.min(distance, 415));
  controls.update();
}

const followPoint = new THREE.Vector3();
const cameraOffset = new THREE.Vector3();
const followDelta = new THREE.Vector3();
function getFollowPoint() {
  followPoint.copy(courier.group.position);
  if (rival) followPoint.lerp(rival.group.position, .5);
  return followPoint;
}

function followDistance() {
  if (!rival) return 32;
  const verticalHalfFov = THREE.MathUtils.degToRad(camera.getEffectiveFOV() / 2);
  const horizontalHalfFov = Math.atan(Math.tan(verticalHalfFov) * camera.aspect);
  const halfSeparation = courier.group.position.distanceTo(rival.group.position) / 2;
  const radius = halfSeparation + 4;
  return Math.max(28, radius / Math.sin(Math.min(verticalHalfFov, horizontalHalfFov)));
}

function focusCourier() {
  const target = getFollowPoint();
  const distance = followDistance();
  controls.target.copy(target);
  camera.position.copy(target).addScaledVector(followDirection, distance);
  controls.update();
  previousFollowPoint = target.clone();
}

document.querySelector('#overview').addEventListener('click', overview);
document.querySelector('#show-tags').addEventListener('change', event => {
  labels.forEach(label => { label.visible = event.target.checked; });
});
const scaleInput = document.querySelector('#visual-size');
function setMarkerSize() {
  const scale = Number(scaleInput.value);
  document.querySelector('#size-value').textContent = `${Math.round(scale * 100)}%`;
  markers.forEach(marker => marker.scale.setScalar(scale));
}
scaleInput.addEventListener('input', setMarkerSize);
setMarkerSize();
speedInput.addEventListener('input', event => { pace = Number(event.target.value); });

function updateAgent(beacon, points, trail, snapToTile = false) {
  const progress = Math.min(routeProgress, points.length - 1);
  const index = Math.floor(progress);
  const next = Math.min(index + 1, points.length - 1);
  const position = beacon.group.position.copy(points[index]);
  if (!snapToTile) {
    position.lerp(points[next], progress - index);
    if (DATA.gameMode) {
      const row = Math.round(position.z / spacing);
      const col = Math.round(position.x / spacing);
      position.y = tileHeights[row][col] + surfaceClearance;
    }
  }
  beacon.gem.rotation.y = routeProgress * .34;
  if (trail) {
    const start = Math.max(0, index - 28);
    const attr = trail.getAttribute('position');
    const current = points[index];
    attr.setXYZ(index, current.x, current.y, current.z);
    if (!snapToTile) attr.setXYZ(next, position.x, position.y, position.z);
    attr.needsUpdate = true;
    trail.setDrawRange(start, (snapToTile ? index : next) - start + 1);
  }
}

function locationText(beacon) {
  const {x, z} = beacon.group.position;
  return `Row ${Math.round(z / spacing)} · Col ${Math.round(x / spacing)}`;
}

let lastCoordsText = '';
let lastRivalText = '';
let lastStepText = '';
let lastProgressPct = -1;

function updateCourier() {
  updateAgent(courier, courierPath, agentTrail);
  const coordsText = `Courier · ${locationText(courier)}`;
  if (coordsText !== lastCoordsText) {
    lastCoordsText = coordsText;
    coordsEl.textContent = coordsText;
  }
  if (rival) {
    updateAgent(rival, rivalPath, rivalTrail, true);
    const rivalText = `Rival · ${locationText(rival)}`;
    if (rivalText !== lastRivalText) {
      lastRivalText = rivalText;
      rivalCoordsEl.textContent = rivalText;
    }
  }
  const stepText = `${rival ? 'Step' : 'Move'} ${Math.floor(routeProgress)} / ${nRoute}`;
  if (stepText !== lastStepText) {
    lastStepText = stepText;
    stepEl.textContent = stepText;
  }
  const progressPct = Math.round((nRoute ? routeProgress / nRoute * 100 : 100) * 10) / 10;
  if (progressPct !== lastProgressPct) {
    lastProgressPct = progressPct;
    progressEl.style.width = `${progressPct}%`;
  }
}

function showFinalResult() {
  const result = DATA.gameResult;
  const outcome = result.outcome ?? 'Match ended';
  const titles = {
    Won: 'Delivery successful',
    Intercepted: 'Courier intercepted',
    'Turn limit': 'Turn limit reached',
    'Node limit': 'Search budget reached',
  };
  const details = {
    Won: 'The courier delivered every parcel.',
    Intercepted: 'The rival caught the courier.',
    'Turn limit': 'The match reached its turn limit before either side won.',
    'Node limit': 'The search ran out of nodes before it could choose the next move.',
  };
  document.querySelector('#finish-title').textContent = titles[outcome] ?? outcome;
  document.querySelector('#finish-detail').textContent = details[outcome] ?? '';
  const stats = [`${result.turns ?? nRoute} turns`, `${result.cost ?? 0} travel cost`, `${result.slips ?? 0} slips`];
  document.querySelector('#finish-stats').replaceChildren(...stats.map(value => {
    const item = document.createElement('span');
    item.textContent = value;
    return item;
  }));
  finish.style.display = 'block';
  stateEl.textContent = outcome.toUpperCase();
  playBtn.textContent = '↻ Replay match';
}
playBtn.addEventListener('click', () => {
  if (routeProgress >= nRoute) {
    routeProgress = 0;
    finish.style.display = 'none';
  }
  playing = !playing;
  playBtn.textContent = playing ? '❚❚ Pause replay' : '▶ Resume replay';
  stateEl.textContent = playing ? (rival ? 'LIVE' : 'IN TRANSIT') : 'PAUSED';
});
followBtn.addEventListener('click', () => {
  follow = !follow;
  updateFollow();
  if (follow) focusCourier();
  else previousFollowPoint = null;
});
document.querySelector('#reset').addEventListener('click', () => {
  playing = false;
  routeProgress = 0;
  finish.style.display = 'none';
  playBtn.textContent = rival ? '▶ Replay match' : '▶ Start route';
  stateEl.textContent = 'READY';
  updateCourier();
  if (follow) focusCourier();
});

function resize() {
  const width = stage.clientWidth;
  const height = stage.clientHeight;
  if (!width || !height) return;
  renderer.setSize(width, height, false);
  camera.aspect = width / height;
  camera.updateProjectionMatrix();
}

new ResizeObserver(resize).observe(stage);
resize();
updateCourier();
if (follow) {
  updateFollow();
  focusCourier();
} else {
  overview();
}
renderer.setAnimationLoop(() => {
  const now = performance.now();
  const dt = last === null ? 0 : Math.min((now - last) / 1000, .05);
  last = now;
  if (playing) {
    routeProgress = Math.min(nRoute, routeProgress + dt * pace);
    if (routeProgress >= nRoute) {
      playing = false;
      if (rival) showFinalResult();
      else {
        playBtn.textContent = '↻ Replay route';
        stateEl.textContent = 'DELIVERED';
      }
    }
    updateCourier();
  }
  if (follow && previousFollowPoint) {
    const target = getFollowPoint();
    const smooth = 1 - Math.exp(-6 * dt);
    followDelta.subVectors(target, previousFollowPoint).multiplyScalar(smooth);
    controls.target.add(followDelta);
    camera.position.add(followDelta);
    previousFollowPoint.add(followDelta);
    if (rival) {
      const desiredDist = followDistance();
      cameraOffset.subVectors(camera.position, controls.target);
      const currentDist = cameraOffset.length();
      if (currentDist > 0.01) {
        const nextDist = currentDist + (desiredDist - currentDist) * (1 - Math.exp(-4 * dt));
        camera.position.copy(controls.target).addScaledVector(cameraOffset, nextDist / currentDist);
      }
    }
  }
  controls.update();
  renderer.render(scene, camera);
});
</script>
<script>
window.addEventListener('error',event=>{const box=document.querySelector('#error');if(box){box.style.display='flex';document.querySelector('#error-text').textContent=(event.message||'WebGL or Three.js failed to load.')+(event.lineno?' · scene line '+event.lineno:'')+(event.error&&event.error.stack?' · '+event.error.stack.split('\\n').slice(1,3).join(' '):'')}});
</script>
</body></html>'''.replace("__TEAM_CREDIT__", escape(STAMP)).replace("__DATA__", data)
    components.html(html, height=height, scrolling=False)

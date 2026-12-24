function createCity(THREE, OrbitControls, {view, grid, depot, destination, frames, colors, terrain, tags, bounds, numVehicles = 1}) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color('#e9e1d7');
  const renderer = new THREE.WebGLRenderer({canvas: view, antialias: true});
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, .1, 250);
  const controls = new OrbitControls(camera, view);
  controls.enablePan = false;
  controls.minPolarAngle = .1;
  controls.maxPolarAngle = Math.PI / 3;
  controls.minZoom = .65;
  controls.maxZoom = 4;

  const sun = new THREE.DirectionalLight('#fff0dc', 1.7);
  sun.position.set(-12, 26, -10);
  scene.add(sun, new THREE.HemisphereLight('#fffafd', '#997e66', 2.1));

  const cube = new THREE.BoxGeometry(1, 1, 1);
  const surface = color => new THREE.MeshStandardMaterial({color, roughness: .72});
  function box(parent, material, x, y, z, width, height, length) {
    const mesh = new THREE.Mesh(cube, material);
    mesh.position.set(x, y, z);
    mesh.scale.set(width, height, length);
    parent.add(mesh);
    return mesh;
  }

  const rows = grid.length;
  const columns = grid[0].length;
  box(scene, surface('#614638'), (columns - 1) / 2, -.33, (rows - 1) / 2, columns + .25, .37, rows + .25);
  const tiles = new THREE.InstancedMesh(cube, surface('#fff'), rows * columns);
  const cell = new THREE.Object3D();
  const palette = terrain.map(([, color]) => new THREE.Color(color));
  const buildings = grid.flat().filter(kind => kind === -1).length;
  const roofs = new THREE.InstancedMesh(cube, surface('#b29b85'), buildings);
  const facades = new THREE.InstancedMesh(cube, surface('#715c4d'), buildings);
  let building = 0;
  grid.forEach((line, row) => line.forEach((kind, column) => {
    const index = row * columns + column;
    cell.position.set(column, -.077, row);
    cell.scale.set(.975, .154, .975);
    cell.updateMatrix();
    tiles.setMatrixAt(index, cell.matrix);
    tiles.setColorAt(index, palette[kind + 1]);
    if (kind === -1) {
      const height = .38 + ((row * 19 + column * 11) % 9) * .037;
      cell.position.y = height / 2;
      cell.scale.set(.72, height, .72);
      cell.updateMatrix();
      facades.setMatrixAt(building, cell.matrix);
      cell.position.y = height + .023;
      cell.scale.set(.79, .048, .79);
      cell.updateMatrix();
      roofs.setMatrixAt(building, cell.matrix);
      building += 1;
    }
  }));
  scene.add(tiles, facades, roofs);

  function landmark(point, color, diamond) {
    if (!point) return;
    const [row, column] = point;
    const plate = box(scene, new THREE.MeshBasicMaterial({color}), column, .045, row, .55, .09, .55);
    if (diamond) plate.rotation.y = Math.PI / 4;
  }
  landmark(depot, '#fff6e3', false);
  landmark(destination, '#ffcf65', true);

  const rubber = surface('#101115');
  const rims = surface('#babdc3');
  const glass = surface('#273343');
  const lamps = new THREE.MeshBasicMaterial({color: '#fff4ce'});
  const tailLamps = new THREE.MeshBasicMaterial({color: '#ff7e55'});
  const tireGeometry = new THREE.CylinderGeometry(.107, .107, .075, 12);
  tireGeometry.rotateZ(Math.PI / 2);
  const hubGeometry = new THREE.CylinderGeometry(.055, .055, .082, 10);
  hubGeometry.rotateZ(Math.PI / 2);
  const haloGeometry = new THREE.RingGeometry(.43, .48, 32);
  haloGeometry.rotateX(-Math.PI / 2);

  function makeCar(color, delivery) {
    const car = new THREE.Group();
    const paint = surface(color);
    box(car, paint, 0, .17, 0, .46, .21, .81);
    box(car, paint, 0, .24, .32, .43, .12, .16);
    box(car, glass, 0, .318, .015, .37, .18, delivery ? .29 : .39);
    box(car, paint, 0, .414, .014, .36, .047, delivery ? .25 : .29);
    if (delivery) box(car, surface('#e7efff'), 0, .319, -.239, .39, .183, .28);
    for (const x of [-.246, .246]) {
      for (const z of [-.257, .26]) {
        const tire = new THREE.Mesh(tireGeometry, rubber);
        const hub = new THREE.Mesh(hubGeometry, rims);
        tire.position.set(x, .112, z);
        hub.position.copy(tire.position);
        car.add(tire, hub);
      }
      box(car, lamps, x * .64, .186, .409, .096, .047, .021);
      box(car, tailLamps, x * .64, .184, -.41, .087, .039, .021);
    }
    const halo = new THREE.Mesh(haloGeometry, new THREE.MeshBasicMaterial({color}));
    halo.position.y = .041;
    car.add(halo);
    car.visible = false;
    scene.add(car);
    return car;
  }

  function makeTrail(actor, color) {
    const offsets = [];
    const trace = [];
    frames.forEach((frame, index) => {
      const from = frames[index - 1]?.[actor];
      const to = frame[actor];
      if (from && to && (from[0] !== to[0] || from[1] !== to[1])) {
        const isVehicle = actor < numVehicles;
        const lane = isVehicle ? -.085 * (1 + actor * .35) : .085 * (1 + (actor - numVehicles) * .45);
        const height = isVehicle ? .025 + actor * .003 : .032 + (actor - numVehicles) * .004;
        const dx = to[1] - from[1], dz = to[0] - from[0];
        const length = Math.hypot(dx, dz);
        const spans = isVehicle ? [[.5, 1.02]] : [[.25, .4], [.75, .4]];
        for (const [along, fraction] of spans) {
          cell.position.set(from[1] + dx * along + lane * Math.abs(dz), height,
                            from[0] + dz * along + lane * Math.abs(dx));
          cell.scale.set(.075, .019, length * fraction);
          cell.rotation.y = Math.atan2(dx, dz);
          cell.updateMatrix();
          trace.push(cell.matrix.clone());
        }
      }
      offsets.push(trace.length);
    });
    const mesh = new THREE.InstancedMesh(cube, new THREE.MeshBasicMaterial({color}), trace.length);
    trace.forEach((matrix, index) => mesh.setMatrixAt(index, matrix));
    mesh.count = 0;
    mesh.frustumCulled = false;
    scene.add(mesh);
    return {mesh, offsets};
  }

  const cars = frames.length ? colors.map((color, index) => makeCar(color, index < numVehicles)) : [];
  const trails = cars.map((_, index) => makeTrail(index, colors[index]));
  tags.forEach((tag, index) => { tag.style.background = colors[index]; });
  const labelPoint = new THREE.Vector3();
  const orientation = new THREE.Vector3(1, 2.35, 1.65).normalize();
  let frameBounds = bounds;
  let currentStep = 0;
  let animation = 0;

  function paint() {
    renderer.render(scene, camera);
    cars.forEach((car, index) => {
      const label = tags[index];
      if (!car.visible) { label.hidden = true; return; }
      labelPoint.copy(car.position);
      labelPoint.y += .67;
      labelPoint.project(camera);
      label.hidden = Math.abs(labelPoint.x) > 1 || Math.abs(labelPoint.y) > 1;
      const x = (labelPoint.x + 1) * view.clientWidth / 2;
      const y = (1 - labelPoint.y) * view.clientHeight / 2;
      label.style.transform = `translate(${x}px, ${y}px) translate(-50%, -75%)`;
    });
  }

  function frameCamera(nextBounds) {
    frameBounds = nextBounds;
    const [top, left, bottom, right] = nextBounds;
    controls.target.set((left + right - 1) / 2, 0, (top + bottom - 1) / 2);
    camera.position.copy(controls.target).addScaledVector(orientation, 90);
    camera.zoom = 1;
    resize();
    controls.update();
  }

  function resize() {
    const width = view.clientWidth;
    const height = view.clientHeight;
    if (!width || !height) return;
    const [top, left, bottom, right] = frameBounds;
    const aspect = width / height;
    const radius = Math.hypot(right - left, bottom - top) / 2 + .6;
    const halfHeight = radius / Math.min(aspect, 1);
    camera.left = -halfHeight * aspect;
    camera.right = halfHeight * aspect;
    camera.top = halfHeight;
    camera.bottom = -halfHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(width, height, false);
    paint();
  }

  function heading(step, actor) {
    const point = frames[step][actor];
    for (let index = step - 1; index >= 0; index--) {
      const prior = frames[index][actor];
      if (!prior) break;
      if (point[0] !== prior[0] || point[1] !== prior[1]) {
        return Math.atan2(point[1] - prior[1], point[0] - prior[0]);
      }
    }
    const next = frames.slice(step + 1).find(frame => frame[actor] &&
      (frame[actor][0] !== point[0] || frame[actor][1] !== point[1]));
    return next ? Math.atan2(next[actor][1] - point[1], next[actor][0] - point[0]) : 0;
  }

  function setFrame(step, smooth) {
    cancelAnimationFrame(animation);
    const frame = frames[step] || [];
    const moves = [];
    cars.forEach((car, actor) => {
      const {mesh, offsets} = trails[actor];
      mesh.count = offsets[step];
      const point = frame[actor];
      car.visible = Boolean(point);
      if (!point) return;
      const animate = smooth && step === currentStep + 1 && frames[currentStep][actor];
      const [row, column] = point;
      const sameCellIndex = frame.slice(0, actor).filter(p => p && p[0] === row && p[1] === column).length;
      const target = new THREE.Vector3(column + (sameCellIndex ? .22 * sameCellIndex : 0), .015, row);
      car.rotation.y = heading(step, actor);
      if (animate && !car.position.equals(target)) moves.push({car, from: car.position.clone(), target});
      else car.position.copy(target);
    });
    currentStep = step;
    if (!moves.length) { paint(); return; }
    const started = performance.now();
    function travel(now) {
      const progress = Math.min(1, (now - started) / 270);
      moves.forEach(({car, from, target}) => car.position.lerpVectors(from, target, progress));
      paint();
      if (progress < 1) animation = requestAnimationFrame(travel);
    }
    animation = requestAnimationFrame(travel);
  }

  controls.addEventListener('change', paint);
  frameCamera(bounds);
  new ResizeObserver(resize).observe(view);
  return {setFrame, frameCamera};
}

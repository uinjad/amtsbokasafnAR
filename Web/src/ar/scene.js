import { DirectionalLight, Group, HemisphereLight } from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { DRACOLoader } from 'three/addons/loaders/DRACOLoader.js';
import { ExhibitCamera } from './camera.js';
import { variantsOf } from '../data/houses.js';
import { createArNight } from '../night/ar-night.js';
import { nightEnabled } from '../night/night.js';
import { STAND, houseScale } from '../exhibit.js';
import { createFollower } from '../table/follow.js';
import { createGuide } from '../table/guide.js';
import { createRoof } from '../table/roof.js';
import { createRoofButton } from '../table/roof-button.js';
import { createTableLayout } from '../table/layout.js';
import { tableMode } from '../table/mode.js';
import { TableCamera } from '../table/table-camera.js';
import { createArTurn } from '../turn/ar-turn.js';
import { placeExhibit, trackingSettings, turnTable } from './placement.js';
import { createPlaqueTexture } from './plaque.js';

// After an exhibit has faded (2.5 s without its picture), before the guide returns.
const GUIDE_DELAY_MS = 1500;
const ROOM_DEPTH = 3.3; // half the depth of the rooms with their walls, metres of the house

let loader = null;
const models = new Map();

function getLoader() {
  if (!loader) {
    const draco = new DRACOLoader();
    draco.setDecoderPath(new URL('draco/', document.baseURI).href); // served by the site
    loader = new GLTFLoader();
    loader.setDRACOLoader(draco);
  }
  return loader;
}

// Every file is downloaded once; a failed download can be tried again.
function loadModel(path) {
  if (!models.has(path)) {
    const model = getLoader()
      .loadAsync(path)
      .then((gltf) => gltf.scene);
    model.catch(() => models.delete(path));
    models.set(path, model);
  }
  return models.get(path);
}

// Stand with the house on top, base centred on the origin, front towards +Z.
// `load(house)` prepares another state of the building, `show(house)` puts it in
// exactly the same place and rewrites the plaque.
async function buildExhibit(house, aspect, maxAnisotropy) {
  const [standModel, houseModel] = await Promise.all([loadModel(STAND.model), loadModel(house.model)]);
  const group = new Group();
  const table = new Group(); // everything that turns: slab, plaque, house
  group.add(table);
  const stand = standModel.clone(); // shared by all exhibits
  table.add(stand);
  let layout = null;
  if (tableMode) {
    const measured = houseModel.clone();
    measured.scale.setScalar(houseScale(house));
    layout = createTableLayout(house, measured);
    layout.furnish(table, stand);
    layout.place(group);
  } else {
    placeExhibit(group, aspect);
  }
  turnTable(table, 0);

  // Typed text needs its own material: clones share the original one.
  const plaque = stand.getObjectByName(STAND.plaqueMesh);
  const background = plaque.material.color.getStyle();
  plaque.material = plaque.material.clone();
  plaque.material.color.set(0xffffff);

  const states = new Map();

  async function load(state) {
    if (states.has(state.id)) return;
    const model = (await loadModel(state.model)).clone();
    model.scale.setScalar(houseScale(state));
    model.position.y = STAND.height;
    const parts = [model];
    let texture = null;
    if (state.plaque) {
      const drawing = (await loadModel(state.plaque)).clone();
      drawing.traverse(({ material }) => {
        if (material?.map) material.map.anisotropy = maxAnisotropy; // seen at a low angle
      });
      layout?.placePlaque(drawing);
      parts.push(drawing);
    } else {
      texture = createPlaqueTexture(state, background);
      texture.anisotropy = maxAnisotropy;
    }
    states.set(state.id, { parts, texture });
  }

  let shown = [];
  function show(state) {
    const { parts, texture } = states.get(state.id);
    table.remove(...shown);
    shown = parts;
    table.add(...parts);
    plaque.visible = texture !== null; // a drawn plaque covers the blank sheet
    plaque.material.map = texture;
    plaque.material.needsUpdate = true;
  }

  await load(house);
  show(house);
  return { group, table, layout, load, show, modelOf: (state) => states.get(state.id).parts[0] };
}

function addLights(scene) {
  scene.add(new HemisphereLight(0xffffff, 0x606060, 2));
  const sun = new DirectionalLight(0xffffff, 2);
  sun.position.set(0.5, 1, 1);
  scene.add(sun); // no shadows: keeps phones fast
}

/**
 * Starts the camera and tracking. Models are downloaded only when their
 * image is recognised for the first time. `onFound(house)` and `onLost()` follow
 * the tracking; `onExhibit(house, exhibit)` reports an exhibit put on the stand.
 * Resolves once tracking runs, with `setNight(night)`; rejects if the camera cannot be opened.
 */
export async function startAr({
  container,
  houses,
  loadingSelector,
  scanningSelector,
  onFound,
  onLost,
  onExhibit,
  onModelError,
  onCameraError,
  onRoof,
}) {
  const mindar = tableMode
    ? new TableCamera({
        container,
        uiLoading: loadingSelector,
        uiScanning: 'no', // shown below: the exhibit outlives a short loss
        uiError: 'no',
        onPose: (...pose) => follower.onPose(...pose),
        onCamera: () => guide.show(),
      })
    : new ExhibitCamera({
        container,
        ...trackingSettings(),
        uiLoading: loadingSelector,
        uiScanning: scanningSelector,
        uiError: 'no',
      });
  const { renderer, scene, camera } = mindar;
  addLights(scene);
  const night = nightEnabled ? createArNight({ scene, camera, renderer, container }) : null;
  const turn = createArTurn({ container, camera });
  const exhibits = [];

  const hint = document.querySelector(scanningSelector);
  const loading = document.querySelector(loadingSelector);
  const guide = tableMode ? createGuide(container.parentElement) : null;
  let searching = true; // no exhibit in view
  let hintTimer = null;
  const follower = tableMode
    ? createFollower({
        scene,
        canvas: renderer.domElement,
        view: container.parentElement,
        onFound(house) {
          searching = false;
          clearTimeout(hintTimer);
          guide.hide();
          hint.classList.add('hidden');
          onFound(house);
          const place = places.get(house);
          loading.classList.toggle('hidden', place.exhibit !== null);
          if (place.exhibit) place.reveal();
          else prepare(house); // the first download failed, or still runs
        },
        onLost() {
          searching = true;
          loading.classList.add('hidden');
          guide.show(GUIDE_DELAY_MS);
          hintTimer = setTimeout(() => hint.classList.remove('hidden'), GUIDE_DELAY_MS);
          onLost();
        },
      })
    : null;

  // Table mode: every exhibit is made ready before its picture is found.
  const places = new Map();
  function prepare(house) {
    const place = places.get(house);
    place.building ??= buildExhibit(house, 1, renderer.capabilities.getMaxAnisotropy())
      .then(async (exhibit) => {
        place.pose.add(exhibit.group);
        exhibits.push(exhibit);
        const shown = night?.addExhibit(house, exhibit) ?? exhibit;
        place.reveal = () => {
          loading.classList.add('hidden');
          if (!place.revealed) onExhibit(house, shown);
          place.revealed = true;
          if (house.interior) addRoof(house, exhibit).catch(() => {}); // no rooms, no button
        };
        place.exhibit = exhibit;
        if (place.pose.visible) place.reveal();
        for (const state of variantsOf(house)) exhibit.load(state).catch(() => {});
      })
      .catch((error) => {
        place.building = null; // try again next time the image is found
        if (!place.pose.visible) return;
        loading.classList.add('hidden');
        onModelError(house, error);
      });
  }

  // The rooms come after the house is on the screen, so they delay nothing.
  async function addRoof(house, exhibit) {
    if (exhibit.roofLoading) return;
    exhibit.roofLoading = true;
    try {
      const interior = await loadModel(house.interior.model);
      const scale = houseScale(house);
      const plan = [(house.buildingWidth / 2) * scale, ROOM_DEPTH * scale];
      const roof = createRoof({
        house: exhibit.modelOf(house),
        interior,
        settings: { ...house.interior, plan },
      });
      await roof.warmUp(renderer, camera, scene);
      exhibit.roof = roof;
      const controls = createRoofButton((isOpen) => roof.set(isOpen));
      roof.controls = controls;
      onRoof(house, controls);
    } catch (error) {
      exhibit.roofLoading = false; // try again next time
      throw error;
    }
  }

  for (const house of tableMode ? houses : []) places.set(house, follower.add(house.targetIndex, house));

  for (const house of tableMode ? [] : houses) {
    const anchor = mindar.addAnchor(house.targetIndex);
    let requested = false;
    anchor.onTargetLost = onLost;
    anchor.onTargetFound = () => {
      onFound(house);
      if (requested) return;
      requested = true;
      const [width, height] = mindar.controller.markerDimensions[house.targetIndex];
      buildExhibit(house, height / width, renderer.capabilities.getMaxAnisotropy())
        .then((exhibit) => {
          anchor.group.add(exhibit.group);
          exhibits.push(exhibit);
          onExhibit(house, night?.addExhibit(house, exhibit) ?? exhibit);
          // The other states follow, so that switching is immediate. A failure
          // here is not shown: the switch button tries again.
          for (const state of variantsOf(house)) exhibit.load(state).catch(() => {});
        })
        .catch((error) => {
          requested = false; // try again next time the image is found
          onModelError(house, error);
        });
    };
  }

  if (new URLSearchParams(location.search).get('debug') === 'camera') mindar.showSizes();
  try {
    await mindar.start();
    mindar.watchSize((error) => {
      renderer.setAnimationLoop(null);
      night?.set(false);
      clearTimeout(hintTimer);
      guide?.hide();
      onCameraError(error);
    });
  } catch (error) {
    guide?.hide();
    mindar.stop();
    throw error;
  }
  if (tableMode) {
    if (searching) hint.classList.remove('hidden');
    for (const house of houses) prepare(house);
  }
  let last = performance.now();
  renderer.setAnimationLoop((now) => {
    const seconds = Math.min(0.1, Math.max(0, now - last) / 1000);
    follower?.update(seconds);
    for (const { roof } of exhibits) roof?.update(seconds, night?.lamps ?? 0);
    turn.update(exhibits.find(({ group }) => group.parent.visible) ?? null, seconds);
    night?.update(seconds);
    last = now;
    renderer.render(scene, camera);
  });
  addEventListener('pagehide', () => {
    renderer.setAnimationLoop(null);
    mindar.stop();
  });
  return { setNight: (value) => night?.set(value) };
}

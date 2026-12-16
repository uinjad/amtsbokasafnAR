import { DirectionalLight, Group, HemisphereLight } from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { DRACOLoader } from 'three/addons/loaders/DRACOLoader.js';
import { MindARThree } from 'mind-ar/dist/mindar-image-three.prod.js';
import { variantsOf } from '../data/houses.js';
import { createArNight } from '../night/ar-night.js';
import { nightEnabled } from '../night/night.js';
import { STAND, houseScale } from '../exhibit.js';
import { createArTurn } from '../turn/ar-turn.js';
import { placeExhibit, trackingSettings, turnTable } from './placement.js';
import { createPlaqueTexture } from './plaque.js';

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
  const [standModel] = await Promise.all([loadModel(STAND.model), loadModel(house.model)]);
  const group = new Group();
  const table = new Group(); // everything that turns: slab, plaque, house
  turnTable(table, 0);
  group.add(table);
  const stand = standModel.clone(); // shared by all exhibits
  table.add(stand);
  placeExhibit(group, aspect);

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
  return { group, table, load, show };
}

function addLights(scene) {
  scene.add(new HemisphereLight(0xffffff, 0x606060, 2));
  const sun = new DirectionalLight(0xffffff, 2);
  sun.position.set(0.5, 1, 1);
  scene.add(sun); // no shadows: keeps phones fast
}

// MindAR reads the camera frame size once and lays out the video only on window
// resize. iOS Safari can report another size later, above all on the first start
// right after the permission prompt, which leaves a tiny camera picture.
function watchCameraSize(mindar, onError) {
  let restarting = false;

  // `rotationIsFine`: MindAR handles swapped width and height after a phone turn,
  // but not when the tracker was created with them swapped.
  async function sync(rotationIsFine) {
    const { video, controller } = mindar;
    const { videoWidth: width, videoHeight: height } = video;
    if (restarting || !width || !height) return;

    const same = width === controller.inputWidth && height === controller.inputHeight;
    const swapped = width === controller.inputHeight && height === controller.inputWidth;
    if (same || (swapped && rotationIsFine)) {
      mindar.resize();
      return;
    }

    restarting = true;
    try {
      mindar.stop();
      for (const anchor of mindar.anchors) {
        if (anchor.visible) anchor.onTargetLost();
        anchor.group.visible = anchor.visible = false;
      }
      await mindar.start();
      watchVideo();
    } catch (error) {
      onError(error);
      return;
    }
    restarting = false;
    sync(true);
  }

  // Every start creates a new video element.
  function watchVideo() {
    mindar.video.addEventListener('resize', () => sync(true));
  }

  watchVideo();
  sync(false); // the size may have changed while the tracker was loading
  new ResizeObserver(() => {
    if (!restarting) mindar.resize();
  }).observe(mindar.container);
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
}) {
  const mindar = new MindARThree({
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

  for (const house of houses) {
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

  await mindar.start();
  watchCameraSize(mindar, onCameraError);
  let last = performance.now();
  renderer.setAnimationLoop((now) => {
    const seconds = Math.min(0.1, Math.max(0, now - last) / 1000);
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

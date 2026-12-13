import { Box3, DirectionalLight, Group, HemisphereLight, Vector3 } from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { DRACOLoader } from 'three/addons/loaders/DRACOLoader.js';
import { MindARThree } from 'mind-ar/dist/mindar-image-three.prod.js';
import { PLACEMENT, STAND_MODEL, TRACKING } from './placement.js';

let loader = null;
let standPromise = null;

function getLoader() {
  if (!loader) {
    const draco = new DRACOLoader();
    draco.setDecoderPath(new URL('draco/', document.baseURI).href); // served by the site
    loader = new GLTFLoader();
    loader.setDRACOLoader(draco);
  }
  return loader;
}

function loadModel(path) {
  return getLoader()
    .loadAsync(path)
    .then((gltf) => gltf.scene);
}

// The stand is shared by every house: download it once, clone it per anchor.
function loadStand() {
  standPromise ??= loadModel(STAND_MODEL);
  return standPromise.then((stand) => stand.clone());
}

// Stand with the house on top, base centred on the origin, front towards +Z.
async function buildExhibit(house, aspect) {
  const [stand, model] = await Promise.all([loadStand(), loadModel(house.model)]);

  model.scale.setScalar(PLACEMENT.houseScale);
  model.position.y = PLACEMENT.standTop;

  const exhibit = new Group();
  exhibit.add(stand, model);

  const houseSize = new Box3().setFromObject(model).getSize(new Vector3());
  exhibit.scale.setScalar(PLACEMENT.houseWidth / houseSize.x);
  exhibit.position.set(0, -aspect / 2, PLACEMENT.standOffsetZ);
  return exhibit;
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
      for (const anchor of mindar.anchors) anchor.group.visible = anchor.visible = false;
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
 * painting is recognised for the first time.
 * Resolves once tracking runs; rejects if the camera cannot be opened.
 */
export async function startAr({
  container,
  houses,
  loadingSelector,
  scanningSelector,
  onModelError,
  onCameraError,
}) {
  const mindar = new MindARThree({
    container,
    ...TRACKING,
    uiLoading: loadingSelector,
    uiScanning: scanningSelector,
    uiError: 'no',
  });
  const { renderer, scene, camera } = mindar;
  addLights(scene);

  for (const house of houses) {
    const anchor = mindar.addAnchor(house.targetIndex);
    let requested = false;
    anchor.onTargetFound = () => {
      if (requested) return;
      requested = true;
      const [width, height] = mindar.controller.markerDimensions[house.targetIndex];
      buildExhibit(house, height / width)
        .then((exhibit) => anchor.group.add(exhibit))
        .catch((error) => {
          requested = false; // try again next time the painting is found
          onModelError(house, error);
        });
    };
  }

  await mindar.start();
  watchCameraSize(mindar, onCameraError);
  renderer.setAnimationLoop(() => renderer.render(scene, camera));
  addEventListener('pagehide', () => {
    renderer.setAnimationLoop(null);
    mindar.stop();
  });
}

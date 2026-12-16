import '@google/model-viewer';
import '../styles/main.css';
import { findHouse, isAvailable, plaqueLines, variantsOf, visitorText } from '../data/houses.js';
import { STAND, houseScale } from '../exhibit.js';
import { t } from '../i18n/index.js';
import { addNight } from '../night/house-night.js';
import { nightEnabled } from '../night/night.js';
import { createVariantSwitch } from '../variant-switch.js';

// Draco decoder served by the site itself. model-viewer reads this global when
// an element is created, so it must be set before createViewer() runs.
self.ModelViewerElement = self.ModelViewerElement || {};
self.ModelViewerElement.dracoDecoderLocation = new URL('draco/', document.baseURI).href;

function element(tag, properties = {}, children = []) {
  const node = Object.assign(document.createElement(tag), properties);
  node.append(...children);
  return node;
}

function modelAlt(house) {
  return `${t('modelAlt')}: ${house.title}, ${house.years}`;
}

// The house is the main model (AR is only offered for `src`). The stand
// and its plaque are extra models placed below it: the house base stays at the origin.
function createViewer(house) {
  const viewer = document.createElement('model-viewer');
  const scale = houseScale(house);
  const attributes = {
    src: house.model,
    alt: modelAlt(house),
    scale: `${scale} ${scale} ${scale}`,
    ar: '',
    'ar-modes': 'webxr scene-viewer quick-look',
    'camera-controls': '',
    'touch-action': 'pan-y',
    'shadow-intensity': '1',
  };
  for (const [name, value] of Object.entries(attributes)) {
    viewer.setAttribute(name, value);
  }

  const extras = [STAND.model, house.plaque].filter(Boolean).map((src) => {
    const extra = document.createElement('extra-model');
    extra.setAttribute('src', src);
    extra.setAttribute('offset', `0 ${-STAND.height} 0`);
    extra.setAttribute('scale', '1');
    return extra;
  });

  const arButton = element('button', {
    slot: 'ar-button',
    type: 'button',
    className: 'ar-button',
    textContent: t('viewInAr'),
  });
  viewer.append(...extras, arButton);

  // The camera is framed before the extra model is moved: frame it again, also
  // after a switch to another state.
  viewer.addEventListener('load', async () => {
    viewer.getDimensions(); // flushes the pending bounding box update
    await viewer.updateFraming();
    viewer.jumpCameraToGoal();
    if (viewer.maxCameraOrbit !== 'auto') return;
    // The farthest distance stays the same for every state of the building.
    // getCameraOrbit() reports the last drawn frame, so wait for the new one.
    await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)));
    viewer.maxCameraOrbit = `auto auto ${viewer.getCameraOrbit().radius}m`;
  });

  viewer.addEventListener('error', (event) => {
    if (event.detail?.type !== 'loadfailure') return;
    viewer.replaceWith(element('p', { className: 'notice', textContent: t('modelError') }));
  });

  return viewer;
}

// Downloads a model into the browser cache, so that switching to it is quick.
const downloads = new Map();
function download(path) {
  if (!downloads.has(path)) {
    const file = fetch(path).then((response) => {
      if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
      return response.blob();
    });
    file.catch(() => downloads.delete(path)); // a new tap tries again
    downloads.set(path, file);
  }
  return downloads.get(path);
}

// model-viewer widens a given field of view on narrow screens, but reports the
// widened one. This undoes it, so that the value can be written back.
function framedAngle(viewer, widenedDegrees) {
  const { width, height } = viewer.getBoundingClientRect();
  const widening = Math.max(1, viewer.getIdealAspect() / (width / height));
  const halfAngle = (widenedDegrees / 2) * (Math.PI / 180);
  return `${(2 * Math.atan(Math.tan(halfAngle) / widening) * 180) / Math.PI}deg`;
}

// Shows another state of the same building. The camera is fixed first: by default
// model-viewer would frame the new bounding box and the building would jump.
function showModel(viewer, house) {
  viewer.cameraTarget = viewer.getCameraTarget().toString();
  viewer.cameraOrbit = viewer.getCameraOrbit().toString();
  viewer.maxFieldOfView = framedAngle(viewer, viewer.getMaximumFieldOfView());
  viewer.fieldOfView = framedAngle(viewer, viewer.getFieldOfView());
  viewer.alt = modelAlt(house);
  viewer.src = house.model;
  if (house.plaque) viewer.querySelector('extra-model:last-of-type').setAttribute('src', house.plaque);
}

function fillPlaque(plaque, house) {
  const { title, address, years } = plaqueLines(house);
  const lines = [
    ['address', address],
    ['years', years],
    ['text', visitorText(house)],
  ].filter(([, text]) => text);
  plaque.replaceChildren(
    element('h1', { textContent: title }),
    ...lines.map(([className, textContent]) => element('p', { className, textContent })),
  );
}

function createExhibit(house, plaque) {
  const viewer = createViewer(house);
  const variantSwitch = createVariantSwitch(house, {
    load: (state) => download(state.model),
    show: (state) => {
      showModel(viewer, state);
      fillPlaque(plaque, state);
    },
  });
  if (!variantSwitch) return [viewer];
  // Show the gesture without turning the building: states are compared in place.
  viewer.setAttribute('interaction-prompt-style', 'basic');

  // The other states are downloaded after the first one is on screen. A failure
  // here is not shown: the switch button tries again.
  const downloadOthers = () => {
    for (const state of variantsOf(house)) {
      if (state !== house) download(state.model).catch(() => {});
    }
  };
  viewer.addEventListener('load', downloadOthers, { once: true });
  return [viewer, variantSwitch];
}

const id = new URLSearchParams(location.search).get('id');
const house = findHouse(id);

const main = document.querySelector('main');
const back = element('a', { href: 'index.html', className: 'back', textContent: t('back') });

if (house) {
  document.title = house.title;
  const plaque = element('section', { className: 'plaque' });
  fillPlaque(plaque, house);
  const exhibit = isAvailable(house)
    ? createExhibit(house, plaque)
    : [element('p', { className: 'notice', textContent: t('comingSoon') })];
  const withNight = nightEnabled && isAvailable(house);
  main.append(back, ...(withNight ? addNight(...exhibit) : exhibit), plaque);
} else {
  document.title = t('notFound');
  main.append(element('h1', { textContent: t('notFound') }), back);
}

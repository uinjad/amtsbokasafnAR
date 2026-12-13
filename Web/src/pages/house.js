import '@google/model-viewer';
import '../styles/main.css';
import houses from '../data/buildings.json';
import { t } from '../i18n/index.js';

// Museum-exhibit sizes, shared by all houses. model-viewer works in metres.
const HOUSE_SCALE = 1 / 16; // an 8 m wide house becomes 0.5 m and fits the stand
const STAND_MODEL = 'models/stand.glb';
const STAND_HEIGHT = 0.9; // top of the pedestal in stand.glb

// Draco decoder served by the site itself. model-viewer reads this global when
// an element is created, so it must be set before createViewer() runs.
self.ModelViewerElement = self.ModelViewerElement || {};
self.ModelViewerElement.dracoDecoderLocation = new URL('draco/', document.baseURI).href;

function element(tag, properties = {}, children = []) {
  const node = Object.assign(document.createElement(tag), properties);
  node.append(...children);
  return node;
}

// The house is the main model (AR is only offered for `src`). The stand is an
// extra model placed below it, so the house base stays at the origin.
function createViewer(house) {
  const viewer = document.createElement('model-viewer');
  const attributes = {
    src: house.model,
    alt: `${t('modelAlt')}: ${house.title}`,
    scale: `${HOUSE_SCALE} ${HOUSE_SCALE} ${HOUSE_SCALE}`,
    ar: '',
    'ar-modes': 'webxr scene-viewer quick-look',
    'camera-controls': '',
    'touch-action': 'pan-y',
    'shadow-intensity': '1',
  };
  for (const [name, value] of Object.entries(attributes)) {
    viewer.setAttribute(name, value);
  }

  const stand = document.createElement('extra-model');
  stand.setAttribute('src', STAND_MODEL);
  stand.setAttribute('offset', `0 ${-STAND_HEIGHT} 0`);
  stand.setAttribute('scale', '1');

  const arButton = element('button', {
    slot: 'ar-button',
    type: 'button',
    className: 'ar-button',
    textContent: t('viewInAr'),
  });
  viewer.append(stand, arButton);

  // The camera is framed before the extra model is moved: frame it again.
  viewer.addEventListener(
    'load',
    async () => {
      viewer.getDimensions(); // flushes the pending bounding box update
      await viewer.updateFraming();
      viewer.jumpCameraToGoal();
    },
    { once: true },
  );

  viewer.addEventListener('error', (event) => {
    if (event.detail?.type !== 'loadfailure') return;
    viewer.replaceWith(element('p', { className: 'notice', textContent: t('modelError') }));
  });

  return viewer;
}

const id = new URLSearchParams(location.search).get('id');
const house = houses.find((entry) => entry.id === id);

const main = document.querySelector('main');
const back = element('a', { href: 'index.html', className: 'back', textContent: t('back') });

if (house) {
  document.title = house.title;
  const plaque = element('section', { className: 'plaque' }, [
    element('h1', { textContent: house.title }),
    element('p', { className: 'address', textContent: house.address }),
    element('p', { className: 'years', textContent: house.years }),
    element('p', { textContent: house.text }),
  ]);
  main.append(back, createViewer(house), plaque);
} else {
  document.title = t('notFound');
  main.append(element('h1', { textContent: t('notFound') }), back);
}

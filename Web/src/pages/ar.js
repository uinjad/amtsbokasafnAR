import '../styles/main.css';
import '../ar/ar.css';
import { houses, isAvailable, variantsOf } from '../data/houses.js';
import { localize, setPageHeading, t } from '../i18n/index.js';
import { createLanguageSwitch } from '../i18n/language-switch.js';
import { createNightSwitch, nightEnabled } from '../night/night.js';
import { tableMode } from '../table/mode.js';
import { createVariantSwitch } from '../variant-switch.js';

// Without a recognised image for this long, the visitor gets another way in.
const NOT_FOUND_DELAY_MS = 15_000;

setPageHeading('arTitle');

const intro = document.getElementById('ar-intro');
const view = document.getElementById('ar-view');
const startButton = document.getElementById('ar-start');
const status = document.getElementById('ar-status');
const switchSlot = document.getElementById('ar-switch');

// The language is chosen first, before the phone asks about the camera.
intro.querySelector('.back').after(createLanguageSwitch());
// Table mode shows what to do over the camera, and the rest once a house is there.
document.querySelector('.ar-guide').hidden = tableMode;
document.getElementById('guide-light').hidden = !nightEnabled;
document.getElementById('guide-night').hidden = !nightEnabled;
localize(() => {
  startButton.textContent = t('arStart');
  document.getElementById('ar-intro-text').textContent = t('arIntro');
  document.querySelector('#guide-light strong').textContent = t('lightHint');
  document.querySelector('#guide-night span').textContent = t('nightHint');
  document.querySelector('#guide-turn span').textContent = t('turnHint');
  document.getElementById('ar-hint').textContent = t('arHint');
  document.getElementById('ar-loading').textContent = t('arLoading');
  for (const back of document.querySelectorAll('.ar-back')) back.textContent = t('back');
});

const tracked = houses.filter((house) => house.targetIndex !== null && isAvailable(house));

function link(href, textContent) {
  return Object.assign(document.createElement('a'), { href, textContent });
}

// House pages work without the camera. One link per building: its other states
// are one tap away there. With many buildings the list is the shorter way.
function fallbackLinks() {
  const buildings = tracked.filter((house) => {
    const first = variantsOf(house).find((variant) => tracked.includes(variant)) ?? house;
    return first === house;
  });
  // In table mode the message must leave room for the guide above it.
  const direct = buildings.length > 3 || tableMode ? [] : buildings;
  return [
    ...direct.map((house) => link(`house.html?id=${encodeURIComponent(house.id)}`, house.title)),
    link('index.html', t('arToList')),
  ];
}

function showStatus(message) {
  const text = Object.assign(document.createElement('span'), { textContent: message });
  status.replaceChildren(text, ...fallbackLinks());
  status.hidden = false;
}

let notFoundTimer = null;

function waitForImage() {
  clearTimeout(notFoundTimer);
  notFoundTimer = setTimeout(() => showStatus(t('arNotFound')), NOT_FOUND_DELAY_MS);
}

// One switch per recognised image, so each keeps the state the visitor chose.
const switches = new Map();
const roofs = new Map(); // buttons of houses with rooms inside, table mode
let shown = null;
// One night switch for all images: the room around them is the same.
let ar = null;
const nightSwitch = nightEnabled ? createNightSwitch((night) => ar?.setNight(night)) : null;
if (nightSwitch) switchSlot.className = 'switch-row';

function showSwitch(house) {
  shown = house;
  const ready = switches.has(house.id); // the model is on the stand
  const roof = roofs.get(house.id);
  const elements = ready ? [switches.get(house.id), nightSwitch, roof?.button] : [];
  document.querySelector('.roof-note')?.remove();
  if (roof) switchSlot.before(roof.note);
  switchSlot.replaceChildren(...elements.filter(Boolean));
}

// The rooms are at their best by candlelight: by day the night button glows once.
function offerNight(roofButton) {
  const button = nightSwitch?.lastElementChild;
  if (!roofButton.classList.contains('is-open') || !button || button.getAttribute('aria-pressed') === 'true') return;
  button.classList.add('is-hinted');
  button.addEventListener('animationend', () => button.classList.remove('is-hinted'), { once: true });
}

// iOS opens the camera only after a user gesture, hence the start button.
startButton.addEventListener('click', async () => {
  startButton.disabled = true;
  intro.hidden = true;
  view.hidden = false;
  const onCameraError = (error) => {
    console.error('AR could not start', error);
    clearTimeout(notFoundTimer);
    document.getElementById('ar-loading').classList.add('hidden');
    document.getElementById('ar-hint').classList.add('hidden');
    showStatus(t('arCameraError'));
  };
  try {
    waitForImage(); // runs from here, so a stalled start also shows the way out
    // Loaded on demand: the tracker and its ML runtime are large.
    const { startAr } = await import('../ar/scene.js');
    ar = await startAr({
      container: document.getElementById('ar-container'),
      houses: tracked,
      loadingSelector: '#ar-loading',
      scanningSelector: '#ar-hint',
      onCameraError,
      onFound: (house) => {
        clearTimeout(notFoundTimer);
        status.hidden = true;
        showSwitch(house);
      },
      onLost: waitForImage,
      onExhibit: (house, exhibit) => {
        switches.set(house.id, createVariantSwitch(house, exhibit));
        showSwitch(house);
      },
      onRoof: (house, controls) => {
        roofs.set(house.id, controls);
        if (shown === house) showSwitch(house);
        controls.button.addEventListener('click', () => offerNight(controls.button));
      },
      onModelError: (house, error) => {
        console.error(`Model for ${house.id} failed to load`, error);
        showStatus(t('modelError'));
      },
    });
  } catch (error) {
    onCameraError(error);
  }
});

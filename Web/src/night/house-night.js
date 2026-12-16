// Night on the house page. model-viewer has no lights to recolour, so the sky is
// CSS behind its transparent canvas, the exposure drops and the panes glow. The
// stories use its hotspots.
import { houses } from '../data/houses.js';
import { houseScale } from '../exhibit.js';
import { createTeller, storiesOf } from '../stories/teller.js';
import { GLASS_MATERIAL, createNightSwitch, createNightTimeline } from './night.js';
import { createWindSound } from './wind-sound.js';
import './house-night.css';

const NIGHT_EXPOSURE = 0.3;
const LAMP_COLOR = [1, 0.5, 0.16];
const FLARE_MS = 3200; // all panes grow warmer after the last story
const LAMP_STRENGTH = 1.1; // as seen: the lower exposure is made up for

// Returns the elements that replace `viewer` and its variant switch on the page.
export function addNight(viewer, variantSwitch) {
  const timeline = createNightTimeline();
  const stage = document.createElement('div');
  stage.className = 'night-stage';
  const sky = document.createElement('div');
  sky.className = 'night-sky';
  sky.append(document.createElement('i'), document.createElement('i'));
  stage.append(sky, viewer);

  // The lights invite to touch; the drawn hand would lie on top of them.
  viewer.setAttribute('interaction-prompt', 'none');

  let flare = 0;
  let lit = null; // model whose panes carry the current light
  function apply() {
    const { dim, lamps } = timeline;
    sky.style.opacity = dim;
    viewer.exposure = 1 + (NIGHT_EXPOSURE - 1) * dim;
    const panes = viewer.model?.materials.filter(({ name }) => GLASS_MATERIAL.test(name)) ?? [];
    if (lamps === 0 && flare === 0 && lit !== viewer.model) return;
    lit = viewer.model;
    const level = lamps * lamps * (3 - 2 * lamps) + flare * 0.6;
    for (const pane of panes) {
      // Warmer, not just brighter: green and blue grow less than red.
      const color = LAMP_COLOR.map((channel, i) => channel * level * (1 - 0.35 * flare * Math.sign(i)));
      pane.setEmissiveFactor(color.map((channel) => Math.min(1, channel)));
      pane.setEmissiveStrength(level > 0 ? LAMP_STRENGTH / viewer.exposure : 1);
    }
  }

  let last = null;
  function frame(now) {
    const changed = timeline.step(Math.min(0.1, (now - last) / 1000));
    last = now;
    if (!changed) {
      last = null;
      return;
    }
    apply();
    requestAnimationFrame(frame);
  }

  const sound = createWindSound();
  stage.append(sound.element);

  const teller = createTeller({
    onOpen: () => {},
    onFinish() {
      const start = performance.now();
      const pulse = (now) => {
        const progress = Math.min(1, Math.max(0, now - start) / FLARE_MS);
        flare = progress < 1 ? Math.sin(Math.PI * progress) ** 2 : 0;
        apply();
        if (progress < 1) requestAnimationFrame(pulse);
      };
      requestAnimationFrame(pulse);
    },
  });
  // The text opens below the buttons: bring it into view on small screens.
  new MutationObserver(() => {
    if (!teller.element.hidden) teller.element.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }).observe(teller.element, { attributeFilter: ['hidden'] });

  let house = null;
  function placeLights() {
    const shown = houses.find(({ model }) => model === viewer.getAttribute('src'));
    if (shown === house) return;
    house = shown;
    for (const old of viewer.querySelectorAll('.story-light')) old.remove();
    const lights = teller.lights(house);
    storiesOf(house).forEach(({ at, normal }, index) => {
      const light = lights[index];
      light.slot = `hotspot-${house.id}-${index}`;
      // In metres of the scene, not of the house.
      light.dataset.position = at.map((value) => `${value * houseScale(house)}m`).join(' ');
      light.dataset.normal = normal.map((value) => `${value}m`).join(' ');
      light.dataset.visibilityAttribute = 'visible';
      viewer.append(light);
    });
  }
  viewer.addEventListener('load', placeLights);

  const nightSwitch = createNightSwitch((night) => {
    timeline.set(night);
    stage.classList.toggle('is-night', night);
    sound.setNight(night);
    teller.close();
    if (last !== null) return; // already running, only turns round
    last = performance.now();
    requestAnimationFrame(frame);
  });
  viewer.addEventListener('load', apply); // another state of the building

  const row = document.createElement('div');
  row.className = 'switch-row';
  row.append(...[variantSwitch, nightSwitch].filter(Boolean));
  return [stage, row, teller.hint, teller.element];
}

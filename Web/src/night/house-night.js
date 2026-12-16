// Night on the house page. model-viewer has no lights to recolour, so the sky is
// CSS behind its transparent canvas, the exposure drops and the panes glow.
import { GLASS_MATERIAL, createNightSwitch, createNightTimeline } from './night.js';
import './house-night.css';

const NIGHT_EXPOSURE = 0.3;
const LAMP_COLOR = [1, 0.5, 0.16];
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

  let lit = null; // model whose panes carry the current light
  function apply() {
    const { dim, lamps } = timeline;
    sky.style.opacity = dim;
    viewer.exposure = 1 + (NIGHT_EXPOSURE - 1) * dim;
    const panes = viewer.model?.materials.filter(({ name }) => GLASS_MATERIAL.test(name)) ?? [];
    if (lamps === 0 && lit !== viewer.model) return;
    lit = viewer.model;
    const level = lamps * lamps * (3 - 2 * lamps);
    for (const pane of panes) {
      pane.setEmissiveFactor(LAMP_COLOR.map((channel) => channel * level));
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

  const nightSwitch = createNightSwitch((night) => {
    timeline.set(night);
    stage.classList.toggle('is-night', night);
    if (last !== null) return; // already running, only turns round
    last = performance.now();
    requestAnimationFrame(frame);
  });
  viewer.addEventListener('load', apply); // another state of the building

  const row = document.createElement('div');
  row.className = 'switch-row';
  row.append(...[variantSwitch, nightSwitch].filter(Boolean));
  return [stage, row];
}

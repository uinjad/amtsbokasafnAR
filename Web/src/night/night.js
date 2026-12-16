// Night mode shared by the AR page and the house page: the switch and the timing.
import { t } from '../i18n/index.js';

// Not approved yet: only pages opened with ?night=1 show the switch. Without it
// neither page creates anything from this folder.
export const nightEnabled = new URLSearchParams(location.search).get('night') === '1';

export const GLASS_MATERIAL = /glass/i; // window panes in every house model

const DIM_SECONDS = 1.5; // daylight fades
const PAUSE_SECONDS = 0.5; // dark windows before the first light
const LAMP_SECONDS = 1.8; // all windows on, not quite together
const LAMP_OFF_SECONDS = 0.6;

const approach = (value, target, step) =>
  value < target ? Math.min(target, value + step) : Math.max(target, value - step);

const ease = (x) => x * x * (3 - 2 * x);

/**
 * Where the change between day and night stands. `dim` is 0 by day and 1 at
 * night, `lamps` the same for the windows. It can be reversed at any moment.
 */
export function createNightTimeline() {
  let night = false;
  let dim = 0;
  let dark = 0; // seconds since it became fully dark
  let lamps = 0;
  return {
    set(value) {
      night = value;
    },
    // Moves on by `seconds`; returns false when nothing changes any more.
    step(seconds) {
      const target = night ? 1 : 0;
      if (dim === target && lamps === target) return false;
      dim = approach(dim, target, seconds / DIM_SECONDS);
      dark = night && dim === 1 ? dark + seconds : 0;
      if (!night) lamps = approach(lamps, 0, seconds / LAMP_OFF_SECONDS);
      else if (dark > PAUSE_SECONDS) lamps = approach(lamps, 1, seconds / LAMP_SECONDS);
      return true;
    },
    get dim() {
      return ease(dim);
    },
    get lamps() {
      return lamps;
    },
  };
}

// "Dagur | Nótt", in the style of the variant switch. `onChange(night)`.
export function createNightSwitch(onChange) {
  const group = document.createElement('div');
  group.className = 'variant-switch';
  group.setAttribute('role', 'group');
  group.setAttribute('aria-label', t('nightSwitch'));
  const buttons = [false, true].map((night) => {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = t(night ? 'night' : 'day');
    button.addEventListener('click', () => {
      press(night);
      onChange(night);
    });
    return button;
  });
  function press(night) {
    buttons.forEach((button, index) => button.setAttribute('aria-pressed', String(Boolean(index) === night)));
  }
  press(false);
  group.append(...buttons);
  return group;
}

// Night mode shared by the AR page and the house page: the switch and the timing.
import { localize, t } from '../i18n/index.js';

// Night, stories and weather are on for everyone. ?night=0 opens the plain
// version: a way out on a phone that cannot keep up.
export const nightEnabled = new URLSearchParams(location.search).get('night') !== '0';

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
  const buttons = [false, true].map((night) => {
    const button = document.createElement('button');
    button.type = 'button';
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
  localize(() => {
    group.setAttribute('aria-label', t('nightSwitch'));
    buttons.forEach((button, index) => (button.textContent = t(index ? 'night' : 'day')));
  });
  group.append(...buttons);
  return group;
}

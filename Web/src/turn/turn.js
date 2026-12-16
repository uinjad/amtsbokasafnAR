// Turning the exhibit with two round buttons, shared by the AR and house pages.
import { localize, t } from '../i18n/index.js';
import './turn.css';

const STEP = Math.PI / 4; // one tap
const HOLD_SPEED = 0.8; // radians per second while a button is held
const HOLD_DELAY_MS = 320;
const SETTLE = 0.1; // time constant in seconds: a step takes about 0.4 s

/**
 * The angle of the exhibit, in radians; 0 shows the front, more turns the front
 * to the right. `step(seconds)` moves it on and returns false at rest; `onStart`
 * runs when there is something to move.
 */
export function createTurner(onStart = () => {}) {
  const still = matchMedia('(prefers-reduced-motion: reduce)');
  let angle = 0;
  let goal = 0;
  let holding = 0;
  return {
    get angle() {
      return angle;
    },
    tap(direction) {
      goal += direction * STEP; // quick taps add up
      onStart();
    },
    hold(direction) {
      if (still.matches) return; // only steps, without movement
      holding = direction;
      if (direction) onStart();
    },
    reset() {
      angle = 0;
      goal = 0;
      holding = 0;
    },
    step(seconds) {
      if (!holding && angle === goal) return false;
      goal += holding * HOLD_SPEED * seconds;
      angle += (goal - angle) * (still.matches ? 1 : 1 - Math.exp(-seconds / SETTLE));
      if (Math.abs(goal - angle) < 0.001) angle = goal;
      return true;
    },
  };
}

const ARROW = {
  '-1': 'M14.5 5.5 8 12l6.5 6.5',
  1: 'M9.5 5.5 16 12l-6.5 6.5',
};

// Returns the left and the right button.
export function createTurnButtons(turner) {
  return [-1, 1].map((direction) => {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = `turn-button ${direction < 0 ? 'is-left' : 'is-right'}`;
    button.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${ARROW[direction]}"/></svg>`;
    localize(() => button.setAttribute('aria-label', t(direction < 0 ? 'turnLeft' : 'turnRight')));

    let timer = null;
    let held = false;
    button.addEventListener('pointerdown', (event) => {
      event.stopPropagation(); // not a drag of the model
      held = false;
      timer = setTimeout(() => {
        held = true;
        turner.hold(direction);
      }, HOLD_DELAY_MS);
    });
    const release = () => {
      clearTimeout(timer);
      turner.hold(0);
    };
    for (const end of ['pointerup', 'pointercancel', 'pointerleave']) button.addEventListener(end, release);
    button.addEventListener('contextmenu', (event) => event.preventDefault()); // long press
    // `click` also comes from a keyboard or a screen reader.
    button.addEventListener('click', () => {
      if (!held) turner.tap(direction);
      held = false;
    });
    return button;
  });
}

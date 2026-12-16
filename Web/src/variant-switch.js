import { variantLabel, variantsOf } from './data/houses.js';
import { localize, t } from './i18n/index.js';

/**
 * Buttons that switch between the states of one building, e.g. "1968 | 2004".
 * `load(house)` returns a promise for everything the state needs; `show(house)`
 * then swaps it in. A slow load never overrides a later choice, and a failed one
 * leaves the current state. Returns null for a house without variants.
 */
export function createVariantSwitch(current, { load, show }) {
  const variants = variantsOf(current);
  if (variants.length === 0) return null;

  const group = document.createElement('div');
  group.className = 'variant-switch';
  group.setAttribute('role', 'group');
  localize(() => group.setAttribute('aria-label', t('variantSwitch')));

  const buttons = new Map();
  let shown = current;
  let wanted = current;

  function update() {
    for (const [house, button] of buttons) {
      button.setAttribute('aria-pressed', String(house === shown));
    }
    group.setAttribute('aria-busy', String(wanted !== shown));
  }

  async function select(house) {
    wanted = house;
    update();
    try {
      if (house !== shown) await load(house);
      if (wanted !== house || house === shown) return;
      show(house);
      shown = house;
    } catch (error) {
      console.error(`Variant ${house.id} failed to load`, error);
      if (wanted === house) wanted = shown; // a new tap tries again
    } finally {
      update();
    }
  }

  for (const house of variants) {
    const button = document.createElement('button');
    button.type = 'button';
    button.dataset.house = house.id;
    button.textContent = variantLabel(house);
    button.addEventListener('click', () => select(house));
    buttons.set(house, button);
    group.append(button);
  }
  update();
  return group;
}

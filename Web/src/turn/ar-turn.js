// Turning in AR: turns the table of the exhibit in view and keeps the buttons
// beside it on the screen.
import { Vector3 } from 'three';
import { turnTable } from '../ar/placement.js';
import { tableMode } from '../table/mode.js';
import { createTurnButtons, createTurner } from './turn.js';

const SIZE = 46;
const MOVE_PX = 24; // smaller moves of the picture leave the buttons in place

export function createArTurn({ container, camera }) {
  const turner = createTurner();
  const buttons = createTurnButtons(turner);
  const view = container.parentElement;
  const bottom = view.querySelector('.ar-bottom');
  view.append(...buttons);
  for (const button of buttons) button.hidden = true;

  let shown = null; // exhibit in view
  let top = null;
  let wait = 0;
  const corner = new Vector3();

  // Level with the slab: below the house, above the text and the lower buttons.
  function place({ group, table }) {
    group.updateWorldMatrix(true, false);
    corner.set(0, 0, table.userData.front).applyMatrix4(group.matrixWorld).project(camera);
    const { top: shift } = container.getBoundingClientRect(); // raised by an open text
    const slab = shift + ((1 - corner.y) / 2) * container.clientHeight;
    const lowest = bottom.getBoundingClientRect().top - SIZE - 8;
    // On a table the house fills the width: the buttons stay low, near the thumbs.
    const wanted = tableMode ? Math.round(lowest) : Math.round(Math.max(72, Math.min(slab - SIZE, lowest)));
    if (top !== null && Math.abs(wanted - top) < MOVE_PX && top <= lowest) return;
    top = wanted;
    for (const button of buttons) button.style.transform = `translateY(${top}px)`;
  }

  return {
    // Once per frame. `exhibit`: { group, table } in view, or null.
    update(exhibit, seconds) {
      if (exhibit !== shown) {
        shown = exhibit;
        top = null;
        wait = 0;
        for (const button of buttons) button.hidden = !exhibit;
        turner.reset(); // found again: the front faces the visitor
        if (exhibit) turnTable(exhibit.table, 0);
      }
      if (!exhibit) return;
      if (turner.step(seconds)) turnTable(exhibit.table, turner.angle);
      wait -= seconds;
      if (wait > 0) return;
      wait = 0.2;
      place(exhibit);
    },
  };
}

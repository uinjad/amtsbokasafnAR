// Stories in AR: keeps the lights on the house and the text off it.
import { Vector3 } from 'three';
import { STAND, houseScale } from '../exhibit.js';
import { createTeller, storiesOf } from './teller.js';

const CLEARANCE_PX = 10; // between the slab and the text
const MAX_SHIFT = 0.36; // of the screen height

export function createArLights({ container, camera, onOpen, onFinish }) {
  const layer = document.createElement('div');
  layer.className = 'ar-lights';
  container.append(layer);
  const teller = createTeller({ onOpen, onFinish });
  const panel = document.querySelector('.ar-bottom');
  panel.prepend(teller.hint, teller.element);

  let house = null;
  let lights = []; // { button, position, normal }, in exhibit metres
  const world = new Vector3();
  const direction = new Vector3();

  function setHouse(newHouse) {
    if (house === newHouse) return;
    house = newHouse;
    const scale = houseScale(house);
    const buttons = teller.lights(house);
    layer.replaceChildren(...buttons);
    lights = storiesOf(house).map((story, index) => ({
      button: buttons[index],
      position: new Vector3(...story.at).multiplyScalar(scale).setY(story.at[1] * scale + STAND.height),
      normal: new Vector3(...story.normal),
      node: story.node,
    }));
  }

  // Screen position of `world`, in pixels of the container.
  function project() {
    world.project(camera);
    return [((world.x + 1) / 2) * container.clientWidth, ((1 - world.y) / 2) * container.clientHeight];
  }

  // Keep the whole touch target above the captions and switches. Project in
  // unshifted coordinates so moving the container does not feed back into this.
  let shift = 0;
  let wait = 0;
  function makeRoom(exhibit, seconds, lightBottom) {
    wait -= seconds;
    if (exhibit && wait > 0) return;
    wait = exhibit ? 0.15 : 0;
    let missing = 0;
    if (exhibit && teller.isOpen) {
      world.set(0, 0, exhibit.table.userData.front).applyMatrix4(exhibit.group.matrixWorld);
      const [, bottom] = project();
      lightBottom = Math.max(lightBottom, bottom);
    }
    if (lightBottom > 0) {
      missing = lightBottom + CLEARANCE_PX - panel.getBoundingClientRect().top;
      missing = Math.min(Math.max(0, missing), container.clientHeight * MAX_SHIFT);
      if (shift && missing > 0 && Math.abs(missing - shift) < 8) return; // tracking noise
    }
    if (missing === shift) return;
    shift = missing;
    container.classList.toggle('is-raised', shift > 0);
    container.style.transform = shift ? `translateY(${-Math.round(shift)}px)` : '';
  }

  return {
    close: teller.close,

    // Once per frame. `exhibit`: { group, table, house } in view, or null.
    update(exhibit, seconds) {
      let lightBottom = 0;
      if (exhibit) {
        const { table, house: shownHouse, exhibit: { roof } } = exhibit;
        setHouse(shownHouse);
        for (const { button, position, normal, node } of lights) {
          world.copy(position).applyMatrix4(table.matrixWorld);
          // The camera is in the origin. A side turned away hides its light.
          direction.copy(normal).transformDirection(table.matrixWorld);
          const isAway = roof?.way > 0 && roof.lifts(node);
          const visible = !isAway && direction.dot(world) < -0.12 * world.length();
          button.style.visibility = visible ? '' : 'hidden';
          if (!visible) continue;
          const [x, y] = project();
          if (x >= 0 && x < container.clientWidth && y >= 0 && y < container.clientHeight) {
            lightBottom = Math.max(lightBottom, y + button.offsetHeight / 2);
          }
          button.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`;
        }
      } else if (teller.isOpen) {
        teller.close();
      }
      const hasLight = lightBottom > 0;
      if (teller.hint.isConnected && teller.hint.hidden === hasLight) teller.hint.hidden = !hasLight;
      layer.style.visibility = exhibit ? '' : 'hidden';
      for (const { button } of exhibit ? [] : lights) button.style.visibility = 'hidden';
      makeRoom(exhibit, seconds, lightBottom);
    },
  };
}

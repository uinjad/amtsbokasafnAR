// Where and how large the exhibit stands on a picture that lies on a table.
//
// Anchor space as in ar/placement.js: the picture is the XY plane, 1 unit wide, Z
// points out of it. Here Z is up, and the front of the house faces the lower edge.
// Inside the exhibit the metres of exhibit.js stay, so night, smoke and lights
// work with the same numbers.
import { Box3, BoxGeometry, Mesh } from 'three';
import { STAND } from '../exhibit.js';

const BUILDING_WIDTH = 1.05; // of the building itself, in picture widths
const THICKNESS = 0.018; // of the slab, in exhibit metres like the rest
const MARGIN = 0.012; // slab around the grounds of the house
const PLAQUE = { scale: 0.55, gap: 0.006, back: 0.329, depth: 0.133, bottom: 0.04 };

// `model`: the house, already scaled to exhibit metres. All states of a building
// share the scale, so the older one is smaller in the same place.
export function createTableLayout(house, model) {
  const grounds = new Box3().setFromObject(model);
  const plaqueBack = grounds.max.z + PLAQUE.gap;
  const half = Math.max(-grounds.min.x, grounds.max.x) + MARGIN;
  const back = -grounds.min.z + MARGIN;
  const front = plaqueBack + PLAQUE.depth * PLAQUE.scale + MARGIN;
  const scale = (BUILDING_WIDTH * house.scaleDenominator) / house.buildingWidth;

  return {
    // A thin slab in place of the two marble steps; the label stays, smaller.
    furnish(table, stand) {
      const step = stand.getObjectByName('Step');
      const slab = new Mesh(new BoxGeometry(2 * half, THICKNESS, front + back), step.material);
      slab.position.set(0, STAND.height - THICKNESS / 2, (front - back) / 2);
      for (const name of ['Slab', 'Step']) stand.getObjectByName(name).visible = false;
      this.placePlaque(stand);
      table.add(slab);
      table.userData.flat = { half, back, front };
    },

    placePlaque(object) {
      object.scale.setScalar(PLAQUE.scale);
      object.position.set(
        0,
        STAND.height - PLAQUE.bottom * PLAQUE.scale,
        plaqueBack - PLAQUE.back * PLAQUE.scale,
      );
    },

    // The slab lies on the picture; the centre of the house stays on its centre.
    place(group, zoom = 1) {
      group.rotation.x = Math.PI / 2;
      group.scale.setScalar(scale * zoom);
      group.position.set(0, 0, -(STAND.height - THICKNESS) * scale * zoom);
    },
  };
}

// Turns around the centre of the picture. Nothing stands behind, so the slab
// needs no step forward; only the front edge is kept for the lower buttons.
export function turnFlat(table, angle) {
  const { half, back, front } = table.userData.flat;
  const sin = Math.sin(angle);
  const cos = Math.cos(angle);
  table.rotation.y = angle;
  table.userData.front = Math.abs(sin) * half + Math.max(cos * front, -cos * back);
}

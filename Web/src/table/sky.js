// The aurora of table mode. The visitor looks down on the house, so the light
// hangs lower, leans back and always stands behind the house as seen from the phone.
import { Matrix4, Vector3 } from 'three';
import { createAurora } from '../night/aurora.js';

const BOTTOM = 0.3; // exhibit metres, before it leans back
const LEAN = 0.45; // radians
const TURN_SECONDS = 0.4;

export function createTableSky(still) {
  const aurora = createAurora(BOTTOM, still);
  const { group } = aurora;
  const toExhibit = new Matrix4();
  const eye = new Vector3();
  group.rotation.order = 'YXZ';
  group.rotation.x = -LEAN;
  return {
    group,
    update(level, seconds) {
      aurora.update(level, seconds);
      if (!group.visible || !group.parent) return;
      // The camera is in the origin of the scene.
      eye.set(0, 0, 0).applyMatrix4(toExhibit.copy(group.parent.matrixWorld).invert());
      const wanted = Math.atan2(eye.x, eye.z);
      const turn = Math.atan2(Math.sin(wanted - group.rotation.y), Math.cos(wanted - group.rotation.y));
      group.rotation.y += turn * (1 - Math.exp(-seconds / TURN_SECONDS));
    },
  };
}

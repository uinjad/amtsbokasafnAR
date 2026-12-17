// Keeps the exhibits of table mode on their pictures: smooth movement, and a short
// wait before an exhibit disappears when the picture is lost.
import { Group, Quaternion, Vector3 } from 'three';
import { createPinch } from './pinch.js';
import { createSmoother } from './smoothing.js';

const HOLD_SECONDS = 2; // the exhibit stays where it was
const FADE_SECONDS = 0.45; // then it fades
const GAP_SECONDS = 0.6; // tolerate slow tracking and dropped video frames

/**
 * `places`: Map from target index to { pose, house, exhibit }. `onPose` goes to
 * TableCamera. `onFound(house)`, `onLost()` follow what the visitor sees, not
 * every missed camera frame.
 */
export function createFollower({ scene, canvas, view, onFound, onLost }) {
  const places = new Map();
  const smoother = createSmoother();
  const position = new Vector3();
  const rotation = new Quaternion();
  const scale = new Vector3();
  let current = null;
  let seenAt = 0;

  const pinch = createPinch(view, (zoom) => {
    for (const { exhibit } of places.values()) exhibit?.layout.place(exhibit.group, zoom);
  });

  function leave() {
    const { roof } = current.exhibit ?? {};
    roof?.reset();
    roof?.controls.close();
    current.pose.visible = false;
    current = null;
    smoother.clear();
    pinch.reset();
  }

  return {
    add(index, house) {
      const pose = new Group();
      pose.visible = false;
      pose.matrixAutoUpdate = false;
      scene.add(pose);
      const place = { pose, house, exhibit: null };
      places.set(index, place);
      return place;
    },

    onPose(index, measuredPosition, measuredRotation, width) {
      const now = performance.now() / 1000;
      const place = places.get(index);
      if (!place) return;
      // Discard invalid poses before switching exhibits or taking log(-z).
      const norm = measuredRotation.lengthSq();
      if (measuredPosition.z >= 0 || !Number.isFinite(measuredPosition.lengthSq())) return;
      if (!Number.isFinite(norm) || norm === 0 || !Number.isFinite(width) || width <= 0) return;
      const isNew = place !== current;
      if (isNew) {
        if (current) leave();
        current = place;
        smoother.clear();
      }
      smoother.measure(measuredPosition, measuredRotation, now, now - seenAt > GAP_SECONDS);
      scale.setScalar(width);
      seenAt = now;
      if (isNew) onFound(place.house);
    },

    // Once per drawn frame, before everything that asks which exhibit is in view.
    update(seconds) {
      if (!current) return;
      const missing = performance.now() / 1000 - seenAt - HOLD_SECONDS;
      const opacity = 1 - Math.min(1, Math.max(0, missing / FADE_SECONDS));
      canvas.style.opacity = opacity === 1 ? '' : opacity;
      if (opacity === 0) {
        leave();
        onLost();
        return;
      }
      smoother.sample(seconds, position, rotation);
      current.pose.matrix.compose(position, rotation, scale);
      current.pose.matrixWorldNeedsUpdate = true;
      current.pose.visible = true;
    },
  };
}

// Smooths the pose of the picture: strongly at rest, hardly at all while it moves.
//
// Works on what the eye sees: the direction to the picture, its distance (both
// relative, so the numbers suit every size on the screen) and its rotation. A
// measurement arrives at an uneven rate; `sample` runs every drawn frame.
import { Quaternion, Vector3 } from 'three';

// Displacements, independent of camera frame rate. Side is in focal lengths,
// depth is a log ratio and turn is approximately radians.
const SIDE = { quiet: 0.004, follow: 0.017 };
const DEPTH = { quiet: 0.013, follow: 0.055 };
const TURN = { quiet: 0.045, follow: 0.16 };
const REST_HZ = 0.35;
const FOLLOW_HZ = 10;

const FRAME_SECONDS = 0.035; // spreads the step between two measurements
const JOIN_SECONDS = 0.11; // the same after the picture was lost and found again

const share = (hertz, seconds) => 1 - Math.exp(-2 * Math.PI * hertz * seconds);
const ramp = (x) => {
  const t = Math.min(1, Math.max(0, x));
  return t * t * (3 - 2 * t);
};

// Only open up for displacement shared by two measurements. A velocity
// estimate from one noisy frame used to amplify that noise on fast cameras.
function createFilter({ quiet, follow }, size) {
  const goal = new Array(size).fill(0);
  const previousDelta = new Array(size).fill(0);
  const last = new Array(size).fill(0);
  const previousStep = new Array(size).fill(0);
  let noise = 0;
  let moving = 0;
  return {
    goal,
    reset(values) {
      moving = 0;
      noise = 0;
      for (let i = 0; i < size; i += 1) {
        last[i] = values[i];
        previousStep[i] = 0;
        goal[i] = values[i];
        previousDelta[i] = 0;
      }
    },
    add(values, seconds) {
      let squared = 0;
      let dot = 0;
      let stepDot = 0;
      for (let i = 0; i < size; i += 1) {
        const step = values[i] - last[i];
        stepDot += step * previousStep[i];
        previousStep[i] = step;
        last[i] = values[i];
        const delta = values[i] - goal[i];
        squared += delta * delta;
        dot += delta * previousDelta[i];
        previousDelta[i] = delta;
      }
      const distance = Math.sqrt(squared);
      // Successive steps in opposite directions estimate the shake on this
      // camera. Widen the quiet zone briefly, separately for each channel.
      const reversal = Math.sqrt(Math.max(0, -stepDot));
      noise = Math.max(noise * Math.exp(-seconds / 0.45), Math.min(follow, reversal));
      // Release gradually so catching up never looks like a sudden stop.
      moving *= Math.exp(-seconds / 0.09);
      if (distance < quiet * 0.2) return;
      // Project the previous offset onto the current direction. A lone large
      // jump must be confirmed before it can displace the exhibit.
      const shared = Math.min(distance, Math.max(0, dot / distance));
      if (distance > 2 * follow + 2 * shared) return;
      moving = Math.max(moving, ramp((shared - quiet - 0.75 * noise) / (follow - quiet)));
      const gain = share(REST_HZ + (FOLLOW_HZ - REST_HZ) * moving, seconds);
      for (let i = 0; i < size; i += 1) {
        goal[i] += (values[i] - goal[i]) * gain;
      }
    },
  };
}

export function createSmoother() {
  const side = createFilter(SIDE, 2);
  const depth = createFilter(DEPTH, 1);
  const turn = createFilter(TURN, 4);
  const shown = { side: [0, 0], depth: 0, rotation: new Quaternion() };
  const wanted = new Quaternion();
  const measured = new Quaternion();
  let measuredAt = null;
  let joining = 0; // 1 right after the picture was found again, then down to 0

  return {
    clear() {
      measuredAt = null;
    },

    // `position` is in camera space, in front of the camera (negative z).
    measure(position, rotation, now, isNewStart = false) {
      const sides = [position.x / -position.z, position.y / -position.z];
      const depths = [Math.log(-position.z)];
      measured.copy(rotation).normalize();
      // q and -q are the same rotation: keep to the side of the last one. Doubled,
      // the numbers are radians.
      if (measuredAt !== null && measured.dot(wanted) < 0) measured.set(-measured.x, -measured.y, -measured.z, -measured.w);
      const turns = measured.toArray().map((value) => 2 * value);
      if (measuredAt === null || isNewStart) {
        side.reset(sides);
        depth.reset(depths);
        turn.reset(turns);
        joining = measuredAt === null ? 0 : 1;
        if (measuredAt === null) {
          shown.side = sides;
          [shown.depth] = depths;
          shown.rotation.copy(measured);
        }
      } else {
        const seconds = Math.min(0.2, Math.max(0.005, now - measuredAt));
        side.add(sides, seconds);
        depth.add(depths, seconds);
        turn.add(turns, seconds);
      }
      wanted.fromArray(turn.goal).normalize();
      measuredAt = now;
    },

    // Moves on to the next drawn frame and writes the pose.
    sample(seconds, position = new Vector3(), rotation = new Quaternion()) {
      joining = Math.max(0, joining - seconds / 0.5);
      const time = FRAME_SECONDS + (JOIN_SECONDS - FRAME_SECONDS) * joining;
      const part = 1 - Math.exp(-seconds / time);
      for (let i = 0; i < 2; i += 1) shown.side[i] += (side.goal[i] - shown.side[i]) * part;
      shown.depth += (depth.goal[0] - shown.depth) * part;
      shown.rotation.slerp(wanted, part);
      const distance = Math.exp(shown.depth);
      position.set(shown.side[0] * distance, shown.side[1] * distance, -distance);
      rotation.copy(shown.rotation);
    },
  };
}

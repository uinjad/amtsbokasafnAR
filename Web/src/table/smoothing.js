// Smooths the pose of the picture: strongly at rest, hardly at all while it moves.
//
// Works on what the eye sees: the direction to the picture, its distance (both
// relative, so the numbers suit every size on the screen) and its rotation. A
// measurement arrives 15-30 times a second, `sample` is called for every drawn
// frame. The speed tells rest from movement: a trembling hand goes to and fro and
// has almost none, a moving phone has it at once.
import { Quaternion, Vector3 } from 'three';

// `rest`: cutoff in Hz when still. From `slow` to `fast` (units per second) the
// filter opens up to FOLLOW_HZ.
const SIDE = { rest: 0.8, slow: 0.012, fast: 0.05 };
const DEPTH = { rest: 0.5, slow: 0.03, fast: 0.12 };
const TURN = { rest: 0.5, slow: 0.06, fast: 0.3 };
const FOLLOW_HZ = 22; // cutoff while moving
const SPEED_HZ = 1.4; // smoothing of the speed itself
const LEAD_SECONDS = 0.035; // moving: shown this much ahead, against the delay

const FRAME_SECONDS = 0.02; // spreads the step between two measurements
const JOIN_SECONDS = 0.11; // the same after the picture was lost and found again

const share = (hertz, seconds) => 1 - Math.exp(-2 * Math.PI * hertz * seconds);
const ramp = (x) => {
  const t = Math.min(1, Math.max(0, x));
  return t * t * (3 - 2 * t);
};

// A filter for a vector of numbers. `goal` is the filtered value, `ahead` the same
// moved on by its speed.
function createFilter({ rest, slow, fast }, size) {
  const goal = new Array(size).fill(0);
  const ahead = new Array(size).fill(0);
  const last = new Array(size).fill(0);
  const speed = new Array(size).fill(0);
  return {
    ahead,
    reset(values) {
      for (let i = 0; i < size; i += 1) {
        goal[i] = values[i];
        ahead[i] = values[i];
        last[i] = values[i];
        speed[i] = 0;
      }
    },
    add(values, seconds) {
      const part = share(SPEED_HZ, seconds);
      for (let i = 0; i < size; i += 1) {
        speed[i] += ((values[i] - last[i]) / seconds - speed[i]) * part;
        last[i] = values[i];
      }
      const moving = ramp((Math.hypot(...speed) - slow) / (fast - slow));
      const gain = share(rest + (FOLLOW_HZ - rest) * moving, seconds);
      for (let i = 0; i < size; i += 1) {
        goal[i] += (values[i] - goal[i]) * gain;
        ahead[i] = goal[i] + speed[i] * LEAD_SECONDS * moving;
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
      measured.copy(rotation);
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
      wanted.fromArray(turn.ahead).normalize();
      measuredAt = now;
    },

    // Moves on to the next drawn frame and writes the pose.
    sample(seconds, position = new Vector3(), rotation = new Quaternion()) {
      joining = Math.max(0, joining - seconds / 0.5);
      const time = FRAME_SECONDS + (JOIN_SECONDS - FRAME_SECONDS) * joining;
      const part = 1 - Math.exp(-seconds / time);
      shown.side = shown.side.map((value, i) => value + (side.ahead[i] - value) * part);
      shown.depth += (depth.ahead[0] - shown.depth) * part;
      shown.rotation.slerp(wanted, part);
      const distance = Math.exp(shown.depth);
      position.set(shown.side[0] * distance, shown.side[1] * distance, -distance);
      rotation.copy(shown.rotation);
    },
  };
}

// Replay the same pose errors at different tracking rates, with a 60 Hz display.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { Quaternion, Vector3 } from 'three';
import { createSmoother } from '../src/table/smoothing.js';

const up = new Vector3(0, 1, 0);
const origin = new Quaternion();

for (const hz of [5, 10, 15, 30, 60]) {
  test(`steady picture, outlier and pan at ${hz} Hz`, () => {
    const filter = createSmoother();
    const p = new Vector3();
    const q = new Quaternion();
    function frame(i, side, depth, turn) {
      if (i % (60 / hz) === 0) {
        p.set(side * depth, 0, -depth);
        q.setFromAxisAngle(up, turn);
        filter.measure(p, q, i / 60);
      }
      filter.sample(1 / 60, p, q);
    }

    frame(0, 0, 2, 0);
    for (let i = 1; i <= 120; i++) {
      const sign = Math.floor(i * hz / 60) % 2 ? -1 : 1;
      frame(i, 0.005 * sign, 2 + 0.03 * sign, 0.06 * sign);
      assert.ok(Math.abs(p.x / p.z) < 0.002);
      assert.ok(Math.abs(p.z + 2) < 0.012);
      assert.ok(q.angleTo(origin) < 0.024);
    }
    for (let i = 121; i < 180; i++) {
      if (i === 132) frame(i, 0.08, 2.4, 0.7);
      else frame(i, 0, 2, 0);
      assert.ok(Math.abs(p.x / p.z) < 0.002 && Math.abs(p.z + 2) < 0.012);
      assert.ok(q.angleTo(origin) < 0.024);
    }

    for (let i = 180; i <= 270; i++) {
      const progress = Math.min(1, (i - 180) / 60);
      frame(i, 0.25 * progress, 2 + 0.5 * progress, 0.6 * progress);
      assert.ok(p.x / -p.z <= 0.25 * progress + 0.002);
      if (i === 225) assert.ok(p.x / -p.z > 0.1875 - 0.25 * (1 / hz + 0.08));
    }
    assert.ok(Math.abs(p.x / -p.z - 0.25) < 0.003);
    assert.ok(Math.abs(p.z + 2.5) < 0.02);
    assert.ok(q.angleTo(new Quaternion().setFromAxisAngle(up, 0.6)) < 0.025);
  });
}

test('strong irregular tremor at 30 Hz, followed by deliberate movement', () => {
  const filter = createSmoother();
  const p = new Vector3(0, 0, -2);
  const q = new Quaternion();
  let seed = 1324;
  function jitter() {
    seed = (seed * 16807) % 2147483647;
    return 2 * seed / 2147483647 - 1;
  }
  let squared = 0;
  for (let i = 0; i < 180; i++) {
    const depth = 2 * Math.exp(0.045 * jitter());
    p.set(0.015 * jitter() * depth, 0.012 * jitter() * depth, -depth);
    q.setFromAxisAngle(up, 0.18 * jitter());
    filter.measure(p, q, i / 30);
    filter.sample(1 / 30, p, q);
    if (i >= 60) squared += (600 * p.x / p.z) ** 2;
  }
  assert.ok(Math.sqrt(squared / 120) < 1.5, 'RMS drift at 600 px focal length');
  for (let i = 180; i < 190; i++) {
    filter.measure(new Vector3(0.4, 0, -2), origin, i / 30);
    filter.sample(1 / 30, p, q);
  }
  assert.ok(Math.abs(p.x - 0.4) < 0.01);
});

test('equivalent rotations, reacquisition and a different picture', () => {
  const filter = createSmoother();
  const p = new Vector3(0, 0, -2);
  const q = new Quaternion();
  filter.measure(p, origin, 0);
  filter.measure(p, new Quaternion(0, 0, 0, -1), 0.1);
  filter.sample(0.1, p, q);
  assert.ok(q.angleTo(origin) < 1e-6);
  filter.measure(new Vector3(1, 0, -2), origin, 1, true);
  filter.sample(1 / 60, p, q);
  assert.ok(p.x > 0 && p.x < 0.25);
  filter.clear();
  filter.measure(new Vector3(-1, 0, -2), origin, 1.1);
  filter.sample(1 / 60, p, q);
  assert.equal(p.x, -1);
});

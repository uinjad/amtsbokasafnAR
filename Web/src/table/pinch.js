// Two fingers make the exhibit larger, a double tap brings back its size.
const MAX_ZOOM = 3;
const DOUBLE_TAP_MS = 320;
const TAP_PX = 24;

// `onZoom(zoom)` runs on every change, from 1 to MAX_ZOOM.
export function createPinch(view, onZoom) {
  const fingers = new Map();
  let zoom = 1;
  let start = null; // { distance, zoom } of the two fingers
  let down = null; // first finger, while it can still be a tap
  let lastTap = null;

  view.style.touchAction = 'none'; // the page itself does not scroll or zoom
  // Safari on iPhone ignores touch-action for its own pinch.
  for (const type of ['gesturestart', 'gesturechange']) {
    document.addEventListener(type, (event) => event.preventDefault());
  }
  view.addEventListener(
    'touchmove',
    (event) => {
      if (event.touches.length > 1) event.preventDefault();
    },
    { passive: false },
  );

  function set(value) {
    const next = Math.min(MAX_ZOOM, Math.max(1, value));
    if (next === zoom) return;
    zoom = next;
    onZoom(zoom);
  }

  function distance() {
    const [a, b] = fingers.values();
    return Math.hypot(a.x - b.x, a.y - b.y);
  }

  view.addEventListener('pointerdown', (event) => {
    if (event.pointerType === 'mouse') return;
    if (event.isPrimary) fingers.clear(); // a finger lifted outside the page
    fingers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    const onControl = event.target.closest('button, a, .story');
    down = fingers.size === 1 && !onControl ? { x: event.clientX, y: event.clientY } : null;
    start = fingers.size === 2 ? { distance: distance(), zoom } : null;
  });
  view.addEventListener('pointermove', (event) => {
    if (!fingers.has(event.pointerId)) return;
    fingers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    if (start) set((start.zoom * distance()) / start.distance);
  });
  view.addEventListener('pointerup', (event) => {
    fingers.delete(event.pointerId);
    start = null;
    if (!down || Math.hypot(event.clientX - down.x, event.clientY - down.y) > TAP_PX) return;
    const tap = { ...down, time: event.timeStamp };
    down = null;
    const isSecond =
      lastTap &&
      tap.time - lastTap.time < DOUBLE_TAP_MS &&
      Math.hypot(tap.x - lastTap.x, tap.y - lastTap.y) < 2 * TAP_PX;
    lastTap = isSecond ? null : tap;
    if (isSecond) set(1);
  });
  view.addEventListener('pointercancel', (event) => {
    fingers.delete(event.pointerId);
    start = null;
    down = null;
  });

  return { reset: () => set(1) };
}

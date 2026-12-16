// All numbers that decide where the exhibit stands in front of an image.
//
// Anchor space (MindAR): the image lies in the XY plane, centred on the origin,
// 1 unit wide and `aspect` (height / width) units tall. Y points up, Z points
// out of the image towards the visitor.
import { STAND } from '../exhibit.js';

export const PLACEMENT = {
  // Width of the slab in image widths. The house is narrower than the slab, so
  // it fits inside the image even though it stands closer to the visitor. The slab, not the
  // model, sets the size: all houses and both states of one building share it,
  // whatever their mesh bounds.
  standWidth: 0.7,
  // Free space between the image and the back edge of the slab, in image widths:
  // close to the image, but the slab never cuts through it.
  standGap: 0.03,
};

// Scale and position of the whole exhibit (metres, origin: house centre at the
// bottom of the slab). The slab lies level with the bottom edge of the image.
export function placeExhibit(exhibit, aspect) {
  const scale = PLACEMENT.standWidth / STAND.width;
  exhibit.scale.setScalar(scale);
  exhibit.position.set(0, -aspect / 2, PLACEMENT.standGap + STAND.back * scale);
}

// MindAR tracking settings, a One Euro filter on the anchor pose (MindAR docs,
// "Tracking Config"). MindAR measures time in milliseconds, so filterMinCF 0.001
// means a 1 Hz cutoff at rest. Lower filterMinCF means less jitter; higher
// filterBeta means less lag while the phone moves. Tried on an iPhone:
// 0.001 / 1000 (library defaults) and 0.001 / 0.01 jittered. 0.0001 / 0.001 are
// the values the docs recommend against jitter; the model follows more slowly.
export const TRACKING = {
  imageTargetSrc: 'targets/targets.mind', // compiled from Print/Demo/*-photo.jpg
  maxTrack: 1,
  filterMinCF: 0.0001,
  filterBeta: 0.001,
};

// Lets the filter be compared on a phone without a new build:
// ar.html?cf=0.0003&beta=0.003. Missing or invalid values keep the defaults.
export function trackingSettings(search = location.search) {
  const params = new URLSearchParams(search);
  const positive = (name, fallback) => {
    const value = Number(params.get(name));
    return Number.isFinite(value) && value > 0 ? value : fallback;
  };
  return {
    ...TRACKING,
    filterMinCF: positive('cf', TRACKING.filterMinCF),
    filterBeta: positive('beta', TRACKING.filterBeta),
  };
}

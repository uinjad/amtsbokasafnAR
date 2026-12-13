// All numbers that decide where the exhibit stands in front of a painting.
//
// Anchor space (MindAR): the painting lies in the XY plane, centred on the
// origin, 1 unit wide and `aspect` (height / width) units tall. Y points up,
// Z points out of the painting towards the visitor.
export const PLACEMENT = {
  // Width of the house as a share of the painting width.
  houseWidth: 0.5,
  // The stand base sits on the bottom edge of the painting (y = -aspect / 2),
  // this far in front of it, in painting widths.
  standOffsetZ: 0.25,
  // Same proportions as on house.html (see HOUSE_SCALE and STAND_HEIGHT in
  // src/pages/house.js): the house is shown at 1:16 on a 0.9 m pedestal,
  // then the whole exhibit is scaled to fit `houseWidth`.
  houseScale: 1 / 16,
  standTop: 0.9,
};

// MindAR tracking settings, a One Euro filter on the anchor pose (MindAR docs,
// "Tracking Config"). MindAR measures time in milliseconds, so filterMinCF 0.001
// means a 1 Hz cutoff at rest. Lower filterMinCF means less jitter; higher
// filterBeta means less lag while the phone moves. Tried on an iPhone:
// 0.001 / 1000 (library defaults) jittered, 0.0001 / 0.001 lagged badly.
export const TRACKING = {
  imageTargetSrc: 'targets/test.mind', // temporary test target, see Architecture.md
  maxTrack: 1,
  filterMinCF: 0.001,
  filterBeta: 0.01,
};

export const STAND_MODEL = 'models/stand.glb';

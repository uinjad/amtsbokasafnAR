// Museum-exhibit sizes shared by the house page and the AR page, in metres.
// The numbers describe public/models/stand.glb (Blender/Scripts/make_stand.py):
// a marble slab with a step, whose origin is the house centre at the bottom of the slab.
// The drawing on the label is a model of its own (`plaque` in buildings.json), in
// the same coordinates (Blender/Scripts/make_plaque.py).
export const STAND = {
  model: 'models/stand.glb',
  width: 0.94,
  height: 0.1, // top of the upper step, where the house base stands
  back: 0.32, // from the origin to the back edge; the front is deeper (label)
  front: 0.48, // to the front edge
  plaqueMesh: 'Plaque_Face', // blank sheet of the label, UV 0-1
  plaqueAspect: 0.588 / 0.133,
};

// Scale of the house on the stand: 1:16 for a small house, 1:80 for the library.
export function houseScale(house) {
  return 1 / house.scaleDenominator;
}

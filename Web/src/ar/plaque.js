import { CanvasTexture, SRGBColorSpace } from 'three';
import { plaqueLines } from '../data/houses.js';
import { STAND } from '../exhibit.js';

const WIDTH = 1280;
const HEIGHT = Math.round(WIDTH / STAND.plaqueAspect);
const MARGIN = 40;
const TEXT_COLOR = '#1d1408'; // dark, like ink
const FONT = 'system-ui, sans-serif'; // system font: nothing to download

// Typed text for a house without a drawn plaque (`plaque` in buildings.json). `background` is the colour of the plaque material.
// Two lines, not three: the label is small and must be readable from a phone.
export function createPlaqueTexture(house, background) {
  const canvas = document.createElement('canvas');
  canvas.width = WIDTH;
  canvas.height = HEIGHT;
  const context = canvas.getContext('2d');
  context.fillStyle = background;
  context.fillRect(0, 0, WIDTH, HEIGHT);
  context.fillStyle = TEXT_COLOR;
  context.textAlign = 'center';
  context.textBaseline = 'middle';

  const { title, address, years } = plaqueLines(house);
  const lines = [
    { text: title, size: 150, weight: 600 },
    { text: [address, years].filter(Boolean).join(' · '), size: 94, weight: 500 },
  ];

  // Long titles shrink to the plaque width.
  for (const line of lines) {
    context.font = `${line.weight} ${line.size}px ${FONT}`;
    const fit = (WIDTH - 2 * MARGIN) / context.measureText(line.text).width;
    line.size *= Math.min(1, fit);
  }

  const spacing = 1.25;
  let y = (HEIGHT - lines.reduce((sum, line) => sum + line.size * spacing, 0)) / 2;
  for (const line of lines) {
    const height = line.size * spacing;
    context.font = `${line.weight} ${line.size}px ${FONT}`;
    context.fillText(line.text, WIDTH / 2, y + height / 2);
    y += height;
  }

  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  texture.flipY = false; // UVs follow the glTF convention
  return texture;
}

// Writes the printable QR codes as SVG to Print/QR/:
// entry.svg (ar.html) and <id>.svg (house.html?id=<id>) for every house.
// Usage: npm run qr -- <site base URL>
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import QRCode from 'qrcode';

const webRoot = resolve(import.meta.dirname, '..');
const outDir = resolve(webRoot, '../Print/QR');
const OPTIONS = { type: 'svg', errorCorrectionLevel: 'M', margin: 4 };

function fail(message) {
  console.error(message);
  process.exit(1);
}

const argument = process.argv[2];
if (!argument) fail('Usage: npm run qr -- <site base URL, e.g. https://user.github.io/repo/>');

let base;
try {
  base = new URL(argument.endsWith('/') ? argument : `${argument}/`);
} catch {
  fail(`Not a URL: ${argument}`);
}
if (base.protocol !== 'https:') fail('The base URL must start with https:// (phones open the camera only over HTTPS).');
if (base.search || base.hash) fail('The base URL must not contain "?" or "#".');

const houses = JSON.parse(readFileSync(resolve(webRoot, 'src/data/buildings.json'), 'utf8'));
if (houses.some((house) => house.id === 'entry')) fail('House id "entry" is reserved for the entry code.');

const codes = [
  ['entry', new URL('ar.html', base).href],
  ...houses.map((house) => [house.id, new URL(`house.html?id=${encodeURIComponent(house.id)}`, base).href]),
];

mkdirSync(outDir, { recursive: true });
for (const [name, url] of codes) {
  writeFileSync(resolve(outDir, `${name}.svg`), await QRCode.toString(url, OPTIONS));
  console.log(`${name}.svg  ${url}`);
}
console.log(`${codes.length} QR codes written to ${outDir}`);

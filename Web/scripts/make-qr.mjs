// Writes the single printable QR code (ar.html) as SVG to Print/QR/entry.svg.
// Usage: npm run qr -- <site base URL>
import { mkdirSync, writeFileSync } from 'node:fs';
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

const url = new URL('ar.html', base).href;

mkdirSync(outDir, { recursive: true });
writeFileSync(resolve(outDir, 'entry.svg'), await QRCode.toString(url, OPTIONS));
console.log(`entry.svg  ${url}`);
console.log(`1 QR code written to ${outDir}`);

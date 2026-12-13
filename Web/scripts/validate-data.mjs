// Validates src/data/buildings.json. Exits with code 1 on any error.
import { existsSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';

const root = resolve(import.meta.dirname, '..');
const dataFile = resolve(root, 'src/data/buildings.json');
const STRING_FIELDS = ['id', 'address', 'title', 'years', 'model', 'text'];
const ID_PATTERN = /^[a-z0-9-]+$/;

const errors = [];
const warnings = [];

let houses = [];
try {
  houses = JSON.parse(readFileSync(dataFile, 'utf8'));
  if (!Array.isArray(houses)) {
    errors.push('buildings.json must contain an array');
    houses = [];
  }
} catch (error) {
  errors.push(`cannot read buildings.json: ${error.message}`);
}

const ids = new Set();
const targets = new Set();

houses.forEach((house, index) => {
  if (house === null || typeof house !== 'object') {
    errors.push(`record #${index + 1}: not an object`);
    return;
  }
  const name = house.id || `record #${index + 1}`;

  for (const field of STRING_FIELDS) {
    if (typeof house[field] !== 'string' || house[field].trim() === '') {
      errors.push(`${name}: "${field}" must be a non-empty string`);
    }
  }
  if (typeof house.reconstructed !== 'boolean') {
    errors.push(`${name}: "reconstructed" must be true or false`);
  }

  if (typeof house.id === 'string') {
    if (!ID_PATTERN.test(house.id)) errors.push(`${name}: "id" must match ${ID_PATTERN}`);
    if (ids.has(house.id)) errors.push(`${name}: duplicate "id"`);
    ids.add(house.id);
  }

  const target = house.targetIndex;
  if (target !== null) {
    if (!Number.isInteger(target) || target < 0) {
      errors.push(`${name}: "targetIndex" must be a non-negative integer or null`);
    } else if (targets.has(target)) {
      errors.push(`${name}: duplicate "targetIndex" ${target}`);
    }
    targets.add(target);
  }

  if (typeof house.model === 'string' && !existsSync(resolve(root, 'public', house.model))) {
    warnings.push(`${name}: model file public/${house.model} not found`);
  }
});

for (const warning of warnings) console.warn(`WARN  ${warning}`);
for (const error of errors) console.error(`ERROR ${error}`);
console.log(`buildings.json: ${houses.length} records, ${errors.length} errors, ${warnings.length} warnings`);
process.exitCode = errors.length ? 1 : 0;

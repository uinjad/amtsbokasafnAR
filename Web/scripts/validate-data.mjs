// Validates src/data/buildings.json. Exits with code 1 on any error.
import { existsSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';

const root = resolve(import.meta.dirname, '..');
const dataFile = resolve(root, 'src/data/buildings.json');
const STRING_FIELDS = ['id', 'address', 'title', 'years', 'model', 'text'];
const PLACEHOLDER_MODEL = 'models/placeholder.glb';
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

  if (typeof house.scaleDenominator !== 'number' || !(house.scaleDenominator > 0)) {
    errors.push(`${name}: "scaleDenominator" must be a positive number`);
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
  if (house.plaque !== undefined) {
    if (typeof house.plaque !== 'string' || !existsSync(resolve(root, 'public', house.plaque))) {
      errors.push(`${name}: "plaque" must be an existing file in public/`);
    }
  }
});

// `variants`: states of one building that a visitor switches between. Both pages
// swap them in place, so every state must carry the same list and scale.
for (const house of houses) {
  if (house === null || typeof house !== 'object' || house.variants === undefined) continue;
  const { id: name, variants } = house;
  const isList = Array.isArray(variants) && variants.every((id) => typeof id === 'string');
  if (!isList || variants.length < 2 || new Set(variants).size !== variants.length) {
    errors.push(`${name}: "variants" must list at least two different ids`);
    continue;
  }
  if (!variants.includes(name)) errors.push(`${name}: "variants" must include the house itself`);
  if (!/^\d{4}/.test(house.years)) {
    errors.push(`${name}: "years" must start with a year, it is the variant button label`);
  }
  if (house.model === PLACEHOLDER_MODEL) errors.push(`${name}: a variant needs its own model`);
  for (const id of variants) {
    const other = houses.find((entry) => entry?.id === id);
    if (!other) {
      errors.push(`${name}: variant "${id}" does not exist`);
      continue;
    }
    if (JSON.stringify(other.variants) !== JSON.stringify(variants)) {
      errors.push(`${name}: variant "${id}" must have the same "variants" list`);
    }
    if (other.scaleDenominator !== house.scaleDenominator) {
      errors.push(`${name}: variant "${id}" must have the same "scaleDenominator"`);
    }
  }
}

for (const warning of warnings) console.warn(`WARN  ${warning}`);
for (const error of errors) console.error(`ERROR ${error}`);
console.log(`buildings.json: ${houses.length} records, ${errors.length} errors, ${warnings.length} warnings`);
process.exitCode = errors.length ? 1 : 0;

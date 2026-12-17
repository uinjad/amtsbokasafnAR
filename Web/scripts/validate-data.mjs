// Validates src/data/buildings.json. Exits with code 1 on any error.
import { existsSync, readFileSync, statSync } from 'node:fs';
import { resolve, sep } from 'node:path';
import { decode } from '@msgpack/msgpack'; // MindAR's existing .mind decoder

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

  // Width of the building without its grounds, in metres: sets the size in table mode.
  if (house.targetIndex !== null && !(Number.isFinite(house.buildingWidth) && house.buildingWidth > 0)) {
    errors.push(`${name}: "buildingWidth" must be a positive number for a house with a picture`);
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

// Both trackers use the same contiguous indices. The table tracker then repeats
// the pictures in the same order for the centre crops.
for (const [file, copies] of [['targets.mind', 1], ['table.mind', 2]]) {
  try {
    const { v, dataList } = decode(readFileSync(resolve(root, 'public/targets', file)));
    if (v !== 2 || !Array.isArray(dataList) || dataList.length !== targets.size * copies) {
      errors.push(`${file}: expected ${targets.size * copies} targets in MindAR format v2`);
      continue;
    }
    for (const index of targets) {
      if (index >= targets.size) errors.push(`${file}: targetIndex ${index} is outside the full picture list`);
    }
    for (const [index, target] of dataList.entries()) {
      if (!(target?.targetImage?.width > 0 && target.targetImage.height > 0 &&
          target.trackingData?.length && target.matchingData?.length)) {
        errors.push(`${file}: incomplete target ${index}`);
      }
    }
  } catch (error) {
    errors.push(`${file}: cannot read tracker: ${error.message}`);
  }
}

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

// Names and bounds of the nodes in a model, from the JSON part of the GLB.
function readNodes(path) {
  const file = readFileSync(resolve(root, 'public', path));
  const { nodes, meshes, accessors } = JSON.parse(file.subarray(20, 20 + file.readUInt32LE(12)));
  return new Map(
    nodes.map((node) => {
      const boxes = (meshes[node.mesh]?.primitives ?? []).map((part) => accessors[part.attributes.POSITION]);
      const move = node.translation ?? [0, 0, 0];
      const edge = (pick, key) => move.map((shift, i) => shift + pick(...boxes.map((box) => box[key][i])));
      // Bounds of a turned or scaled node would need its matrix: not checked.
      const plain = boxes.length > 0 && !node.rotation && !node.scale && !node.matrix;
      return [node.name, plain ? { min: edge(Math.min, 'min'), max: edge(Math.max, 'max') } : null];
    }),
  );
}

function isPublicGlb(model) {
  if (typeof model !== 'string' || !model.endsWith('.glb')) return false;
  const publicDir = resolve(root, 'public');
  const path = resolve(publicDir, model);
  if (!path.startsWith(publicDir + sep) || !statSync(path, { throwIfNoEntry: false })?.isFile()) return false;
  const file = readFileSync(path);
  return file.length >= 20 && file.toString('ascii', 0, 4) === 'glTF' &&
    file.readUInt32LE(4) === 2 && file.readUInt32LE(8) === file.length;
}

// `interior`: rooms under a roof that opens (table mode).
for (const house of houses) {
  const { id: name, interior } = house ?? {};
  if (!interior) continue;
  if (house.variants) errors.push(`${name}: "interior" is not supported together with "variants"`);
  if (!isPublicGlb(interior.model)) {
    errors.push(`${name}: "interior.model" must be a GLB file in public/`);
  }
  if (!Number.isFinite(interior.cut?.height) || interior.cut.height <= 0) {
    errors.push(`${name}: "interior.cut.height" must be a positive number`);
  }
  const used = new Set();
  for (const [key, list] of [['lift', interior.lift], ['cut.nodes', interior.cut?.nodes]]) {
    if (!Array.isArray(list) || !list.length || !list.every((s) => typeof s === 'string' && s.trim())) {
      errors.push(`${name}: "interior.${key}" must be a non-empty array of node names`);
      continue;
    }
    for (const node of list) {
      if (used.has(node)) errors.push(`${name}: duplicate interior node "${node}"`);
      used.add(node);
    }
  }
  try {
    const nodes = readNodes(house.model);
    for (const node of used) {
      if (!nodes.has(node)) errors.push(`${name}: interior node "${node}" is not in the model`);
    }
  } catch (error) {
    errors.push(`${name}: cannot check roof nodes: ${error.message}`);
  }
}

// Interface texts: both languages have the same keys, all filled in.
const [base, other] = ['is', 'en'].map((language) =>
  JSON.parse(readFileSync(resolve(root, `src/i18n/${language}.json`), 'utf8')),
);
for (const key of new Set([...Object.keys(base), ...Object.keys(other)])) {
  for (const [language, texts] of [['is', base], ['en', other]]) {
    if (typeof texts[key] !== 'string' || texts[key].trim() === '') errors.push(`${language}.json: "${key}" is missing`);
  }
}

// stories.json: texts bound to parts of a model, see src/data/schema.md.
const AT_TOLERANCE = 0.15; // metres
const isText = (value) => typeof value === 'string' && value.trim() !== '';
const isVector = (value) => Array.isArray(value) && value.length === 3 && value.every(Number.isFinite);
const LANGUAGES = ['is', 'en'];
function checkWords(name, entry, fields) {
  for (const language of LANGUAGES) {
    for (const field of fields) {
      if (!isText(entry[language]?.[field])) errors.push(`${name}: "${language}.${field}" must be a non-empty string`);
    }
  }
}
const stories = JSON.parse(readFileSync(resolve(root, 'src/data/stories.json'), 'utf8'));
const nodesOf = new Map();
for (const house of houses) {
  if ((!stories[house?.id] && !house?.chimney) || !existsSync(resolve(root, 'public', house.model))) continue;
  const nodes = readNodes(house.model);
  nodesOf.set(house.id, nodes);
  if (house.chimney !== undefined && !nodes.has(house.chimney)) {
    errors.push(`${house.id}: "chimney" node "${house.chimney}" is not in the model`);
  }
}
for (const [id, { stories: list, finale }] of Object.entries(stories)) {
  const nodes = nodesOf.get(id);
  if (!nodes) {
    errors.push(`stories.json: "${id}" is not a house with a model`);
    continue;
  }
  if (!Array.isArray(list) || list.length === 0) errors.push(`stories.json ${id}: no stories`);
  for (const [index, story] of (list ?? []).entries()) {
    const name = `stories.json ${id} #${index + 1}`;
    checkWords(name, story, ['title', 'text', 'reveal']);
    if (!isVector(story.normal) || !story.normal.some(Boolean)) errors.push(`${name}: "normal" must be a direction`);
    if (!isVector(story.at)) errors.push(`${name}: "at" must be three numbers`);
    if (!nodes.has(story.node)) {
      errors.push(`${name}: node "${story.node}" is not in the model`);
      continue;
    }
    const box = nodes.get(story.node);
    const outside = (value, i) => value < box.min[i] - AT_TOLERANCE || value > box.max[i] + AT_TOLERANCE;
    if (box && isVector(story.at) && story.at.some(outside)) {
      errors.push(`${name}: "at" lies outside the node "${story.node}"`);
    }
  }
  if (finale === undefined) continue;
  checkWords(`stories.json ${id} finale`, finale, ['text', 'reveal']);
  const variants = houses.find((house) => house.id === id).variants ?? [];
  if (finale.next !== undefined && !variants.includes(finale.next)) {
    errors.push(`stories.json ${id}: finale "next" must be another state of the house`);
  }
}

for (const warning of warnings) console.warn(`WARN  ${warning}`);
for (const error of errors) console.error(`ERROR ${error}`);
console.log(`buildings.json: ${houses.length} records, ${errors.length} errors, ${warnings.length} warnings`);
process.exitCode = errors.length ? 1 : 0;

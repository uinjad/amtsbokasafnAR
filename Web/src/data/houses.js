import houses from './buildings.json';
import { DRAFT_MARK } from '../i18n/index.js';

const PLACEHOLDER_MODEL = 'models/placeholder.glb';

export { houses };

export function findHouse(id) {
  return houses.find((house) => house.id === id);
}

// False while the record still uses the placeholder model.
export function isAvailable(house) {
  return house.model !== PLACEHOLDER_MODEL;
}

// States of the same building a visitor can switch between, or an empty list.
export function variantsOf(house) {
  return (house.variants ?? []).map(findHouse);
}

// "1968–2004" -> "1968". validate-data.mjs requires the year for every variant.
export function variantLabel(house) {
  return house.years.slice(0, 4);
}

// Draft texts are not approved yet, so visitors do not see them.
export function visitorText(house) {
  return house.text.includes(DRAFT_MARK) ? '' : house.text;
}

// Title, address and years without repeating an address used as the title.
export function plaqueLines(house) {
  const { title, address, years } = house;
  return { title, address: address === title ? '' : address, years };
}

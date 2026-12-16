// Language of the interface: Icelandic or English, on every page.
import en from './en.json';
import is from './is.json';

const strings = { is, en };
const DEFAULT_LANGUAGE = 'is';
const STORAGE_KEY = 'language';

// Marks texts that still need approval. It stays in the data, visitors never see it.
export const DRAFT_MARK = '[DRÖG]';

const known = (value) => (Object.hasOwn(strings, value ?? '') ? value : null);

// The choice is kept on the phone only. Private windows may refuse storage.
function load() {
  try {
    return localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

function save(value) {
  try {
    localStorage.setItem(STORAGE_KEY, value);
  } catch {
    // Works without: the language is then chosen again on the next page.
  }
}

// ?lang=en, then the saved choice, then Icelandic.
const fromAddress = known(new URLSearchParams(location.search).get('lang'));
let language = fromAddress ?? known(load()) ?? DEFAULT_LANGUAGE;
if (fromAddress) save(fromAddress); // the links to other pages do not carry it
document.documentElement.lang = language;

const updates = [];

export function getLanguage() {
  return language;
}

export function setLanguage(value) {
  if (!known(value) || value === language) return;
  language = value;
  save(value);
  document.documentElement.lang = value;
  // A reload must not bring back the language from the address.
  const address = new URL(location.href);
  if (address.searchParams.has('lang')) {
    address.searchParams.set('lang', value);
    history.replaceState(history.state, '', address);
  }
  for (const update of updates) update();
}

export function t(key) {
  return (strings[language][key] ?? key).replace(DRAFT_MARK, '').trim();
}

// Runs `update` now and after every change of language. For texts that are on
// the page for good; whatever is made again later can just call t().
export function localize(update) {
  updates.push(update);
  update();
}

// Fills the <title> and the page heading, so no UI text lives in the HTML.
export function setPageHeading(key) {
  localize(() => {
    document.title = t(key);
    document.getElementById('page-title').textContent = t(key);
  });
}

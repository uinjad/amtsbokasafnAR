import strings from './is.json';

// Marks texts that still need approval. It stays in the data, visitors never see it.
export const DRAFT_MARK = '[DRÖG]';

export function t(key) {
  return (strings[key] ?? key).replace(DRAFT_MARK, '').trim();
}

// Fills the <title> and the page heading, so no UI text lives in the HTML.
export function setPageHeading(key) {
  document.title = t(key);
  document.getElementById('page-title').textContent = t(key);
}

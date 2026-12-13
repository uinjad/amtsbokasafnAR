import strings from './is.json';

export function t(key) {
  return strings[key] ?? key;
}

// Fills the <title> and the page heading, so no UI text lives in the HTML.
export function setPageHeading(key) {
  document.title = t(key);
  document.getElementById('page-title').textContent = t(key);
}

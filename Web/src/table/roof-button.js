// "Open the roof" and the note that goes with the rooms.
import { localize, t } from '../i18n/index.js';
import './roof.css';

// `onChange(isOpen)`. Returns { button, note, close }.
export function createRoofButton(onChange) {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'roof-button';
  const note = document.createElement('p');
  note.className = 'roof-note';
  note.hidden = true;
  let isOpen = false;

  function write() {
    button.textContent = t(isOpen ? 'roofClose' : 'roofOpen');
    note.textContent = t('roofNote');
  }
  localize(write);

  function set(value) {
    isOpen = value;
    note.hidden = !isOpen;
    button.classList.toggle('is-open', isOpen);
    write();
  }
  button.addEventListener('click', () => {
    set(!isOpen);
    onChange(isOpen);
  });
  return { button, note, close: () => set(false) };
}

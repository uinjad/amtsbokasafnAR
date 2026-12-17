// What to do, without words, over the live camera picture: a phone moves over a
// picture on a table and a house grows out of it. Shown until a picture is found.
// The text at the bottom of the screen says the same, also to a screen reader.
import './guide.css';

const PICTURE = `
  <svg viewBox="0 0 300 330" aria-hidden="true">
    <g class="guide-table">
      <path d="M52 172h196l46 138a8 8 0 0 1-8 10H14a8 8 0 0 1-8-10z"/>
    </g>
    <g class="guide-picture">
      <path class="paper" d="M92 196h116l20 92H72z"/>
      <path class="print" d="M112 262l3-26h70l3 26z M109 237l18-20h46l18 20z M144 262l1-14h10l1 14"/>
    </g>
    <g class="guide-house">
      <path class="front" d="M96 258h78v-42H96z"/>
      <path class="side" d="M174 258l34-18v-42l-17-23-17 41z"/>
      <path class="roof" d="M89 219h87l18-46h-84z"/>
      <path class="roof-edge" d="M176 219l18-46 18 27-4 1-14-19-16 39z"/>
      <path class="window" d="M104 226h13v14h-13z M153 226h13v14h-13z M185 222l11-6v14l-11 6z"/>
      <path class="door" d="M128 258v-31h15v31z"/>
    </g>
    <g class="guide-phone">
      <rect x="54" y="62" width="192" height="256" rx="26"/>
      <path d="M134 76h32"/>
    </g>
    <path class="guide-frame" d="M68 182v-22h22 M210 160h22v22 M232 278v22h-22 M90 300H68v-22"/>
  </svg>`;

const FADE_MS = 300;

export function createGuide(view) {
  const element = document.createElement('div');
  element.className = 'ar-table-guide';
  element.innerHTML = PICTURE;
  element.hidden = true;
  view.append(element);
  view.classList.add('is-searching'); // see guide.css
  let timer = null;

  return {
    // `delay` in milliseconds: a picture lost for a moment brings nothing back.
    show(delay = 0) {
      clearTimeout(timer);
      timer = setTimeout(() => {
        view.classList.add('is-searching');
        element.hidden = false; // the animation starts from its beginning
        element.getBoundingClientRect(); // so that the change below is animated
        element.classList.add('is-shown');
      }, delay);
    },
    hide() {
      clearTimeout(timer);
      view.classList.remove('is-searching');
      element.classList.remove('is-shown');
      timer = setTimeout(() => (element.hidden = true), FADE_MS);
    },
  };
}

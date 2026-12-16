// Short stories a visitor opens by touching a light on the house. This module is
// shared by the AR page and the house page: the lights, the text, the progress.
// Where the lights are drawn is up to the page.
import storyData from '../data/stories.json';
import { getLanguage, localize, t } from '../i18n/index.js';
import './stories.css';

const REVEAL_DELAY_MS = 1500;
const NEAREST_PX = 40;

export function storiesOf(house) {
  return storyData[house?.id]?.stories ?? [];
}

// What was read, per house and state. Lives until the page is closed.
const progress = new Map();
function progressOf(house) {
  if (!progress.has(house.id)) progress.set(house.id, { read: new Set(), finished: false });
  return progress.get(house.id);
}

/**
 * `element` is the text panel. `lights(house)` makes the buttons of a house.
 * `onOpen(story)` runs when a light is touched, `onFinish()` once per house after
 * its last story, together with the closing line if the house has one.
 */
export function createTeller({ onOpen, onFinish }) {
  // A reminder beside the controls until the first light has been tapped.
  const hint = document.createElement('p');
  hint.className = 'light-hint';
  hint.hidden = true;
  localize(() => (hint.textContent = t('lightHint')));

  const element = document.createElement('section');
  element.className = 'story';
  element.hidden = true;
  const title = document.createElement('h2');
  const text = document.createElement('p');
  const reveal = document.createElement('p');
  reveal.className = 'story-reveal';
  const body = document.createElement('div');
  body.setAttribute('aria-live', 'polite');
  body.append(title, text, reveal);
  // Covers the whole panel: a tap anywhere on the text goes on.
  const next = document.createElement('button');
  next.type = 'button';
  next.className = 'story-next';
  element.append(body, next);

  let house = null;
  let current = null; // { story, isFinale, revealed }
  let timer = null;
  let buttons = [];

  function refreshLights() {
    buttons.forEach((button, index) => {
      const story = storiesOf(house)[index];
      button.classList.toggle('is-read', progressOf(house).read.has(story));
      button.classList.toggle('is-open', current?.story === story);
      button.setAttribute('aria-expanded', String(current?.story === story));
    });
  }

  // Fills in the open text and the labels, in the current language.
  function write() {
    buttons.forEach((button, index) => {
      const story = storiesOf(house)[index];
      button.setAttribute('aria-label', `${t('storyLight')}: ${story[getLanguage()].title}`);
    });
    if (!current) return;
    const words = current.story[getLanguage()];
    title.textContent = words.title ?? '';
    title.hidden = !words.title;
    text.textContent = words.text;
    reveal.textContent = words.reveal;
    next.setAttribute('aria-label', t(current.revealed ? 'storyClose' : 'storyContinue'));
  }
  localize(write);

  function show(story, isFinale) {
    clearTimeout(timer);
    current = { story, isFinale, revealed: false };
    write();
    // Takes its place from the start, so the panel does not grow later.
    reveal.classList.remove('is-shown');
    element.classList.toggle('is-finale', isFinale);
    element.hidden = false;
    timer = setTimeout(revealNow, REVEAL_DELAY_MS);
    refreshLights();
  }

  function revealNow() {
    clearTimeout(timer);
    current.revealed = true;
    reveal.classList.add('is-shown');
    write();
    if (current.isFinale) {
      onFinish();
      hintNext(current.story.next);
    } else {
      progressOf(house).read.add(current.story);
    }
    refreshLights();
  }

  // The closing line can lead to another state: its button glows once.
  function hintNext(id) {
    const button = id && document.querySelector(`.variant-switch [data-house="${id}"]`);
    if (!button) return;
    button.classList.add('is-hinted');
    button.addEventListener('animationend', () => button.classList.remove('is-hinted'), { once: true });
  }

  function close() {
    clearTimeout(timer);
    current = null;
    element.hidden = true;
    if (house) refreshLights();
  }

  function finishHouse() {
    const state = progressOf(house);
    const stories = storiesOf(house);
    if (state.finished || !stories.every((story) => state.read.has(story))) return;
    state.finished = true;
    const { finale } = storyData[house.id];
    if (finale) show(finale, true);
    else onFinish();
  }

  next.addEventListener('click', () => {
    if (!current.revealed) {
      revealNow();
      return;
    }
    const { isFinale } = current;
    close();
    if (!isFinale) finishHouse();
  });

  function open(index) {
    const story = storiesOf(house)[index];
    if (!story || current?.story === story) return;
    hint.remove();
    show(story, false);
    onOpen(story);
  }

  // Touch areas of close lights overlap: the one nearest to the finger wins.
  function nearest(event, index) {
    if (event.detail === 0) return index; // keyboard or screen reader
    let best = index;
    let distance = NEAREST_PX;
    buttons.forEach((button, candidate) => {
      if (getComputedStyle(button).visibility === 'hidden') return;
      const { left, top, width, height } = button.getBoundingClientRect();
      const away = Math.hypot(event.clientX - left - width / 2, event.clientY - top - height / 2);
      if (away < distance) [best, distance] = [candidate, away];
    });
    return best;
  }

  return {
    element,
    hint,
    close,
    get isOpen() {
      return current !== null;
    },

    // Changes to another house or state: closes the text, returns its lights.
    lights(newHouse) {
      close();
      house = newHouse;
      hint.hidden = !storiesOf(house).length;
      buttons = storiesOf(house).map((_, index) => {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'story-light';
        button.addEventListener('click', (event) => open(nearest(event, index)));
        return button;
      });
      write();
      refreshLights();
      return buttons;
    },
  };
}

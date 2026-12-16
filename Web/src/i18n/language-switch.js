// Two flags with the names of the languages. The flags are drawn here: Windows
// has no flag emoji, and nothing is loaded from other sites.
import { getLanguage, localize, setLanguage, t } from './index.js';
import './language-switch.css';

const ICELAND = `
  <svg viewBox="0 0 25 18" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
    <path fill="#02529c" d="M0 0h25v18H0z"/>
    <path fill="#fff" d="M7 0h4v18H7zM0 7h25v4H0z"/>
    <path fill="#dc1e35" d="M8 0h2v18H8zM0 8h25v2H0z"/>
  </svg>`;
const UNITED_KINGDOM = `
  <svg viewBox="0 0 60 30" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
    <clipPath id="flag-uk"><path d="M30 15h30v15zv15H0zH0V0zV0h30z"/></clipPath>
    <path fill="#012169" d="M0 0h60v30H0z"/>
    <path stroke="#fff" stroke-width="6" d="M0 0l60 30M60 0L0 30"/>
    <path stroke="#c8102e" stroke-width="4" d="M0 0l60 30M60 0L0 30" clip-path="url(#flag-uk)"/>
    <path stroke="#fff" stroke-width="10" d="M30 0v30M0 15h60"/>
    <path stroke="#c8102e" stroke-width="6" d="M30 0v30M0 15h60"/>
  </svg>`;

const LANGUAGES = [
  ['is', 'Íslenska', ICELAND],
  ['en', 'English', UNITED_KINGDOM],
];

export function createLanguageSwitch() {
  const group = document.createElement('div');
  group.className = 'language-switch';
  group.setAttribute('role', 'group');
  const buttons = LANGUAGES.map(([code, name, flag]) => {
    const button = document.createElement('button');
    button.type = 'button';
    button.lang = code;
    button.innerHTML = flag;
    button.append(name);
    button.addEventListener('click', () => setLanguage(code));
    return button;
  });
  group.append(...buttons);
  localize(() => {
    group.setAttribute('aria-label', t('language'));
    for (const button of buttons) {
      button.setAttribute('aria-pressed', String(button.lang === getLanguage()));
    }
  });
  return group;
}

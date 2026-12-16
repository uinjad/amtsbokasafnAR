// Sound of the wind, made from filtered noise: no audio files. Silent until the
// visitor turns it on, because the exhibition stands in a library.
import { localize, t } from '../i18n/index.js';

const VOLUME = 1.3; // the filters leave little of the noise: peaks stay below 0.5
const FADE_SECONDS = 1.2; // time constant: the wind rises and dies down slowly

function createNoise(context) {
  const buffer = context.createBuffer(1, context.sampleRate * 6, context.sampleRate);
  const samples = buffer.getChannelData(0);
  for (let i = 0; i < samples.length; i += 1) samples[i] = Math.random() * 2 - 1;
  const source = context.createBufferSource();
  source.buffer = buffer;
  source.loop = true;
  return source;
}

// Slow waves added to a parameter; different periods never line up, like gusts.
function sway(context, parameter, waves) {
  for (const [period, depth] of waves) {
    const wave = context.createOscillator();
    const amount = context.createGain();
    wave.frequency.value = 1 / period;
    amount.gain.value = depth;
    wave.connect(amount).connect(parameter);
    wave.start();
  }
}

function addLayer(context, noise, output, { frequency, q, level, gusts, drift }) {
  const filter = context.createBiquadFilter();
  filter.type = 'bandpass';
  filter.frequency.value = frequency;
  filter.Q.value = q;
  const gain = context.createGain();
  gain.gain.value = level;
  noise.connect(filter).connect(gain).connect(output);
  sway(context, gain.gain, gusts);
  sway(context, filter.frequency, drift);
}

// Exported for tests with an OfflineAudioContext.
export function buildWind(context) {
  const master = context.createGain();
  master.gain.value = 0;
  master.connect(context.destination);
  const noise = createNoise(context);
  // A low rush, and a faint whistle around the corner of the house.
  addLayer(context, noise, master, {
    frequency: 260, q: 0.7, level: 0.5, gusts: [[11, 0.2], [4.7, 0.12], [23, 0.12]], drift: [[13, 80], [5.3, 35]],
  });
  addLayer(context, noise, master, {
    frequency: 620, q: 7, level: 0.16, gusts: [[17, 0.09], [6.1, 0.06]], drift: [[9, 110], [19, 70]],
  });
  noise.start();
  return master;
}

// `element`: the button, shown only at night.
export function createWindSound() {
  const element = document.createElement('button');
  element.type = 'button';
  element.className = 'sound-button';
  localize(() => {
    element.textContent = t('sound');
    element.setAttribute('aria-label', t('windSound'));
  });
  element.hidden = true;

  let context = null;
  let master = null;
  let on = false;
  let sleep = null;

  function set(value) {
    on = value;
    element.setAttribute('aria-pressed', String(on));
    if (on && !context) {
      context = new (window.AudioContext ?? window.webkitAudioContext)();
      master = buildWind(context);
    }
    if (!context) return;
    clearTimeout(sleep);
    if (on) context.resume();
    const now = context.currentTime;
    master.gain.cancelScheduledValues(now);
    master.gain.setTargetAtTime(on ? VOLUME : 0, now, on ? FADE_SECONDS : FADE_SECONDS / 2);
    if (!on) sleep = setTimeout(() => context.suspend(), FADE_SECONDS * 4000);
  }

  set(false);
  element.addEventListener('click', () => set(!on));
  document.addEventListener('visibilitychange', () => {
    if (!context) return;
    if (document.hidden) context.suspend();
    else if (on) context.resume();
  });
  addEventListener('pagehide', () => context?.suspend());

  return {
    element,
    setNight(night) {
      element.hidden = !night;
      if (!night) set(false);
    },
  };
}

import '../styles/main.css';
import '../ar/ar.css';
import houses from '../data/buildings.json';
import { setPageHeading, t } from '../i18n/index.js';

setPageHeading('arTitle');

const intro = document.getElementById('ar-intro');
const view = document.getElementById('ar-view');
const startButton = document.getElementById('ar-start');
const status = document.getElementById('ar-status');

startButton.textContent = t('arStart');
document.getElementById('ar-intro-text').textContent = t('arIntro');
document.getElementById('ar-hint').textContent = t('arHint');
document.getElementById('ar-loading').textContent = t('arLoading');
for (const link of document.querySelectorAll('.ar-back')) link.textContent = t('back');

function showStatus(message) {
  status.replaceChildren(
    document.createTextNode(`${message} `),
    Object.assign(document.createElement('a'), { href: 'index.html', textContent: t('arToList') }),
  );
  status.hidden = false;
}

const tracked = houses.filter((house) => house.targetIndex !== null);

// iOS opens the camera only after a user gesture, hence the start button.
startButton.addEventListener('click', async () => {
  startButton.disabled = true;
  intro.hidden = true;
  view.hidden = false;
  const onCameraError = (error) => {
    console.error('AR could not start', error);
    document.getElementById('ar-loading').classList.add('hidden');
    document.getElementById('ar-hint').classList.add('hidden');
    showStatus(t('arCameraError'));
  };
  try {
    // Loaded on demand: the tracker and its ML runtime are large.
    const { startAr } = await import('../ar/scene.js');
    await startAr({
      container: document.getElementById('ar-container'),
      houses: tracked,
      loadingSelector: '#ar-loading',
      scanningSelector: '#ar-hint',
      onCameraError,
      onModelError: (house, error) => {
        console.error(`Model for ${house.id} failed to load`, error);
        showStatus(t('modelError'));
      },
    });
  } catch (error) {
    onCameraError(error);
  }
});

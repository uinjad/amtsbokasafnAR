// Local target compiler for tools/compile-targets.html (not part of the site build).
// Turns painting images into one MindAR `targets.mind`, entirely in the browser.
import { Compiler } from 'mind-ar/dist/mindar-image.prod.js';

const MAX_SIDE = 1000; // recommended longer side of an input image, see Scripts/README.md

const filesInput = document.getElementById('files');
const list = document.getElementById('list');
const compileButton = document.getElementById('compile');
const clearButton = document.getElementById('clear');
const download = document.getElementById('download');
const status = document.getElementById('status');

let targets = []; // { name, image, row } in targetIndex order
let busy = false;

function addCell(row, content) {
  const cell = row.insertCell();
  cell.append(content);
  return cell;
}

function resetResult() {
  if (download.href) URL.revokeObjectURL(download.href);
  download.removeAttribute('href');
  download.hidden = true;
  for (const { row } of targets) {
    row.cells[4].textContent = '';
    row.cells[5].textContent = '';
  }
}

function updateButtons() {
  filesInput.disabled = busy;
  compileButton.disabled = busy || targets.length === 0;
  clearButton.disabled = busy || targets.length === 0;
}

async function loadImage(file) {
  const image = new Image();
  image.src = URL.createObjectURL(file); // kept alive for the preview in the table
  await image.decode();
  return image;
}

async function addFiles(files) {
  busy = true;
  updateButtons();
  resetResult();
  status.textContent = '';
  for (const file of files) {
    let image;
    try {
      image = await loadImage(file);
    } catch {
      status.textContent = `Cannot read the image ${file.name}`;
      continue;
    }
    const row = list.insertRow();
    addCell(row, String(targets.length));
    addCell(row, image.cloneNode());
    addCell(row, file.name);
    const size = addCell(row, `${image.width} × ${image.height}`);
    if (Math.max(image.width, image.height) > MAX_SIDE) {
      size.append(` — larger than ${MAX_SIDE} px, downscale it first`);
      size.className = 'warning';
    }
    addCell(row, '');
    addCell(row, '');
    targets.push({ name: file.name, image, row });
  }
  busy = false;
  updateButtons();
}

// Feature counts read back from the compiled file: few points mean weak tracking.
function showCounts(entries) {
  entries.forEach((entry, index) => {
    const tracking = entry.trackingData.map((level) => level.points.length);
    const matching = entry.matchingData.reduce(
      (sum, keyframe) => sum + keyframe.maximaPoints.length + keyframe.minimaPoints.length,
      0,
    );
    targets[index].row.cells[4].textContent = tracking.join(' / ');
    targets[index].row.cells[5].textContent = String(matching);
  });
}

async function compile() {
  busy = true;
  updateButtons();
  resetResult();
  status.textContent = 'Compiling… 0 %';
  try {
    const compiler = new Compiler();
    await compiler.compileImageTargets(
      targets.map(({ image }) => image),
      (percent) => {
        status.textContent = `Compiling… ${Math.floor(percent)} %`;
      },
    );
    const buffer = compiler.exportData();
    const entries = new Compiler().importData(buffer);
    if (entries.length !== targets.length) throw new Error('the compiled file cannot be read back');
    showCounts(entries);
    download.href = URL.createObjectURL(new Blob([buffer]));
    download.hidden = false;
    status.textContent = `Done: ${targets.length} target(s), ${(buffer.byteLength / 1024).toFixed(0)} KB.`;
  } catch (error) {
    console.error(error);
    status.textContent = `Compilation failed: ${error.message}`;
  }
  busy = false;
  updateButtons();
}

filesInput.addEventListener('change', async () => {
  const files = [...filesInput.files];
  filesInput.value = ''; // so the same file can be picked again
  await addFiles(files);
});
compileButton.addEventListener('click', compile);
clearButton.addEventListener('click', () => {
  resetResult();
  for (const { image } of targets) URL.revokeObjectURL(image.src);
  targets = [];
  list.replaceChildren();
  status.textContent = '';
  updateButtons();
});
// MindAR runs parts of the compilation in callbacks that cannot reject its promise.
addEventListener('unhandledrejection', (event) => {
  status.textContent = `Compilation failed: ${event.reason?.message ?? event.reason}. Reload the page.`;
});

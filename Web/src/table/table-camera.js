// MindAR for a picture on a table: a sharper camera picture and two targets for
// every picture. targets/table.mind holds the whole pictures first (in the order
// of `targetIndex`), then the centre of each, in the same order.
import { Matrix4, Quaternion, Vector3 } from 'three';
import { ExhibitCamera } from '../ar/camera.js';

export const CENTRE = 0.5; // part of the width and height of the second target

const SETTINGS = {
  imageTargetSrc: 'targets/table.mind',
  maxTrack: 1,
  warmupTolerance: 2, // frames before the house appears
  missTolerance: 5,
  // Practically no filter here: smoothing.js does it for every drawn frame.
  filterMinCF: 1,
  filterBeta: 0,
};

export class TableCamera extends ExhibitCamera {
  // `onPose(index, position, rotation, width)`: the picture as just measured.
  constructor(options) {
    super({ ...options, ...SETTINGS });
    this.onPose = options.onPose;
    this.onCamera = options.onCamera;
    // The house fills the screen: 3x pixels would cost more than they show.
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  }

  // As in MindAR, but asks for a size: phones otherwise give 640 x 480.
  async _startVideo() {
    const video = document.createElement('video');
    for (const name of ['autoplay', 'muted', 'playsinline']) video.setAttribute(name, '');
    video.muted = true;
    Object.assign(video.style, { position: 'absolute', top: '0px', left: '0px', zIndex: '-2' });
    this.video = video;
    this.container.append(video);
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: false,
      video: { facingMode: 'environment', width: { ideal: 1280 }, height: { ideal: 720 } },
    });
    await new Promise((resolve) => {
      video.addEventListener('loadedmetadata', resolve, { once: true });
      video.srcObject = stream;
    });
    video.setAttribute('width', video.videoWidth);
    video.setAttribute('height', video.videoHeight);
    this.onCamera(); // the visitor sees the room while the tracker still gets ready
  }

  // MindAR calls this right after it made a controller and before it reads the
  // first camera frame: the only moment to change how that controller works.
  resize() {
    if (this.controller && this.controller !== this.prepared) {
      this.prepared = this.controller;
      this.prepare(this.controller);
    }
    super.resize();
  }

  prepare(controller) {
    const matrix = new Matrix4();
    const position = new Vector3();
    const rotation = new Quaternion();
    const scale = new Vector3();
    const process = controller.processVideo.bind(controller);
    controller.processVideo = (video) => {
      joinTargets(controller);
      process(video);
    };
    controller.onUpdate = ({ type, targetIndex, worldMatrix }) => {
      // While a picture is missed, MindAR repeats its last pose.
      if (type !== 'updateMatrix' || !worldMatrix || !controller.trackingStates[targetIndex].isTracking) return;
      matrix.fromArray(worldMatrix).multiply(this.postMatrixs[targetIndex]);
      matrix.decompose(position, rotation, scale);
      this.onPose(targetIndex, position, rotation, scale.x);
    };
  }
}

/**
 * Makes the centre of a picture a second source of points for the whole picture.
 * The controller only ever sees the whole picture, so nothing jumps when the
 * phone comes close and just the centre is left in view.
 */
function joinTargets(controller) {
  const { markerDimensions, tracker, projectionTransform, inputWidth, inputHeight } = controller;
  const count = markerDimensions.length / 2;

  // From pixels of the centre target to pixels of the whole picture.
  const parts = Array.from({ length: count }, (_, index) => {
    const [width, height] = markerDimensions[index];
    const ratio = (width * CENTRE) / markerDimensions[index + count][0];
    return { ratio, x: (width * (1 - CENTRE)) / 2, y: (height * (1 - CENTRE)) / 2 };
  });

  // The same pose written for the centre target, and back. Distances are in pixels
  // of the target, so they change with its scale.
  const toPart = (pose, { ratio, x, y }) =>
    pose.map(([a, b, c, d]) => [a, b, c, (d + a * x + b * y) / ratio]);
  const toWhole = (pose, { ratio, x, y }) =>
    pose.map(([a, b, c, d]) => [a, b, c, d * ratio - a * x - b * y]);

  // True when a corner of the picture is outside the camera picture, or near it.
  function isCut(pose, index) {
    const [width, height] = markerDimensions[index];
    return [[0, 0], [width, 0], [0, height], [width, height]].some(([u, v]) => {
      const [x, y, z] = pose.map(([a, b, , d]) => a * u + b * v + d);
      const [[f, , centreX], [, , centreY]] = projectionTransform;
      const left = (f * x) / z + centreX;
      const top = (f * y) / z + centreY;
      return z <= 0 || left < 0 || top < 0 || left > inputWidth || top > inputHeight;
    });
  }

  const detect = controller._detectAndMatch.bind(controller);
  controller._detectAndMatch = async (input, indexes) => {
    const found = await detect(input, indexes);
    const { targetIndex, modelViewTransform } = found;
    if (targetIndex < count) return found;
    const whole = targetIndex - count;
    return { targetIndex: whole, modelViewTransform: toWhole(modelViewTransform, parts[whole]) };
  };

  controller._trackAndUpdate = async (input, pose, index) => {
    const { worldCoords, screenCoords } = tracker.track(input, pose, index);
    if (isCut(pose, index) || worldCoords.length < 8) {
      const part = parts[index];
      const centre = tracker.track(input, toPart(pose, part), index + count);
      screenCoords.push(...centre.screenCoords);
      for (const { x, y } of centre.worldCoords) {
        worldCoords.push({ x: part.x + x * part.ratio, y: part.y + y * part.ratio, z: 0 });
      }
    }
    if (worldCoords.length < 4) return null;
    return controller._workerTrackUpdate(pose, { worldCoords, screenCoords });
  };
}

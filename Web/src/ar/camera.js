import { MindARThree } from 'mind-ar/dist/mindar-image-three.prod.js';

const TARGET_TIMEOUT_MS = 10_000;

// A dropped connection should not require another camera permission prompt.
async function loadTargets(controller, url) {
  for (let attempt = 0; attempt < 2; attempt++) {
    const request = new AbortController();
    const timer = setTimeout(() => request.abort(), TARGET_TIMEOUT_MS);
    try {
      const response = await fetch(url, {
        signal: request.signal,
        cache: attempt ? 'reload' : 'default',
      });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const targets = controller.addImageTargetsFromBuffer(await response.arrayBuffer());
      if (!targets.dimensions.length) throw new Error('Empty tracker');
      return targets;
    } catch (cause) {
      if (attempt) {
        const error = new Error('Could not load image targets', { cause });
        error.name = 'TrackerError';
        throw error;
      }
    } finally {
      clearTimeout(timer);
    }
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
}

// MindAR 1.2.5 binds resize in its constructor, before camera permission.
export class ExhibitCamera extends MindARThree {
  resize() {
    const { controller, video, container } = this;
    // The first resize comes between controller creation and target loading.
    if (controller && controller !== this.prepared) {
      this.prepared = controller;
      this.prepare(controller);
    }
    if (!controller || !video?.videoWidth || !video.videoHeight) return;
    if (!container.clientWidth || !container.clientHeight) return;
    super.resize();
  }

  prepare(controller) {
    // MindAR's async promise executor never propagates a failed download.
    // Only hand it a valid result. Reject our own startup promise on failure.
    controller.addImageTargets = (url) => new Promise((resolve) => {
      loadTargets(controller, url).then(resolve, this.rejectStartup);
    });
  }

  // Metadata alone can describe a temporary frame. Wait for an actual picture
  // and two consecutive measurements before MindAR fixes its input dimensions.
  async _startAR() {
    const { video } = this;
    const deadline = performance.now() + 8000;
    let width = 0;
    let height = 0;
    while (performance.now() < deadline) {
      await new Promise(requestAnimationFrame);
      if (video.readyState < HTMLMediaElement.HAVE_CURRENT_DATA) continue;
      if (width && height && width === video.videoWidth && height === video.videoHeight) {
        return new Promise((resolve, reject) => {
          this.rejectStartup = reject;
          super._startAR().then(resolve, reject);
        });
      }
      width = video.videoWidth;
      height = video.videoHeight;
    }
    throw new Error('No stable camera frame');
  }

  // A phone rotation swaps the dimensions, which MindAR already handles.
  // A different resolution needs a new tracker, but the stream can stay open.
  watchSize(onError) {
    let restarting = false;
    const sync = async (initial = false) => {
      const { video, controller } = this;
      const { videoWidth: width, videoHeight: height } = video;
      if (restarting || !width || !height || !video.isConnected) return;
      const same = width === controller.inputWidth && height === controller.inputHeight;
      const swapped = width === controller.inputHeight && height === controller.inputWidth;
      // At startup the initial metadata itself can have the axes reversed.
      if (same || (swapped && !initial)) {
        this.resize();
        return;
      }

      restarting = true;
      controller.onUpdate = null;
      controller.dispose();
      for (const anchor of this.anchors) {
        if (anchor.visible) anchor.onTargetLost();
        anchor.group.visible = anchor.visible = false;
      }
      try {
        await this._startAR();
      } catch (error) {
        this.stop();
        onError(error);
        return;
      }
      restarting = false;
      sync();
    };
    this.video.addEventListener('resize', () => sync());
    this.observer = new ResizeObserver(() => this.resize());
    this.observer.observe(this.container);
    sync(true);
  }

  stop() {
    this.observer?.disconnect();
    this.controller?.dispose();
    this.video?.srcObject?.getTracks().forEach((track) => track.stop());
    this.video?.remove();
    clearInterval(this.debugTimer);
    this.debugPanel?.remove();
  }

  // Optional on-device measurements for a screenshot, including during startup.
  showSizes() {
    this.debugPanel = document.createElement('div');
    this.debugPanel.className = 'camera-debug';
    this.debugPanel.lang = 'en';
    this.container.parentElement.append(this.debugPanel);
    const size = (element) => `${element?.clientWidth ?? 0}×${element?.clientHeight ?? 0}`;
    this.debugTimer = setInterval(() => {
      const { video, controller } = this;
      this.debugPanel.textContent = [
        `frame   ${video?.videoWidth ?? 0}×${video?.videoHeight ?? 0}`,
        `tracker ${controller?.inputWidth ?? 0}×${controller?.inputHeight ?? 0}`,
        `view    ${size(this.container)}`,
        `video   ${size(video)}`,
        `canvas  ${size(this.renderer.domElement)}`,
      ].join('\n');
    }, 300);
  }
}

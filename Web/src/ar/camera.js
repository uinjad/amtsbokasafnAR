import { MindARThree } from 'mind-ar/dist/mindar-image-three.prod.js';

// MindAR 1.2.5 binds resize in its constructor, before camera permission.
export class ExhibitCamera extends MindARThree {
  resize() {
    const { controller, video, container } = this;
    if (!controller || !video?.videoWidth || !video.videoHeight) return;
    if (!container.clientWidth || !container.clientHeight) return;
    super.resize();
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
        return super._startAR();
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

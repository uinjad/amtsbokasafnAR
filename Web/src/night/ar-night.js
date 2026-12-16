// Night in AR: dims the camera picture and the lights, shows the aurora and
// lights the windows. scene.js only creates it, adds exhibits and calls update().
import { Box3, Color, Matrix4, Vector4 } from 'three';
import { STAND } from '../exhibit.js';
import { createAurora } from './aurora.js';
import { GLASS_MATERIAL, createNightTimeline } from './night.js';

const CAMERA_DIM = 0.8; // opacity of the dark layer over the camera picture
// Lowest edge of the aurora above the bottom of the slab, in exhibit metres: clear of the
// roofs, and above a low building like the library too.
const AURORA_BOTTOM = 0.45;
// Cold light that is left: enough to read the outline of a black house.
const SKY = { color: new Color(0x9fd0e8), ground: new Color(0x141c30), intensity: 0.85 };
const MOON = { color: new Color(0xa9c4ff), intensity: 0.7 };

// Added to the standard material. Positions are in exhibit metres, so the same
// numbers suit every house and scale.
const VERTEX_HEAD = /* glsl */ `
  uniform mat4 uToExhibit;
  varying vec3 vExhibit;
  varying float vUp;
  void main() {`;
const VERTEX_BODY = /* glsl */ `
  #include <begin_vertex>
  mat4 toExhibit = uToExhibit * modelMatrix;
  vExhibit = (toExhibit * vec4(transformed, 1.0)).xyz;
  vUp = normalize(mat3(toExhibit) * objectNormal).y;`;
const FRAGMENT_HEAD = /* glsl */ `
  uniform float uLamps;
  uniform vec4 uWindows;
  varying vec3 vExhibit;
  varying float vUp;
  void main() {`;
// The moment and the brightness drift smoothly along the walls, so neighbouring
// windows differ but a single pane never shows a seam.
const GLASS = /* glsl */ `
  #include <emissivemap_fragment>
  {
    float drift = 0.5 + 0.25 * sin(vExhibit.x * 17.0 + vExhibit.y * 23.0) + 0.25 * sin(vExhibit.z * 19.0 - vExhibit.x * 7.0 + 2.0);
    float lit = smoothstep(0.0, 0.45, uLamps - 0.55 * drift);
    totalEmissiveRadiance += lit * mix(0.72, 1.0, drift) * vec3(1.0, 0.50, 0.16);
  }`;
// Warm light that falls from the windows on grass and marble around the house.
const SURFACE = /* glsl */ `
  #include <emissivemap_fragment>
  {
    vec2 outside = max(max(uWindows.xy - vExhibit.xz, vExhibit.xz - uWindows.zw), 0.0);
    float spill = exp(-length(outside) / 0.045) * exp(-abs(vExhibit.y - ${STAND.height.toFixed(4)}) / 0.03);
    totalEmissiveRadiance += uLamps * max(vUp, 0.0) * spill * diffuseColor.rgb * vec3(1.0, 0.50, 0.16) * 1.3;
  }`;

function patch(source, uniforms) {
  const isGlass = GLASS_MATERIAL.test(source.name);
  const material = source.clone();
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, uniforms);
    shader.vertexShader = shader.vertexShader
      .replace('void main() {', VERTEX_HEAD)
      .replace('#include <begin_vertex>', VERTEX_BODY);
    shader.fragmentShader = shader.fragmentShader
      .replace('void main() {', FRAGMENT_HEAD)
      .replace('#include <emissivemap_fragment>', isGlass ? GLASS : SURFACE);
  };
  material.customProgramCacheKey = () => (isGlass ? 'night-glass' : 'night-surface');
  return material;
}

export function createArNight({ scene, container }) {
  const still = matchMedia('(prefers-reduced-motion: reduce)');
  const timeline = createNightTimeline();
  const exhibits = [];

  // Between the camera video (z-index -2, set by MindAR) and the canvas.
  const shade = document.createElement('div');
  shade.className = 'ar-night-shade';
  container.append(shade);

  const lights = scene.children
    .filter((object) => object.isLight)
    .map((light) => ({
      light,
      day: {
        color: light.color.clone(),
        ground: light.groundColor?.clone(),
        intensity: light.intensity,
      },
      night: light.isHemisphereLight ? SKY : MOON,
    }));

  function apply() {
    const { dim } = timeline;
    shade.style.opacity = dim * CAMERA_DIM;
    for (const { light, day, night } of lights) {
      light.intensity = day.intensity + (night.intensity - day.intensity) * dim;
      light.color.lerpColors(day.color, night.color, dim);
      if (day.ground) light.groundColor.lerpColors(day.ground, night.ground, dim);
    }
    for (const { uniforms } of exhibits) uniforms.uLamps.value = timeline.lamps;
  }

  // Own materials for every mesh now on the stand: the originals are shared.
  // Also finds the outline of the windows, from which the light falls.
  function adopt({ group, uniforms, materials }) {
    group.updateWorldMatrix(true, true);
    const toExhibit = new Matrix4().copy(group.matrixWorld).invert();
    const windows = new Box3();
    group.traverse((mesh) => {
      if (!mesh.material?.isMeshStandardMaterial || mesh.name === STAND.plaqueMesh) return;
      if (GLASS_MATERIAL.test(mesh.material.name)) {
        mesh.geometry.computeBoundingBox();
        const matrix = new Matrix4().multiplyMatrices(toExhibit, mesh.matrixWorld);
        windows.union(mesh.geometry.boundingBox.clone().applyMatrix4(matrix));
      }
      if (materials.has(mesh.material)) {
        mesh.material = materials.get(mesh.material);
        return;
      }
      const own = patch(mesh.material, uniforms);
      materials.set(mesh.material, own);
      materials.set(own, own); // already adopted
      mesh.material = own;
    });
    if (!windows.isEmpty()) {
      const { min, max } = windows;
      uniforms.uWindows.value.set(min.x, min.z, max.x, max.z);
    }
  }

  return {
    set: timeline.set,

    // Returns the exhibit with a `show` that keeps the night in every state.
    addExhibit(exhibit) {
      const { group } = exhibit;
      const entry = {
        group,
        uniforms: {
          uToExhibit: { value: new Matrix4() },
          uLamps: { value: timeline.lamps },
          uWindows: { value: new Vector4() },
        },
        materials: new Map(),
      };
      adopt(entry);
      const toExhibit = new Matrix4().copy(group.matrixWorld).invert();
      const top = new Box3().setFromObject(group).applyMatrix4(toExhibit).max.y;
      entry.aurora = createAurora(Math.max(top + 0.02, AURORA_BOTTOM), still.matches);
      group.add(entry.aurora.group);
      exhibits.push(entry);
      return {
        ...exhibit,
        show(state) {
          exhibit.show(state);
          adopt(entry);
        },
      };
    },

    // Once per frame. By day, with nothing changing, it returns at once.
    update(seconds) {
      if (timeline.step(seconds)) apply();
      const { dim } = timeline;
      for (const { group, uniforms, aurora } of exhibits) {
        if (dim > 0) uniforms.uToExhibit.value.copy(group.matrixWorld).invert();
        aurora.update(dim, seconds);
      }
    },
  };
}

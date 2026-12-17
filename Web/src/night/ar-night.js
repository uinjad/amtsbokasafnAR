// Night and life of the exhibit in AR: dims the camera picture and the lights,
// shows the aurora, snow and smoke, lights the windows and runs the stories.
// scene.js only creates it, adds exhibits and calls update().
import { Box3, Color, Matrix4, Vector3, Vector4 } from 'three';
import { STAND } from '../exhibit.js';
import { createTableSky } from '../table/sky.js';
import { tableMode } from '../table/mode.js';
import { createArLights } from '../stories/ar-lights.js';
import { createAurora } from './aurora.js';
import { GLASS_MATERIAL, createNightTimeline } from './night.js';
import { createWeather } from './weather.js';
import { createWindSound } from './wind-sound.js';

const CAMERA_DIM = 0.8; // opacity of the dark layer over the camera picture
// Lowest edge of the aurora above the bottom of the slab, in exhibit metres: clear of the
// roofs, and above a low building like the library too.
const AURORA_BOTTOM = 0.45;
// Cold light that is left: enough to read the outline of a black house.
const SKY = { color: new Color(0x9fd0e8), ground: new Color(0x141c30), intensity: 0.85 };
const MOON = { color: new Color(0xa9c4ff), intensity: 0.7 };
const SWEEP_SECONDS = 1.8; // light passing over the part that tells its story
const FLARE_SECONDS = 3.2; // all windows grow warmer after the last story
const SIGN_NODE = 'Lettering'; // white letters in front of glass
const NOWHERE = new Vector3(-99, -99, -99);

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
  uniform float uSweep;
  uniform float uFlare;
  uniform vec3 uPartMin;
  uniform vec3 uPartMax;
  uniform vec3 uSignMin;
  uniform vec3 uSignMax;
  uniform float uLamps;
  uniform vec4 uWindows;
  varying vec3 vExhibit;
  varying float vUp;
  float within(vec3 low, vec3 high, float margin) {
    return step(0.0, min(min(min(vExhibit.x - low.x, high.x - vExhibit.x), min(vExhibit.y - low.y, high.y - vExhibit.y)),
      min(vExhibit.z - low.z, high.z - vExhibit.z)) + margin);
  }
  // A soft band of light that crosses the part once, rising a little.
  vec3 sweep() {
    vec3 at = (vExhibit - uPartMin) / max(uPartMax - uPartMin, vec3(0.0001));
    float away = (at.x * 0.75 + at.y * 0.25 - mix(-0.6, 1.6, uSweep)) / 0.2;
    return within(uPartMin, uPartMax, 0.002) * exp(-away * away) * vec3(0.95, 0.60, 0.27);
  }
  void main() {`;
// The moment and the brightness drift smoothly along the walls, so neighbouring
// windows differ but a single pane never shows a seam.
const GLASS = /* glsl */ `
  #include <emissivemap_fragment>
  {
    float drift = 0.5 + 0.25 * sin(vExhibit.x * 17.0 + vExhibit.y * 23.0) + 0.25 * sin(vExhibit.z * 19.0 - vExhibit.x * 7.0 + 2.0);
    float lit = smoothstep(0.0, 0.45, uLamps - 0.55 * drift);
    vec3 glow = lit * mix(0.72, 1.0, drift) * vec3(1.0, 0.50, 0.16);
    totalEmissiveRadiance += mix(glow, vec3(1.0, 0.36, 0.07), 0.85 * uFlare) + sweep();
  }`;
// Letters in front of the glass would drown in its light: at night they turn into
// dark shapes against it.
// Warm light that falls from the windows on grass and marble around the house.
const SURFACE = /* glsl */ `
  #include <emissivemap_fragment>
  {
    vec2 outside = max(max(uWindows.xy - vExhibit.xz, vExhibit.xz - uWindows.zw), 0.0);
    float spill = exp(-length(outside) / 0.045) * exp(-abs(vExhibit.y - ${STAND.height.toFixed(4)}) / 0.03);
    diffuseColor.rgb *= 1.0 - 0.94 * uLamps * within(uSignMin, uSignMax, 0.0004);
    totalEmissiveRadiance += sweep() + uLamps * (1.0 + uFlare) * max(vUp, 0.0) * spill * diffuseColor.rgb * vec3(1.0, 0.50, 0.16) * 1.3;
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

export function createArNight({ scene, camera, renderer, container }) {
  const still = matchMedia('(prefers-reduced-motion: reduce)');
  const timeline = createNightTimeline();
  const exhibits = [];
  const sound = createWindSound();
  container.parentElement.append(sound.element);
  let active = null; // exhibit in view
  const smokeAt = new Vector3();

  const lightsOnHouse = createArLights({
    container,
    camera,
    onOpen(story) {
      if (!active || still.matches) return;
      const part = boxOf(active.table, active.table.getObjectByName(story.node));
      active.uniforms.uPartMin.value.copy(part.min);
      active.uniforms.uPartMax.value.copy(part.max);
      active.uniforms.uSweep.value = 0;
    },
    onFinish() {
      if (active) active.flare = 0;
    },
  });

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

  // Bounds of a part of the exhibit, in exhibit metres. The exhibit is the table:
  // it turns, and light falling from the windows turns with it.
  function boxOf(table, object) {
    const toExhibit = new Matrix4().copy(table.matrixWorld).invert();
    const box = new Box3();
    object.traverse((mesh) => {
      if (!mesh.geometry) return;
      mesh.geometry.computeBoundingBox();
      const matrix = new Matrix4().multiplyMatrices(toExhibit, mesh.matrixWorld);
      box.union(mesh.geometry.boundingBox.clone().applyMatrix4(matrix));
    });
    return box;
  }

  // Own materials for every mesh now on the stand: the originals are shared.
  // Also finds the outline of the windows, from which the light falls.
  function adopt(entry) {
    const { table, uniforms, materials, weather, house } = entry;
    table.updateWorldMatrix(true, true);
    const windows = new Box3();
    table.traverse((mesh) => {
      if (!mesh.material?.isMeshStandardMaterial || mesh.name === STAND.plaqueMesh) return;
      if (GLASS_MATERIAL.test(mesh.material.name)) {
        windows.union(boxOf(table, mesh));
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
    const sign = table.getObjectByName(SIGN_NODE);
    const { min, max } = sign ? boxOf(table, sign) : { min: NOWHERE, max: NOWHERE };
    uniforms.uSignMin.value.copy(min);
    uniforms.uSignMax.value.copy(max);
    uniforms.uSweep.value = 1;

    const chimney = house.chimney && !still.matches ? table.getObjectByName(house.chimney) : null;
    if (chimney) {
      const box = boxOf(table, chimney);
      entry.chimneyTop = box.getCenter(new Vector3()).setY(box.max.y);
    } else {
      entry.chimneyTop = null;
    }
    weather.setChimney(entry.chimneyTop);
  }

  return {
    get lamps() {
      return timeline.lamps;
    },

    set(night) {
      timeline.set(night);
      sound.setNight(night);
      lightsOnHouse.close();
    },

    // Returns the exhibit with a `show` that keeps the night in every state.
    addExhibit(house, exhibit) {
      const { group, table } = exhibit;
      const entry = {
        group,
        table,
        exhibit, // gets a `roof` later, if the house has rooms
        uniforms: {
          uToExhibit: { value: new Matrix4() },
          uLamps: { value: timeline.lamps },
          uWindows: { value: new Vector4() },
          uPartMin: { value: NOWHERE.clone() },
          uPartMax: { value: NOWHERE.clone() },
          uSignMin: { value: NOWHERE.clone() },
          uSignMax: { value: NOWHERE.clone() },
          uSweep: { value: 1 }, // 0 to 1 while light passes over uPart
          uFlare: { value: 0 },
        },
        house,
        flare: 1, // 0 to 1 while the windows grow warmer
        weather: createWeather(renderer),
        materials: new Map(),
      };
      adopt(entry);
      const toExhibit = new Matrix4().copy(group.matrixWorld).invert();
      const top = new Box3().setFromObject(group).applyMatrix4(toExhibit).max.y;
      entry.aurora = tableMode
        ? createTableSky(still.matches)
        : createAurora(Math.max(top + 0.02, AURORA_BOTTOM), still.matches);
      group.add(entry.aurora.group, entry.weather.group);
      exhibits.push(entry);
      return {
        ...exhibit,
        show(state) {
          exhibit.show(state);
          entry.house = state;
          adopt(entry);
        },
      };
    },

    // Once per frame.
    update(seconds) {
      if (timeline.step(seconds)) apply();
      const { dim } = timeline;
      active = exhibits.find(({ group }) => group.parent.visible) ?? null;
      if (active) {
        const { table, uniforms, aurora, weather, chimneyTop } = active;
        table.updateWorldMatrix(true, false);
        uniforms.uToExhibit.value.copy(table.matrixWorld).invert();
        // Smoke rises where the chimney is now, but drifts with the wind as before.
        const { roof } = active.exhibit;
        const isOpen = roof?.way > 0;
        if (roof) weather.setRooms(...(isOpen ? roof.plan : [0, 0]), table.rotation.y);
        if (chimneyTop) weather.setChimney(isOpen ? null : smokeAt.copy(chimneyTop).applyMatrix4(table.matrix));
        uniforms.uSweep.value = Math.min(1, uniforms.uSweep.value + seconds / SWEEP_SECONDS);
        active.flare = Math.min(1, active.flare + seconds / FLARE_SECONDS);
        uniforms.uFlare.value = Math.sin(Math.PI * active.flare) ** 2;
        aurora.update(dim, seconds);
        weather.update(still.matches ? 0 : dim, seconds);
      }
      lightsOnHouse.update(active, seconds);
    },
  };
}

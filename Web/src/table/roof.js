// A roof that opens and the rooms under it, for a house with `interior` in
// buildings.json. Closed, the house is untouched: its own meshes are shown. While
// the roof is away, copies of the lifted parts move and the originals are hidden.
import {
  BufferAttribute,
  BufferGeometry,
  CanvasTexture,
  Group,
  AdditiveBlending,
  Mesh,
  Sprite,
  SpriteMaterial,
  Vector3,
} from 'three';

const SECONDS = 1.2;
const RISE = 3.6; // metres of the house
const BACK = 2.6;
const FADE_FROM = 0.3; // part of the way after which the roof fades
const FLAME_MATERIAL = /flame/i;
const CANDLES = 2; // the shader below has room for this many

const ease = (x) => x * x * (3 - 2 * x);

// Candle light on the rooms, in metres of the house. `uRoom` is the light of the
// lamps at night, when the outside is dark.
const VERTEX = /* glsl */ `
  #include <begin_vertex>
  vInside = position;
  vFacing = normal;`;
const FRAGMENT_HEAD = /* glsl */ `
  uniform vec3 uCandles[${CANDLES}];
  uniform float uFlicker[${CANDLES}];
  uniform float uCandle;
  uniform float uRoom;
  varying vec3 vInside;
  varying vec3 vFacing;
  void main() {`;
const FRAGMENT = /* glsl */ `
  #include <emissivemap_fragment>
  {
    float light = 0.0;
    for (int i = 0; i < ${CANDLES}; i++) {
      vec3 way = uCandles[i] - vInside;
      float away = length(way);
      float facing = 0.35 + 0.65 * max(dot(normalize(vFacing), way / max(away, 0.001)), 0.0);
      light += uFlicker[i] * facing / (1.0 + 1.1 * away * away);
    }
    totalEmissiveRadiance += diffuseColor.rgb * vec3(1.0, 0.56, 0.22) * (uCandle * light + uRoom);
  }`;

// The part of a mesh below or above a height, as new geometry. The cut needs no
// lid: a frame of timber covers the walls.
function cutGeometry(source, height, above) {
  const geometry = source.index ? source.toNonIndexed() : source;
  const names = Object.keys(geometry.attributes);
  const sizes = names.map((name) => geometry.attributes[name].itemSize);
  const at = names.indexOf('position');
  const result = names.map(() => []);
  const read = (i) =>
    names.map((name, n) => Array.from({ length: sizes[n] }, (_, k) => geometry.attributes[name].getComponent(i, k)));
  const side = (vertex) => (vertex[at][1] - height) * (above ? 1 : -1);
  const between = (a, b, t) => a.map((values, n) => values.map((value, k) => value + (b[n][k] - value) * t));
  const { count } = geometry.attributes.position;
  for (let i = 0; i < count; i += 3) {
    const corners = [read(i), read(i + 1), read(i + 2)];
    const kept = [];
    corners.forEach((a, k) => {
      const b = corners[(k + 1) % 3];
      const [sa, sb] = [side(a), side(b)];
      if (sa >= 0) kept.push(a);
      if (sa * sb < 0) kept.push(between(a, b, sa / (sa - sb)));
    });
    for (let k = 2; k < kept.length; k += 1) {
      for (const vertex of [kept[0], kept[k - 1], kept[k]]) {
        vertex.forEach((values, n) => result[n].push(...values));
      }
    }
  }
  const cut = new BufferGeometry();
  names.forEach((name, n) => cut.setAttribute(name, new BufferAttribute(new Float32Array(result[n]), sizes[n])));
  return cut;
}

// A copy that can fade, with the night of the original (see ar-night.js).
function fading(material) {
  const copy = material.clone();
  copy.onBeforeCompile = material.onBeforeCompile;
  copy.customProgramCacheKey = material.customProgramCacheKey;
  copy.transparent = true;
  return copy;
}

function createGlow() {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 64;
  const context = canvas.getContext('2d');
  const gradient = context.createRadialGradient(32, 32, 0, 32, 32, 32);
  gradient.addColorStop(0, 'rgba(255, 214, 140, 0.95)');
  gradient.addColorStop(0.18, 'rgba(255, 176, 84, 0.5)');
  gradient.addColorStop(1, 'rgba(255, 140, 40, 0)');
  context.fillStyle = gradient;
  context.fillRect(0, 0, 64, 64);
  return new SpriteMaterial({ map: new CanvasTexture(canvas), blending: AdditiveBlending, depthWrite: false });
}

/**
 * `house` is the model on the slab, `interior` the model of its rooms, `settings`
 * the `interior` entry of the house: { lift: node names, cut: { height, nodes } }.
 */
export function createRoof({ house, interior, settings }) {
  const still = matchMedia('(prefers-reduced-motion: reduce)');
  const lifted = new Group();
  const lower = new Group(); // what stays of a wall that is cut
  const originals = [];

  const add = (group, mesh, geometry, material) => {
    const copy = new Mesh(geometry, material);
    mesh.updateWorldMatrix(true, false);
    house.updateWorldMatrix(true, false);
    copy.matrix.copy(house.matrixWorld).invert().multiply(mesh.matrixWorld);
    copy.matrix.decompose(copy.position, copy.quaternion, copy.scale);
    group.add(copy);
  };
  const materials = new Map();
  const fadingOf = (material) => {
    if (!materials.has(material)) materials.set(material, fading(material));
    return materials.get(material);
  };
  const meshesOf = (name) => {
    const meshes = [];
    house.getObjectByName(name)?.traverse((mesh) => mesh.isMesh && meshes.push(mesh));
    return meshes;
  };
  for (const name of settings.lift) {
    for (const mesh of meshesOf(name)) {
      add(lifted, mesh, mesh.geometry, fadingOf(mesh.material));
      originals.push(mesh);
    }
  }
  for (const name of settings.cut.nodes) {
    for (const mesh of meshesOf(name)) {
      const height = settings.cut.height - mesh.position.y;
      add(lifted, mesh, cutGeometry(mesh.geometry, height, true), fadingOf(mesh.material));
      add(lower, mesh, cutGeometry(mesh.geometry, height, false), mesh.material);
      originals.push(mesh);
    }
  }

  // The rooms.
  const uniforms = {
    uCandles: { value: Array.from({ length: CANDLES }, () => new Vector3(0, -99, 0)) },
    uFlicker: { value: new Array(CANDLES).fill(1) },
    uCandle: { value: 0 },
    uRoom: { value: 0 },
  };
  const rooms = interior.clone();
  const flames = [];
  const own = new Map();
  rooms.traverse((mesh) => {
    if (!mesh.isMesh) return;
    if (FLAME_MATERIAL.test(mesh.material.name)) {
      flames.push(mesh);
      return;
    }
    if (!own.has(mesh.material)) {
      const material = mesh.material.clone();
      material.onBeforeCompile = (shader) => {
        Object.assign(shader.uniforms, uniforms);
        shader.vertexShader = shader.vertexShader
          .replace('void main() {', 'varying vec3 vInside;\nvarying vec3 vFacing;\nvoid main() {')
          .replace('#include <begin_vertex>', VERTEX);
        shader.fragmentShader = shader.fragmentShader
          .replace('void main() {', FRAGMENT_HEAD)
          .replace('#include <emissivemap_fragment>', FRAGMENT);
      };
      material.customProgramCacheKey = () => 'rooms';
      own.set(mesh.material, material);
    }
    mesh.material = own.get(mesh.material);
  });
  const glowMaterial = createGlow();
  flames.length = Math.min(flames.length, CANDLES);
  const glows = flames.map((flame, i) => {
    uniforms.uCandles.value[i].copy(flame.position).y += 0.06;
    const glow = new Sprite(glowMaterial);
    glow.position.copy(uniforms.uCandles.value[i]);
    rooms.add(glow);
    return glow;
  });

  const inside = new Group();
  inside.add(rooms, lower);
  house.add(inside, lifted);

  let open = false;
  let way = 0; // 0 closed, 1 open
  let time = 0;

  function apply() {
    const isClosed = way === 0;
    inside.visible = !isClosed;
    lifted.visible = !isClosed && way < 1;
    for (const mesh of originals) mesh.visible = isClosed;
    const t = ease(way);
    lifted.position.set(0, RISE * t, -BACK * t);
    const opacity = 1 - ease(Math.max(0, (way - FADE_FROM) / (1 - FADE_FROM)));
    for (const material of materials.values()) material.opacity = opacity;
  }
  apply();

  return {
    // Shown once before its first use, so that nothing stutters when it opens.
    async warmUp(renderer, camera, scene) {
      inside.visible = true;
      lifted.visible = true;
      const ready = renderer.compileAsync(house, camera, scene);
      apply();
      await ready;
    },
    get isOpen() {
      return open;
    },
    get way() {
      return way;
    },
    plan: settings.plan, // half width and depth, in exhibit metres
    lifts: (node) => settings.lift.includes(node),
    set(value) {
      open = value;
      if (still.matches) {
        way = open ? 1 : 0;
        apply();
      }
    },
    // At once, when the exhibit has left the screen.
    reset() {
      open = false;
      way = 0;
      apply();
    },
    // Once per frame; `lamps`: 0 by day to 1 at night.
    update(seconds, lamps) {
      const goal = open ? 1 : 0;
      if (way !== goal) {
        way = Math.min(1, Math.max(0, way + (open ? 1 : -1) * (seconds / SECONDS)));
        apply();
      }
      if (way === 0) return;
      if (!still.matches) time += seconds;
      uniforms.uCandle.value = 0.9 + 2.6 * lamps;
      uniforms.uRoom.value = 0.22 * lamps;
      flames.forEach((flame, i) => {
        const t = time + i * 7.3;
        const sway = Math.sin(t * 2.1) * 0.5 + Math.sin(t * 5.3 + 1) * 0.3 + Math.sin(t * 11.7) * 0.2;
        const flicker = 1 + 0.1 * sway + 0.05 * Math.sin(t * 17.3);
        uniforms.uFlicker.value[i] = flicker;
        flame.scale.set(1.5, 1.5 * (1 + 0.16 * sway), 1.5);
        flame.rotation.z = 0.1 * Math.sin(t * 3.1);
        glows[i].scale.setScalar((0.55 + 0.5 * lamps) * flicker);
      });
    },
  };
}

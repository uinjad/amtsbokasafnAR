// Snow at night and smoke from the chimney, in exhibit metres. Each is one draw
// call; all movement happens in the vertex shader. Both follow the same wind.
import {
  BufferAttribute,
  BufferGeometry,
  CustomBlending,
  Group,
  OneFactor,
  OneMinusSrcAlphaFactor,
  Points,
  ShaderMaterial,
  Vector2,
  Vector3,
  Vector4,
} from 'three';

const FLAKES = 200;
const PUFFS = 9;
const FALL = 0.055; // metres per second
const WIND = 0.05;

// Size of a point in pixels from its size in exhibit metres.
const POINT_SIZE = /* glsl */ `
  float pixels(float size, vec4 view) {
    return size * length(modelMatrix[0].xyz) * projectionMatrix[1][1] * uScreen.y * 0.5 / -view.z;
  }
`;

const snowVertex = /* glsl */ `
  uniform vec2 uScreen;
  uniform float uFall;
  uniform float uDrift;
  uniform float uTime;
  uniform vec4 uRooms; // half width, half depth, sine and cosine of the turn
  attribute vec4 aFlake; // start in the box (0-1) and a random number
  varying float vAlpha;
  ${POINT_SIZE}
  void main() {
    float speed = mix(0.7, 1.3, aFlake.w);
    vec3 p = vec3(
      fract(aFlake.x + uDrift * speed / 1.5 + 0.012 * sin(uTime * 0.9 + aFlake.w * 40.0)),
      fract(aFlake.y - uFall * speed / 1.05),
      aFlake.z
    );
    // Soft at every side of the box, and gone before it reaches the slab.
    vAlpha = smoothstep(0.0, 0.12, p.y) * smoothstep(1.0, 0.8, p.y)
           * smoothstep(0.0, 0.12, p.x) * smoothstep(1.0, 0.88, p.x);
    vec3 place = vec3((p.x - 0.5) * 1.5, 0.045 + p.y * 1.05, -0.4 + p.z * 0.95);
    // Nothing falls into rooms without a roof.
    vec2 plan = vec2(place.x * uRooms.w - place.z * uRooms.z, place.x * uRooms.z + place.z * uRooms.w);
    if (abs(plan.x) < uRooms.x && abs(plan.y) < uRooms.y) vAlpha = 0.0;
    vec4 view = modelViewMatrix * vec4(place, 1.0);
    gl_Position = projectionMatrix * view;
    float size = pixels(mix(0.006, 0.011, fract(aFlake.w * 7.0)), view);
    gl_PointSize = max(size, 2.0);
    vAlpha *= min(1.0, size / 2.0) * mix(0.45, 0.9, aFlake.w);
  }
`;

const snowFragment = /* glsl */ `
  precision mediump float;
  uniform float uLevel;
  varying float vAlpha;
  void main() {
    float disc = smoothstep(0.5, 0.12, length(gl_PointCoord - 0.5));
    float alpha = disc * vAlpha * uLevel;
    gl_FragColor = vec4(vec3(0.86, 0.92, 1.0) * alpha, alpha);
  }
`;

const smokeVertex = /* glsl */ `
  uniform vec2 uScreen;
  uniform float uTime;
  uniform float uGust;
  attribute float aPuff;
  varying float vAlpha;
  varying float vSeed;
  ${POINT_SIZE}
  void main() {
    float age = fract(aPuff + uTime * 0.075);
    vSeed = aPuff * 31.0;
    vec3 p = vec3(
      0.20 * uGust * pow(age, 1.5) + 0.008 * sin(vSeed + age * 7.0),
      0.005 + 0.17 * age * (1.0 - 0.25 * age),
      0.010 * sin(vSeed * 1.7 + age * 5.0)
    );
    vec4 view = modelViewMatrix * vec4(p, 1.0);
    gl_Position = projectionMatrix * view;
    gl_PointSize = pixels(mix(0.035, 0.125, sqrt(age)), view);
    vAlpha = smoothstep(0.0, 0.12, age) * pow(1.0 - age, 1.4) * 0.6;
  }
`;

const smokeFragment = /* glsl */ `
  precision mediump float;
  uniform vec3 uColor;
  varying float vAlpha;
  varying float vSeed;
  void main() {
    vec2 q = gl_PointCoord - 0.5;
    // An uneven edge, so that the puffs do not look like discs.
    float angle = atan(q.y, q.x);
    float radius = length(q) * (1.0 + 0.16 * sin(angle * 3.0 + vSeed) + 0.08 * sin(angle * 5.0 - vSeed));
    float alpha = pow(smoothstep(0.5, 0.0, radius), 1.4) * vAlpha;
    gl_FragColor = vec4(uColor * alpha, alpha);
  }
`;

function createPoints(attribute, values, size, vertexShader, fragmentShader, uniforms) {
  const geometry = new BufferGeometry();
  const count = values.length / size;
  geometry.setAttribute('position', new BufferAttribute(new Float32Array(count * 3), 3));
  geometry.setAttribute(attribute, new BufferAttribute(values, size));
  const points = new Points(
    geometry,
    new ShaderMaterial({
      vertexShader,
      fragmentShader,
      uniforms,
      transparent: true,
      depthWrite: false,
      blending: CustomBlending, // premultiplied, see aurora.js
      blendSrc: OneFactor,
      blendDst: OneMinusSrcAlphaFactor,
    }),
  );
  points.frustumCulled = false; // the shader moves the points
  points.visible = false;
  return points;
}

const SMOKE_DAY = new Vector3(0.82, 0.82, 0.83);
const SMOKE_NIGHT = new Vector3(0.33, 0.37, 0.45);

export function createWeather(renderer) {
  const screen = { value: new Vector2() };
  const snowUniforms = {
    uScreen: screen,
    uFall: { value: 0 },
    uDrift: { value: 0 },
    uTime: { value: 0 },
    uLevel: { value: 0 },
    uRooms: { value: new Vector4(0, 0, 0, 1) },
  };
  const smokeUniforms = {
    uScreen: screen,
    uTime: { value: 5 },
    uGust: { value: 0.6 },
    uColor: { value: SMOKE_DAY.clone() },
  };
  const flakes = Float32Array.from({ length: FLAKES * 4 }, Math.random);
  const puffs = Float32Array.from({ length: PUFFS }, (_, index) => index / PUFFS);
  const snow = createPoints('aFlake', flakes, 4, snowVertex, snowFragment, snowUniforms);
  const smoke = createPoints('aPuff', puffs, 1, smokeVertex, smokeFragment, smokeUniforms);
  snow.renderOrder = 2;
  smoke.renderOrder = 1;
  const group = new Group();
  group.add(snow, smoke);
  let time = 0;

  return {
    group,
    // Top of the chimney, or null for a house without one.
    setChimney(top) {
      smoke.visible = top !== null;
      if (top) smoke.position.copy(top);
    },
    // Open rooms of this half width and depth, turned by `angle`; 0, 0 for none.
    setRooms(halfWidth, halfDepth, angle) {
      snowUniforms.uRooms.value.set(halfWidth, halfDepth, Math.sin(angle), Math.cos(angle));
    },
    update(dim, seconds) {
      time += seconds;
      const gust = 0.6 + 0.25 * Math.sin(time * 0.31) + 0.15 * Math.sin(time * 0.83 + 1.3);
      renderer.getDrawingBufferSize(screen.value);
      snow.visible = dim > 0;
      snowUniforms.uLevel.value = dim;
      snowUniforms.uTime.value = time;
      snowUniforms.uFall.value += FALL * seconds;
      snowUniforms.uDrift.value += WIND * gust * seconds;
      smokeUniforms.uTime.value += seconds;
      smokeUniforms.uGust.value = gust;
      smokeUniforms.uColor.value.lerpVectors(SMOKE_DAY, SMOKE_NIGHT, dim);
    },
  };
}

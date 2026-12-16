import {
  AddEquation,
  CustomBlending,
  DoubleSide,
  Group,
  Mesh,
  OneFactor,
  OneMinusSrcAlphaFactor,
  PlaneGeometry,
  ShaderMaterial,
} from 'three';

// Two curtains of light above and behind the house, in exhibit metres.
const CURTAINS = [
  { width: 2.0, height: 0.95, x: -0.06, y: 0, z: -0.42, seed: 3.1, strength: 0.68 },
  { width: 1.6, height: 0.75, x: 0.2, y: 0.22, z: -0.6, seed: 7.3, strength: 0.42 },
];

const vertexShader = /* glsl */ `
  uniform float uTime;
  uniform float uSeed;
  varying vec2 vUv;
  void main() {
    vUv = uv;
    vec3 p = position;
    float wave = uv.x * 6.0 + uSeed;
    p.z += 0.07 * sin(wave + uTime * 0.11) + 0.03 * sin(wave * 2.3 - uTime * 0.17);
    p.y += 0.035 * sin(wave * 0.8 + uTime * 0.07);
    gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
  }
`;

// A bright, soft lower edge, rays that fade upwards, green turning to a hint of
// violet. Values are display colours, not linear light.
const fragmentShader = /* glsl */ `
  precision highp float;
  uniform float uTime;
  uniform float uSeed;
  uniform float uStrength;
  varying vec2 vUv;

  float hash(float n) { return fract(sin(n * 12.9898) * 43758.5453); }
  float noise(float x) {
    float i = floor(x);
    float f = fract(x);
    return mix(hash(i), hash(i + 1.0), f * f * (3.0 - 2.0 * f));
  }

  void main() {
    float u = vUv.x;
    float slow = uTime * 0.05;
    float edge = 0.08 + 0.20 * noise(u * 3.5 + uSeed + slow);
    float h = (vUv.y - edge) / (1.0 - edge);

    float bands = noise(u * 5.0 - slow * 1.6 + uSeed * 2.0);
    float rays = noise(u * 34.0 + uSeed + slow * 4.0) * 0.6 + noise(u * 85.0 - slow * 6.0) * 0.4;
    float reach = mix(1.7, 4.2, noise(u * 9.0 + slow * 2.0 + uSeed)); // rays of uneven height
    float body = smoothstep(-0.07, 0.04, h) * exp(-max(h, 0.0) * reach);
    float light = body * (0.35 + 0.65 * bands) * mix(0.9, 0.2 + 1.1 * rays, smoothstep(0.0, 0.22, h));

    // Transparent well before the borders of the sheet.
    light *= smoothstep(0.0, 0.28, u) * smoothstep(1.0, 0.72, u);
    light *= smoothstep(1.0, 0.6, vUv.y) * smoothstep(0.0, 0.06, vUv.y);

    vec3 color = mix(vec3(0.30, 1.0, 0.58), vec3(0.52, 0.34, 0.86), smoothstep(0.12, 0.75, h));
    color *= light * uStrength;
    // Premultiplied and never brighter than its alpha: the canvas lies over the
    // camera picture, and browsers may clamp other values.
    gl_FragColor = vec4(color, max(color.r, max(color.g, color.b)));
  }
`;

// `bottom`: height of the lower edge. `still` shows it without any movement.
export function createAurora(bottom, still) {
  const group = new Group();
  const curtains = CURTAINS.map(({ width, height, x, y, z, seed, strength }) => {
    const material = new ShaderMaterial({
      vertexShader,
      fragmentShader,
      uniforms: {
        uTime: { value: 20 },
        uSeed: { value: seed },
        uStrength: { value: 0 },
      },
      transparent: true,
      depthWrite: false,
      side: DoubleSide,
      blending: CustomBlending,
      blendEquation: AddEquation,
      blendSrc: OneFactor,
      blendDst: OneMinusSrcAlphaFactor,
    });
    const mesh = new Mesh(new PlaneGeometry(width, height, 48, 1), material);
    mesh.position.set(x, bottom + y + height / 2, z);
    mesh.frustumCulled = false; // the shader moves the vertices
    mesh.renderOrder = z;
    group.add(mesh);
    return { uniforms: material.uniforms, strength };
  });
  group.visible = false;

  return {
    group,
    update(level, seconds) {
      group.visible = level > 0;
      for (const { uniforms, strength } of curtains) {
        uniforms.uStrength.value = strength * level;
        if (!still) uniforms.uTime.value += seconds;
      }
    },
  };
}

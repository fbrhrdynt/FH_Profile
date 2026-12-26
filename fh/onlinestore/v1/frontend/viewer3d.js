import {
  AmbientLight, CanvasTexture, Color, CylinderGeometry, DirectionalLight, DoubleSide, Group, InstancedMesh, Matrix4,
  Mesh, MeshBasicMaterial, MeshPhysicalMaterial, MeshStandardMaterial, NeutralToneMapping, PCFSoftShadowMap, PerspectiveCamera,
  PlaneGeometry, PMREMGenerator, Quaternion, RepeatWrapping, Scene, SRGBColorSpace, Vector3, WebGLRenderer, Box3,
} from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";

const TILE_CM = 12.8;
const FABRICS = {
  linen: { bump: 1.5, sheen: 0.25, rough: 0.92, weave: 0.16, slub: 1, tone: 0.2 },
  jersey: { bump: 0.35, sheen: 0.35, rough: 0.95, weave: 0.1, slub: 0.12, tone: 0.05 },
  poplin: { bump: 0.5, sheen: 0.2, rough: 0.85, weave: 0.1, slub: 0.25, tone: 0.06 },
  twill: { bump: 0.9, sheen: 0.2, rough: 0.9, weave: 0.16, slub: 0.3, tone: 0.1, twill: true },
  canvas: { bump: 2.2, sheen: 0.1, rough: 0.96, weave: 0.24, slub: 0.6, tone: 0.14 },
};

function seeded(seed) {
  let s = seed;
  return () => ((s = (s * 16807) % 2147483647) - 1) / 2147483646;
}

// One tile of cloth: warp and weft threads with uneven thickness, drawn once per fabric.
function weaveTexture(f, forColor) {
  const size = 1024;
  const c = document.createElement("canvas");
  c.width = c.height = size;
  const ctx = c.getContext("2d");
  const img = ctx.createImageData(size, size);
  const rnd = seeded(77);
  const n = Math.round(TILE_CM / f.weave / 2) * 2;
  const thread = () => Array.from({ length: n }, () => {
    const a = rnd(), p = rnd() * 6.283, q = 1 + Math.floor(rnd() * 3), t = rnd();
    return { base: (a - 0.5) * 0.5, p, q, slub: t > 0.8 ? 1 : 0.25 };
  });
  const warp = thread(), weft = thread();
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const u = (x / size) * n, v = (y / size) * n;
      const i = Math.floor(u), j = Math.floor(v);
      const over = f.twill ? (i + j) % 4 < 2 : (i + j) % 2 === 0;
      const th = over ? warp[i] : weft[j];
      const along = (over ? y : x) / size, across = over ? u - i : v - j;
      const round = Math.sin(across * Math.PI);
      const swell = th.base + th.slub * f.slub * 0.6 * Math.sin(along * 6.283 * th.q + th.p);
      const h = 0.45 * round + 0.3 * swell + 0.35;
      const val = forColor ? 1 - f.tone * (0.55 - h) - f.tone * 0.4 * (rnd() - 0.5) : h;
      const g = Math.max(0, Math.min(255, val * (forColor ? 238 : 255)));
      const k = (y * size + x) * 4;
      img.data[k] = img.data[k + 1] = img.data[k + 2] = g;
      img.data[k + 3] = 255;
    }
  }
  ctx.putImageData(img, 0, 0);
  const t = new CanvasTexture(c);
  t.wrapS = t.wrapT = RepeatWrapping;
  if (forColor) t.colorSpace = SRGBColorSpace;
  return t;
}

function studio(renderer) {
  const s = new Scene();
  s.background = new Color(0.34, 0.35, 0.37);
  const box = (w, h, power, x, y, z) => {
    const m = new Mesh(new PlaneGeometry(w, h), new MeshBasicMaterial({ color: new Color(power, power, power), side: DoubleSide }));
    m.position.set(x, y, z);
    m.lookAt(0, 0, 0);
    s.add(m);
  };
  box(7, 9, 4.6, -8, 4, 5);
  box(4, 9, 1.5, 9, 1, 3);
  box(9, 3, 3.2, 0, 9, -1);
  box(3, 8, 3.0, 7, 2, -8);
  box(3, 8, 2.0, -7, 2, -8);
  box(14, 14, 0.12, 0, -8, 0);
  const g = new PMREMGenerator(renderer);
  const t = g.fromScene(s, 0.03).texture;
  g.dispose();
  return t;
}

function fabricMaterial(f, uniforms, maxAniso) {
  const map = weaveTexture(f, true), bumpMap = weaveTexture(f, false);
  for (const t of [map, bumpMap]) t.anisotropy = maxAniso;
  const mat = new MeshPhysicalMaterial({
    map, bumpMap, bumpScale: f.bump, roughness: f.rough, metalness: 0, side: DoubleSide,
    sheen: f.sheen, sheenRoughness: 0.6, specularIntensity: 0.35,
  });
  mat.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, uniforms);
    s.vertexShader = s.vertexShader
      .replace("#include <common>", "#include <common>\nattribute vec4 cloth;\nvarying vec3 vCloth;\nvarying vec2 vCm;")
      .replace("#include <begin_vertex>", "#include <begin_vertex>\nvCloth = cloth.rgb;\nvCm = uv * uCmScale;")
      .replace("void main() {", "uniform float uCmScale;\nvoid main() {");
    s.fragmentShader = s.fragmentShader
      .replace("#include <common>", `#include <common>
        varying vec3 vCloth; varying vec2 vCm;
        uniform vec3 uStripe; uniform vec3 uStripeSize; uniform float uDistMax;
        float band(float d, float at, float w) { float a = fwidth(d) * 0.75; return 1.0 - smoothstep(w, w + a, abs(d - at)); }`)
      .replace("#include <map_fragment>", `#include <map_fragment>
        float hem = vCloth.g * uDistMax, seam = vCloth.b * uDistMax;
        if (uStripeSize.x > 0.0) {
          float sx = abs(fract(vCm.x / uStripeSize.x) - 0.5) * uStripeSize.x, sw = fwidth(vCm.x) * 0.75;
          diffuseColor.rgb = mix(diffuseColor.rgb, uStripe * sampledDiffuseColor.rgb, 1.0 - smoothstep(uStripeSize.y * 0.5 - sw, uStripeSize.y * 0.5 + sw, sx));
        }
        float dash = 0.55 + 0.45 * step(0.35, fract((vCm.x + vCm.y) * 2.4));
        float line = max(band(hem, uStripeSize.z, 0.045), band(seam, 0.55, 0.035) * 0.55) * dash;
        diffuseColor.rgb *= 1.0 - 0.34 * line;
        diffuseColor.rgb *= 1.0 - 0.45 * (1.0 - smoothstep(0.0, 0.22, seam));
        float ao = mix(0.22, 1.0, pow(vCloth.r, 1.25));
        if (!gl_FrontFacing) ao *= 0.62;
        diffuseColor.rgb *= ao;`)
      .replace("#include <normal_fragment_maps>", `#include <normal_fragment_maps>
        {
          float puff = 0.10 * smoothstep(0.0, 0.5, seam) + 0.07 * smoothstep(uStripeSize.z - 0.25, uStripeSize.z, hem) * smoothstep(uStripeSize.z + 0.5, uStripeSize.z, hem);
          vec3 q0 = dFdx(-vViewPosition), q1 = dFdy(-vViewPosition);
          vec3 r1 = cross(q1, normal), r2 = cross(normal, q0);
          float det = dot(q0, r1);
          normal = normalize(abs(det) * normal - sign(det) * (dFdx(puff) * r1 + dFdy(puff) * r2) * 1.6);
        }`);
  };
  return mat;
}

function buttons(list, color) {
  const g = new CylinderGeometry(0.56, 0.5, 0.2, 28);
  const m = new InstancedMesh(g, new MeshStandardMaterial({ color, roughness: 0.32 }), list.length);
  const up = new Vector3(0, 1, 0), one = new Vector3(1, 1, 1);
  const holes = new InstancedMesh(new CylinderGeometry(0.07, 0.07, 0.22, 8), new MeshBasicMaterial({ color: 0x1a1a1a }), list.length * 4);
  list.forEach(([x, y, z, a, b, c], i) => {
    const n = new Vector3(a, b, c), q = new Quaternion().setFromUnitVectors(up, n);
    const p = new Vector3(x, y, z).addScaledVector(n, 0.22);
    m.setMatrixAt(i, new Matrix4().compose(p, q, one));
    [[1, 1], [1, -1], [-1, 1], [-1, -1]].forEach(([u, v], k) => {
      const o = new Vector3(u * 0.13, 0, v * 0.13).applyQuaternion(q).add(p);
      holes.setMatrixAt(i * 4 + k, new Matrix4().compose(o, q, one));
    });
  });
  m.castShadow = true;
  const out = new Group();
  out.add(m, holes);
  return out;
}

/**
 * Live garment on a turntable.
 * look = { color, fabric, stripe?: { color, every, width }, button?, hem? }
 */
export async function createViewer(canvas, modelUrl, look, { pixelRatio = Math.min(Math.max(devicePixelRatio, 1.5), 2) } = {}) {
  const renderer = new WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: "low-power" });
  renderer.setPixelRatio(pixelRatio);
  renderer.toneMapping = NeutralToneMapping;
  renderer.toneMappingExposure = 1.0;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = PCFSoftShadowMap;

  const scene = new Scene();
  scene.environment = studio(renderer);
  scene.environmentIntensity = 0.85;
  const key = new DirectionalLight(0xfff6ea, 1.55);
  key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048);
  key.shadow.radius = 5;
  key.shadow.bias = -0.0006;
  key.shadow.normalBias = 0.25;
  scene.add(key, key.target, new AmbientLight(0xffffff, 0.35));

  const gltf = await new GLTFLoader().loadAsync(modelUrl);
  const turntable = new Group();
  const uniforms = {
    uStripe: { value: new Color() }, uStripeSize: { value: new Vector3() }, uDistMax: { value: 6 }, uCmScale: { value: 1 },
  };
  let mesh;
  gltf.scene.traverse((o) => { if (o.isMesh) mesh ??= o; });
  const native = Boolean(mesh.userData.uvScale);
  const box = new Box3().setFromObject(gltf.scene);
  const size = box.getSize(new Vector3()), mid = box.getCenter(new Vector3());
  gltf.scene.position.x -= native ? 0 : mid.x;
  gltf.scene.position.y -= mid.y;
  gltf.scene.position.z -= native ? 0 : mid.z;
  if (native) {
    const cm = mesh.userData.uvScale;
    uniforms.uCmScale.value = cm;
    uniforms.uDistMax.value = mesh.userData.distMax;
    mesh.geometry.setAttribute("cloth", mesh.geometry.getAttribute("color"));
    mesh.geometry.deleteAttribute("color");
    const f = FABRICS[look.fabric] ?? FABRICS.poplin;
    mesh.material = fabricMaterial(f, uniforms, renderer.capabilities.getMaxAnisotropy());
    for (const t of [mesh.material.map, mesh.material.bumpMap]) t.repeat.set(cm / TILE_CM, cm / TILE_CM);
    if (mesh.userData.buttons.length) gltf.scene.add(buttons(mesh.userData.buttons, look.button ?? "#e9e2d2"));
  }
  mesh.castShadow = mesh.receiveShadow = true;
  turntable.add(gltf.scene);
  scene.add(turntable);

  const reach = Math.max(size.x, size.y, size.z);
  key.position.set(-reach * 0.75, reach * 0.95, reach * 1.1);
  const sc = key.shadow.camera;
  sc.left = sc.bottom = -reach * 0.75;
  sc.right = sc.top = reach * 0.75;
  sc.near = 1;
  sc.far = reach * 4;

  const camera = new PerspectiveCamera(20, 0.8, 1, reach * 20);
  const viewer = {
    angle: 0,
    zoom: 1,
    lift: 0,
    setLook(next) {
      if (!native) return;
      // Bright studio light saturates dyes, so start from a slightly greyer cloth.
      const c = mesh.material.color.set(next.color);
      const grey = c.r * 0.21 + c.g * 0.72 + c.b * 0.07;
      c.lerp(new Color(grey, grey, grey), 0.24);
      mesh.material.sheenColor.set("#fff").multiplyScalar(0.35);
      const st = next.stripe;
      uniforms.uStripe.value.set(st ? st.color : "#000");
      uniforms.uStripeSize.value.set(st ? st.every : 0, st ? st.width : 0, next.hem ?? 2);
    },
    resize() {
      const w = canvas.clientWidth, h = canvas.clientHeight;
      if (!w || !h) return;
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
    },
    render() {
      turntable.rotation.y = (viewer.angle * Math.PI) / 180;
      const t = Math.tan((camera.fov * Math.PI) / 360);
      const wide = Math.max(size.x, size.z * 1.02);
      // Same framing as the 4:5 catalogue photos under object-fit: contain, so the swap is invisible.
      const fit = Math.max(size.y / (2 * t), wide / (2 * t * 0.8)) * 1.07 + size.z / 2;
      const dist = camera.aspect < 0.8 ? (fit * 0.8) / camera.aspect : fit;
      const y = viewer.lift * size.y;
      camera.position.set(0, y + size.y * 0.06, dist / viewer.zoom);
      camera.lookAt(0, y, 0);
      renderer.render(scene, camera);
    },
    dispose() {
      renderer.dispose();
      renderer.forceContextLoss();
    },
  };
  viewer.setLook(look);
  viewer.resize();
  viewer.render();
  return viewer;
}

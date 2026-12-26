// A small WebGL viewer that puffs a garment drawing into a soft shape you can turn.
// The shape comes from the flat illustration, so it is not a model of a real product.

const COLUMNS = 112; // points across the drawing

export interface SpinHandle {
  turn: (radians: number) => void;
  stop: () => void;
}

/** Draws one of the on-page SVG drawings into a canvas, with the fabric patterns it uses. */
async function rasterize(svg: SVGSVGElement, width: number, height: number): Promise<HTMLCanvasElement> {
  const copy = svg.cloneNode(true) as SVGSVGElement;
  copy.setAttribute("width", String(width));
  copy.setAttribute("height", String(height));
  const defs = document.querySelector("#art-defs defs");
  if (defs) copy.insertBefore(defs.cloneNode(true), copy.firstChild);
  const image = new Image();
  image.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(new XMLSerializer().serializeToString(copy))}`;
  await image.decode();
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  canvas.getContext("2d")!.drawImage(image, 0, 0, width, height);
  return canvas;
}

/** How thick the cloth is at each point: thin at the edges, rounded towards the middle. */
function puff(alpha: Uint8ClampedArray, cols: number, rows: number) {
  const inside = new Uint8Array(cols * rows);
  const distance = new Float32Array(cols * rows);
  for (let i = 0; i < inside.length; i++) {
    inside[i] = alpha[i * 4 + 3]! > 127 ? 1 : 0;
    distance[i] = inside[i] ? 1e6 : 0;
  }
  const at = (x: number, y: number): number => (x < 0 || y < 0 || x >= cols || y >= rows ? 0 : distance[y * cols + x]!);
  const sweep = (step: 1 | -1) => {
    for (let j = 0; j < rows; j++) for (let i = 0; i < cols; i++) {
      const x = step === 1 ? i : cols - 1 - i;
      const y = step === 1 ? j : rows - 1 - j;
      const k = y * cols + x;
      if (!inside[k]) continue;
      distance[k] = Math.min(distance[k]!, at(x - step, y) + 1, at(x, y - step) + 1, at(x - step, y - step) + 1.414, at(x + step, y - step) + 1.414);
    }
  };
  sweep(1);
  sweep(-1);

  const radius = cols * 0.1;
  let height = new Float32Array(cols * rows);
  for (let y = 0; y < rows; y++) for (let x = 0; x < cols; x++) {
    const k = y * cols + x;
    const t = Math.min(distance[k]! / radius, 1);
    const folds = 1 + 0.2 * t * Math.sin((x / cols) * 22 + (y / rows) * 7) * Math.sin((y / rows) * 15 - (x / cols) * 5);
    height[k] = 0.085 * Math.sqrt(t * (2 - t)) * folds;
  }
  for (let pass = 0; pass < 2; pass++) {
    const soft = new Float32Array(cols * rows);
    for (let y = 1; y < rows - 1; y++) for (let x = 1; x < cols - 1; x++) {
      const k = y * cols + x;
      if (!inside[k]) continue;
      let sum = 0;
      for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) sum += height[k + dy * cols + dx]!;
      soft[k] = sum / 9;
    }
    height = soft;
  }
  return { inside, height };
}

/** Two sheets, front and back, that meet where the drawing ends. */
function mesh(alpha: Uint8ClampedArray, cols: number, rows: number, aspect: number) {
  const { inside, height } = puff(alpha, cols, rows);
  const stride = 9; // position 3, normal 3, uv 2, side 1
  const count = cols * rows;
  const vertices = new Float32Array(count * 2 * stride);
  const dx = 1 / (cols - 1);
  const dy = aspect / (rows - 1);
  const h = (x: number, y: number) => height[Math.min(rows - 1, Math.max(0, y)) * cols + Math.min(cols - 1, Math.max(0, x))]!;
  for (let side = 0; side < 2; side++) for (let y = 0; y < rows; y++) for (let x = 0; x < cols; x++) {
    const sign = side === 0 ? 1 : -1;
    const slopeX = (h(x + 1, y) - h(x - 1, y)) / (2 * dx);
    const slopeY = (h(x, y - 1) - h(x, y + 1)) / (2 * dy);
    const length = Math.hypot(slopeX, slopeY, 1);
    vertices.set([
      x * dx - 0.5, aspect / 2 - y * dy, sign * h(x, y),
      -slopeX / length, -slopeY / length, sign / length,
      x / (cols - 1), y / (rows - 1), side,
    ], (side * count + y * cols + x) * stride);
  }
  const indices: number[] = [];
  for (let side = 0; side < 2; side++) for (let y = 0; y < rows - 1; y++) for (let x = 0; x < cols - 1; x++) {
    const a = y * cols + x;
    if (!(inside[a] || inside[a + 1] || inside[a + cols] || inside[a + cols + 1])) continue;
    const o = side * count;
    indices.push(o + a, o + a + cols, o + a + 1, o + a + 1, o + a + cols, o + a + cols + 1);
  }
  return { vertices, indices: new Uint16Array(indices), stride };
}

const VERTEX = `
attribute vec3 p, n; attribute vec2 uv; attribute float side;
uniform mat4 mvp; uniform mat3 turn;
varying vec2 vuv; varying vec3 vn; varying float vside;
void main() { vuv = uv; vn = turn * n; vside = side; gl_Position = mvp * vec4(p, 1.0); }`;

const FRAGMENT = `
precision mediump float;
uniform sampler2D front, back; uniform vec3 cloth;
varying vec2 vuv; varying vec3 vn; varying float vside;
void main() {
  vec4 face = texture2D(front, vuv);
  if (face.a < 0.5) discard;
  vec4 t = vside < 0.5 ? face : texture2D(back, vec2(1.0 - vuv.x, vuv.y));
  vec3 colour = t.a > 0.5 ? t.rgb / t.a : cloth;
  vec3 n = normalize(vn);
  float light = 0.66 + 0.42 * max(dot(n, normalize(vec3(-0.45, 0.55, 0.8))), 0.0);
  float rim = pow(1.0 - abs(n.z), 3.0) * 0.16;
  gl_FragColor = vec4(colour * light + rim, 1.0);
}`;

function compile(gl: WebGLRenderingContext): WebGLProgram | null {
  const program = gl.createProgram()!;
  for (const [type, source] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, FRAGMENT]] as const) {
    const shader = gl.createShader(type)!;
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    gl.attachShader(program, shader);
  }
  gl.linkProgram(program);
  return gl.getProgramParameter(program, gl.LINK_STATUS) ? program : null;
}

export async function startSpin(
  canvas: HTMLCanvasElement, frontArt: SVGSVGElement, backArt: SVGSVGElement, cloth: string, idle: boolean,
): Promise<SpinHandle | null> {
  const gl = canvas.getContext("webgl", { antialias: true, alpha: true });
  if (!gl) return null;
  const program = compile(gl);
  if (!program) return null;

  const box = frontArt.viewBox.baseVal;
  const aspect = box.height / box.width;
  const texW = Math.round(Math.min(640, 768 / aspect));
  const texH = Math.round(texW * aspect);
  const [front, back] = await Promise.all([rasterize(frontArt, texW, texH), rasterize(backArt, texW, texH)]);

  const rows = Math.min(200, Math.round(COLUMNS * aspect));
  const small = document.createElement("canvas");
  small.width = COLUMNS;
  small.height = rows;
  const ctx = small.getContext("2d", { willReadFrequently: true })!;
  ctx.drawImage(front, 0, 0, COLUMNS, rows);
  const { vertices, indices, stride } = mesh(ctx.getImageData(0, 0, COLUMNS, rows).data, COLUMNS, rows, aspect);

  gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, vertices, gl.STATIC_DRAW);
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, indices, gl.STATIC_DRAW);
  [["p", 3, 0], ["n", 3, 3], ["uv", 2, 6], ["side", 1, 8]].forEach(([name, size, offset]) => {
    const location = gl.getAttribLocation(program, name as string);
    gl.enableVertexAttribArray(location);
    gl.vertexAttribPointer(location, size as number, gl.FLOAT, false, stride * 4, (offset as number) * 4);
  });
  [front, back].forEach((image, unit) => {
    gl.activeTexture(gl.TEXTURE0 + unit);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image);
    for (const [key, value] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]] as const) {
      gl.texParameteri(gl.TEXTURE_2D, key, value);
    }
  });
  gl.uniform1i(gl.getUniformLocation(program, "front"), 0);
  gl.uniform1i(gl.getUniformLocation(program, "back"), 1);
  gl.uniform3f(gl.getUniformLocation(program, "cloth"),
    parseInt(cloth.slice(1, 3), 16) / 255, parseInt(cloth.slice(3, 5), 16) / 255, parseInt(cloth.slice(5, 7), 16) / 255);
  gl.enable(gl.DEPTH_TEST);
  const mvpAt = gl.getUniformLocation(program, "mvp");
  const turnAt = gl.getUniformLocation(program, "turn");

  let yaw = idle ? -0.6 : -0.45;
  let pitch = 0.08;
  let speed = 0;
  let drifting = idle;
  let held: { x: number; y: number; at: number } | null = null;
  let frame = 0;
  let last = 0;

  const draw = () => {
    // Draw at twice the size or more, so the cut-out edge stays smooth.
    const scale = Math.min(2.5, Math.max(2, window.devicePixelRatio || 1));
    const width = Math.round(canvas.clientWidth * scale);
    const height = Math.round(canvas.clientHeight * scale);
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }
    gl.viewport(0, 0, width, height);
    const view = width / Math.max(1, height);
    const f = 1 / Math.tan((28 * Math.PI) / 360);
    // Far enough for the whole garment to fit, even side on.
    const distance = f * Math.max(aspect / 2, 0.5 / view) * 1.12 + 0.12;
    const [cy, sy, cx, sx] = [Math.cos(yaw), Math.sin(yaw), Math.cos(pitch), Math.sin(pitch)];
    // turn = rotateX(pitch) * rotateY(yaw), column by column.
    const r = [cy, sx * sy, -cx * sy, 0, cx, sx, sy, -sx * cy, cx * cy];
    const near = 0.1;
    const far = 10;
    const a = (far + near) / (near - far);
    const b = (2 * far * near) / (near - far);
    const column = (i: number, w: number) => {
      const [x, y, z] = [r[i * 3]!, r[i * 3 + 1]!, r[i * 3 + 2]!];
      return [(f / view) * x, f * y, a * z + b * w, -z];
    };
    gl.uniformMatrix4fv(mvpAt, false, [
      ...column(0, 0), ...column(1, 0), ...column(2, 0),
      0, 0, -a * distance + b, distance,
    ]);
    gl.uniformMatrix3fv(turnAt, false, r);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.drawElements(gl.TRIANGLES, indices.length, gl.UNSIGNED_SHORT, 0);
  };

  const tick = (now: number) => {
    frame = 0;
    const dt = Math.min(0.05, last ? (now - last) / 1000 : 0.016);
    last = now;
    if (!held) {
      if (drifting) yaw += 0.55 * dt;
      yaw += speed * dt;
      speed *= Math.exp(-3 * dt);
    }
    draw();
    if (drifting || Math.abs(speed) > 0.02) frame = requestAnimationFrame(tick);
  };
  const wake = () => {
    if (!frame) { last = 0; frame = requestAnimationFrame(tick); }
  };

  const down = (e: PointerEvent) => {
    drifting = false;
    speed = 0;
    held = { x: e.clientX, y: e.clientY, at: e.timeStamp };
    canvas.setPointerCapture(e.pointerId);
  };
  const move = (e: PointerEvent) => {
    if (!held) return;
    const by = (e.clientX - held.x) * 0.012;
    yaw += by;
    pitch = Math.max(-0.35, Math.min(0.45, pitch + (e.clientY - held.y) * 0.005));
    speed = by / Math.max(0.008, (e.timeStamp - held.at) / 1000);
    held = { x: e.clientX, y: e.clientY, at: e.timeStamp };
    wake();
  };
  const up = () => {
    held = null;
    speed = idle ? Math.max(-7, Math.min(7, speed)) : 0;
    wake();
  };
  canvas.addEventListener("pointerdown", down);
  canvas.addEventListener("pointermove", move);
  canvas.addEventListener("pointerup", up);
  canvas.addEventListener("pointercancel", up);
  const resized = new ResizeObserver(wake);
  resized.observe(canvas);
  wake();

  return {
    turn: (radians) => { drifting = false; speed = 0; yaw += radians; wake(); },
    stop: () => {
      cancelAnimationFrame(frame);
      resized.disconnect();
      canvas.removeEventListener("pointerdown", down);
      canvas.removeEventListener("pointermove", move);
      canvas.removeEventListener("pointerup", up);
      canvas.removeEventListener("pointercancel", up);
    },
  };
}

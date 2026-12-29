/** Shows the goat's poses with WebGL. All of them lie decoded on the graphics chip, so a frame costs one small draw. */

/** Sheets 0-3 hold 20 poses each, 4 x 5; sheets 4-8 hold 12 each, 3 x 4. */
const MOVING = { poses: 75, perSheet: 20, columns: 4, rows: 5 };
const CALM = { perSheet: 12, columns: 3, rows: 4 };
const SHEETS = 9;
export const GOAT_SIZES = { l: { width: 640, height: 496 }, s: { width: 400, height: 310 } } as const;
export type GoatSize = keyof typeof GOAT_SIZES;

export type GoatPainter = { show: (pose: number, next: number, mix: number) => void; free: () => void };

export function goatCell(pose: number): { sheet: number; x: number; y: number; width: number; height: number } {
  const moving = pose < MOVING.poses;
  const { perSheet, columns, rows } = moving ? MOVING : CALM;
  const n = moving ? pose : pose - MOVING.poses;
  const cell = n % perSheet;
  return {
    sheet: Math.floor(n / perSheet) + (moving ? 0 : Math.ceil(MOVING.poses / MOVING.perSheet)),
    x: (cell % columns) / columns,
    y: Math.floor(cell / columns) / rows,
    width: 1 / columns,
    height: 1 / rows,
  };
}

const VERTEX = `
attribute vec2 corner;
uniform vec4 cell_a;
uniform vec4 cell_b;
varying vec2 at_a;
varying vec2 at_b;
void main() {
  vec2 at = vec2(corner.x * 0.5 + 0.5, 0.5 - corner.y * 0.5);
  at_a = cell_a.xy + at * cell_a.zw;
  at_b = cell_b.xy + at * cell_b.zw;
  gl_Position = vec4(corner, 0.0, 1.0);
}`;

const FRAGMENT = `
precision mediump float;
uniform sampler2D sheet_a;
uniform sampler2D sheet_b;
uniform float mixed;
varying highp vec2 at_a;
varying highp vec2 at_b;
void main() {
  gl_FragColor = mix(texture2D(sheet_a, at_a), texture2D(sheet_b, at_b), mixed);
}`;

async function loadSheet(size: GoatSize, sheet: number, signal: AbortSignal): Promise<ImageBitmap> {
  const response = await fetch(`/images/tet-goat/${size}${sheet}.webp?v=1`, { signal });
  if (!response.ok) throw new Error(`goat sheet ${sheet}: ${response.status}`);
  return createImageBitmap(await response.blob(), { premultiplyAlpha: "premultiply" });
}

const nextFrame = () => new Promise((resolve) => window.requestAnimationFrame(resolve));

/** Loads every pose. Rejects where WebGL is not available or a sheet cannot be read. */
export async function createGoatPainter(canvas: HTMLCanvasElement, size: GoatSize, signal: AbortSignal): Promise<GoatPainter> {
  const gl = canvas.getContext("webgl", { antialias: false, depth: false });
  const program = gl?.createProgram();
  if (!gl || !program) throw new Error("WebGL is not available");
  for (const [type, source] of [
    [gl.VERTEX_SHADER, VERTEX],
    [gl.FRAGMENT_SHADER, FRAGMENT],
  ] as const) {
    const shader = gl.createShader(type);
    if (!shader) throw new Error("WebGL is not available");
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    gl.attachShader(program, shader);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error("WebGL is not available");
  gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
  const corner = gl.getAttribLocation(program, "corner");
  gl.enableVertexAttribArray(corner);
  gl.vertexAttribPointer(corner, 2, gl.FLOAT, false, 0, 0);
  const uniform = (name: string) => gl.getUniformLocation(program, name);
  const [cellA, cellB, mixed] = [uniform("cell_a"), uniform("cell_b"), uniform("mixed")];
  gl.uniform1i(uniform("sheet_a"), 0);
  gl.uniform1i(uniform("sheet_b"), 1);

  const textures: WebGLTexture[] = [];
  const free = () => textures.splice(0).forEach((texture) => gl.deleteTexture(texture));
  const pending = Array.from({ length: SHEETS }, (_, sheet) => loadSheet(size, sheet, signal));
  try {
    await Promise.all(pending);
    for (const sheet of pending) {
      const bitmap = await sheet;
      // One sheet per frame, so that loading the goat does not hold up the turning envelopes.
      await nextFrame();
      signal.throwIfAborted();
      const texture = gl.createTexture();
      if (!texture) throw new Error("WebGL is not available");
      textures.push(texture);
      gl.bindTexture(gl.TEXTURE_2D, texture);
      for (const [key, value] of [
        [gl.TEXTURE_MIN_FILTER, gl.LINEAR],
        [gl.TEXTURE_MAG_FILTER, gl.LINEAR],
        [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE],
        [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE],
      ] as const) {
        gl.texParameteri(gl.TEXTURE_2D, key, value);
      }
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, bitmap);
      bitmap.close();
    }
  } catch (error) {
    free();
    throw error;
  }

  const selectCell = (unit: number, uniformAt: WebGLUniformLocation | null, pose: number) => {
    const { sheet, x, y, width, height } = goatCell(pose);
    gl.activeTexture(gl.TEXTURE0 + unit);
    gl.bindTexture(gl.TEXTURE_2D, textures[sheet]);
    gl.uniform4f(uniformAt, x, y, width, height);
  };
  return {
    show: (pose, next, mix) => {
      selectCell(0, cellA, pose);
      selectCell(1, cellB, next);
      gl.uniform1f(mixed, mix);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    },
    free,
  };
}

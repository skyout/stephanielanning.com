import * as THREE from 'three';
import { FullScreenQuad, Pass } from 'three/addons/postprocessing/Pass.js';

/*
 * Hand-painted finish, based on the anisotropic Kuwahara filter (Kyprianidis et al.).
 *
 * 1. EDGES measures which way the edges run around every pixel.
 * 2. BLUR smooths those directions so neighbouring strokes agree.
 * 3. BRUSH paints each pixel with a stretched "brush" that follows them, so strokes wrap around the shapes,
 *    then adds bristle marks, colour grading, canvas weave and a soft vignette.
 */

const VERTEX = /* glsl */ `
  varying vec2 vUv;
  void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;

const EDGES = /* glsl */ `
  uniform sampler2D src; uniform vec2 res; varying vec2 vUv;
  vec3 c(float x, float y){ return texture2D(src, vUv + vec2(x, y) / res).rgb; }
  void main(){
    vec3 u = (-c(-1.,-1.) - 2.*c(-1.,0.) - c(-1.,1.) + c(1.,-1.) + 2.*c(1.,0.) + c(1.,1.)) / 4.;
    vec3 v = (-c(-1.,-1.) - 2.*c(0.,-1.) - c(1.,-1.) + c(-1.,1.) + 2.*c(0.,1.) + c(1.,1.)) / 4.;
    gl_FragColor = vec4(dot(u, u), dot(v, v), dot(u, v), 1.0); }`;

const BLUR = /* glsl */ `
  uniform sampler2D src; uniform vec2 res, dir; varying vec2 vUv;
  void main(){ vec4 s = vec4(0.); float w = 0.;
    for (int i = -6; i <= 6; i++) { float g = exp(-float(i * i) / 18.0); s += texture2D(src, vUv + dir * float(i) / res) * g; w += g; }
    gl_FragColor = s / w; }`;

const BRUSH = /* glsl */ `
  uniform sampler2D src, tfm, tMask; uniform vec2 res; varying vec2 vUv;
  float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
  float vnoise(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.0-2.0*f);
    return mix(mix(hash(i), hash(i+vec2(1,0)), f.x), mix(hash(i+vec2(0,1)), hash(i+vec2(1,1)), f.x), f.y); }
  void main(){
    vec3 g = texture2D(tfm, vUv).xyz;
    float disc = sqrt(max(0.0, (g.x - g.y) * (g.x - g.y) + 4.0 * g.z * g.z));
    float l1 = 0.5 * (g.x + g.y + disc), l2 = 0.5 * (g.x + g.y - disc);
    vec2 t = vec2(l1 - g.x, -g.z); t = length(t) > 1e-6 ? normalize(t) : vec2(0.0, 1.0);
    float A = (l1 + l2 > 1e-6) ? (l1 - l2) / (l1 + l2) : 0.0;
    float phi = -atan(t.y, t.x), cp = cos(phi), sp = sin(phi);
    const float RAD = 5.0, ALPHA = 1.0; const int M = 9;
    float a = RAD * clamp((ALPHA + A) / ALPHA, 0.1, 1.8), b = RAD * clamp(ALPHA / (ALPHA + A), 0.1, 1.8);
    mat2 SR = mat2(0.5 / a, 0.0, 0.0, 0.5 / b) * mat2(cp, -sp, sp, cp);
    int mx = int(sqrt(a * a * cp * cp + b * b * sp * sp)), my = int(sqrt(a * a * sp * sp + b * b * cp * cp));
    float zeta = 2.0 / RAD, zc = 0.58, sz = sin(zc), eta = (zeta + cos(zc)) / (sz * sz);
    vec3 m[8]; vec3 sq[8]; float ws[8];
    for (int k = 0; k < 8; k++) { m[k] = vec3(0.); sq[k] = vec3(0.); ws[k] = 0.; }
    for (int j = -M; j <= M; j++) for (int i = -M; i <= M; i++) {
      if (abs(i) > mx || abs(j) > my) continue;
      vec2 v = SR * vec2(float(i), float(j));
      if (dot(v, v) > 0.25) continue;
      vec3 c = texture2D(src, vUv + vec2(float(i), float(j)) / res).rgb;
      float w[8]; float sum = 0.;
      float vxx = zeta - eta * v.x * v.x, vyy = zeta - eta * v.y * v.y, z;
      z = max(0., v.y + vxx); w[0] = z * z; z = max(0., -v.x + vyy); w[2] = z * z;
      z = max(0., -v.y + vxx); w[4] = z * z; z = max(0., v.x + vyy); w[6] = z * z;
      vec2 r2 = 0.70710678 * vec2(v.x - v.y, v.x + v.y);
      vxx = zeta - eta * r2.x * r2.x; vyy = zeta - eta * r2.y * r2.y;
      z = max(0., r2.y + vxx); w[1] = z * z; z = max(0., -r2.x + vyy); w[3] = z * z;
      z = max(0., -r2.y + vxx); w[5] = z * z; z = max(0., r2.x + vyy); w[7] = z * z;
      for (int k = 0; k < 8; k++) sum += w[k];
      float gw = exp(-3.125 * dot(v, v)) / max(sum, 1e-5);
      for (int k = 0; k < 8; k++) { float wk = w[k] * gw; m[k] += c * wk; sq[k] += c * c * wk; ws[k] += wk; }
    }
    vec3 acc = vec3(0.); float wt = 0.;
    for (int k = 0; k < 8; k++) {
      vec3 mk = m[k] / max(ws[k], 1e-5); vec3 sk = abs(sq[k] / max(ws[k], 1e-5) - mk * mk);
      float s2 = sk.r + sk.g + sk.b; float aw = 1.0 / (1.0 + pow(1000.0 * s2, 4.0)); acc += mk * aw; wt += aw;
    }
    // Near very bright spots every sector is "busy" and all weights are tiny, so divide by the real total:
    // a larger floor here would turn those pixels black.
    vec3 col = acc / max(wt, 1e-30);
    vec3 orig = texture2D(src, vUv).rgb;
    col = mix(col, orig, 0.85 * texture2D(tMask, vUv).r);          // keep the lettering crisp
    // bristle marks: noise smeared along the stroke direction
    vec2 q = vUv * res, dirv = vec2(t.y, -t.x); float br = 0.;
    for (int k = -5; k <= 5; k++) br += vnoise((q + dirv * float(k) * 1.6) / vec2(1.3, 1.3));
    br = br / 11.0 - 0.5;
    float l = dot(col, vec3(0.299, 0.587, 0.114));
    col += br * 0.09 * (0.35 + l);
    // palette: gentle saturation, warm golden light, cool crisp blue shadows
    col = mix(vec3(l), col, 1.1);
    float warm = smoothstep(0.05, 0.35, col.r - col.b);
    col += vec3(0.07, 0.035, -0.02) * warm * smoothstep(0.3, 0.9, l);
    col += vec3(-0.015, 0.0, 0.035) * (1.0 - warm) * (1.0 - smoothstep(0.0, 0.6, l));
    // canvas weave and a soft warm vignette
    col += (sin(q.x * 1.7) * sin(q.y * 1.7)) * 0.012 + (vnoise(q / 2.5) - 0.5) * 0.03;
    vec2 d = vUv - vec2(0.5, 0.48); float vg = smoothstep(0.85, 0.25, length(d * vec2(1.0, 1.2)));
    col *= mix(vec3(0.42, 0.48, 0.66), vec3(1.0), vg);
    gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
  }`;

function shaderQuad(fragmentShader, uniforms) {
  return new FullScreenQuad(
    new THREE.ShaderMaterial({
      vertexShader: VERTEX,
      fragmentShader,
      uniforms: { src: { value: null }, res: { value: new THREE.Vector2(1, 1) }, ...uniforms },
    }),
  );
}

export class PaintPass extends Pass {
  constructor(camera) {
    super();
    this.camera = camera;

    this.edges = shaderQuad(EDGES);
    this.blur = shaderQuad(BLUR, { dir: { value: new THREE.Vector2(1, 0) } });
    this.brush = shaderQuad(BRUSH, { tfm: { value: null }, tMask: { value: null } });

    const halfFloat = { type: THREE.HalfFloatType };
    this.edgeTarget = new THREE.WebGLRenderTarget(1, 1, halfFloat);
    this.blurTargetX = new THREE.WebGLRenderTarget(1, 1, halfFloat);
    this.blurTargetY = new THREE.WebGLRenderTarget(1, 1, halfFloat);

    // Things that must stay crisp are drawn flat white into a mask, which fades the brush out over them.
    this.maskTarget = new THREE.WebGLRenderTarget(1, 1);
    this.maskScene = new THREE.Scene();
    this.maskScene.background = new THREE.Color(0x000000);
    this.maskMaterial = new THREE.MeshBasicMaterial({ color: 0xffffff });

    this.brush.material.uniforms.tfm.value = this.blurTargetY.texture;
    this.brush.material.uniforms.tMask.value = this.maskTarget.texture;
  }

  /** Keep this mesh sharp instead of painting over it. */
  keepCrisp(mesh) {
    const copy = new THREE.Mesh(mesh.geometry, this.maskMaterial);
    copy.matrixAutoUpdate = false;
    copy.matrix.copy(mesh.matrixWorld);
    this.maskScene.add(copy);
  }

  setSize(width, height) {
    for (const target of [this.edgeTarget, this.blurTargetX, this.blurTargetY, this.maskTarget]) target.setSize(width, height);
    for (const quad of [this.edges, this.blur, this.brush]) quad.material.uniforms.res.value.set(width, height);
  }

  render(renderer, writeBuffer, readBuffer) {
    const draw = (quad, source, target) => {
      quad.material.uniforms.src.value = source.texture;
      renderer.setRenderTarget(target);
      quad.render(renderer);
    };

    renderer.setRenderTarget(this.maskTarget);
    renderer.render(this.maskScene, this.camera);

    const direction = this.blur.material.uniforms.dir.value;
    draw(this.edges, readBuffer, this.edgeTarget);
    direction.set(1, 0);
    draw(this.blur, this.edgeTarget, this.blurTargetX);
    direction.set(0, 1);
    draw(this.blur, this.blurTargetX, this.blurTargetY);
    draw(this.brush, readBuffer, this.renderToScreen ? null : writeBuffer);
  }
}

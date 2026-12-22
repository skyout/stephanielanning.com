import * as THREE from 'three';

const COUNT = 5200;
const WIDTH = 60;
const DEPTH = 50;
const HEIGHT = 22;

function flakeTexture() {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 64;
  const ctx = canvas.getContext('2d');
  const gradient = ctx.createRadialGradient(32, 32, 0, 32, 32, 32);
  gradient.addColorStop(0, 'rgba(255,255,255,1)');
  gradient.addColorStop(1, 'rgba(255,255,255,0)');
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, 64, 64);
  return new THREE.CanvasTexture(canvas);
}

/** Gentle falling snow in a box around `center`. Add `points` to the scene and call `update` every frame. */
export function createSnowfall(center) {
  const positions = new Float32Array(COUNT * 3);
  const speeds = new Float32Array(COUNT);
  for (let i = 0; i < COUNT; i++) {
    positions[i * 3] = center.x + (Math.random() - 0.5) * WIDTH;
    positions[i * 3 + 1] = Math.random() * HEIGHT;
    positions[i * 3 + 2] = center.z + (Math.random() - 0.5) * DEPTH;
    speeds[i] = 0.4 + Math.random() * 0.8;
  }

  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
  const material = new THREE.PointsMaterial({
    size: 0.14,
    map: flakeTexture(),
    transparent: true,
    opacity: 0.85,
    depthWrite: false,
  });
  const points = new THREE.Points(geometry, material);

  function update(dt, time) {
    for (let i = 0; i < COUNT; i++) {
      positions[i * 3] += Math.sin(time * 0.6 + i) * 0.15 * dt;
      positions[i * 3 + 1] -= speeds[i] * dt;
      if (positions[i * 3 + 1] < 0) positions[i * 3 + 1] = HEIGHT;
    }
    geometry.attributes.position.needsUpdate = true;
  }

  return { points, update };
}

import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';

import modelUrl from './assets/christmas-house.glb?url';
import { setupMusic } from './music.js';
import { PaintPass } from './paint-pass.js';
import { createSnowfall } from './snowfall.js';

const { degToRad, radToDeg } = THREE.MathUtils;

const TWILIGHT = 0x1a2b4c;
// Opening view: from the driveway, looking into the inside corner of the house toward the main window.
const TARGET = new THREE.Vector3(0.55, 3.0, 1.03);
const DISTANCE = 25;
const AZIMUTH = degToRad(41.5);
const ELEVATION = degToRad(6);
const SWING = degToRad(18); // how far a drag can turn either way; the scene is only built for the front
const DRIFT = degToRad(10); // slow side-to-side drift when nobody is dragging

const canvas = document.getElementById('scene');
const hint = document.getElementById('hint');
// Add ?paint=0 to the address to see the plain 3D render without the brushstroke filter.
const painted = new URLSearchParams(location.search).get('paint') !== '0';

function showHint(text) {
  hint.textContent = text;
  hint.classList.add('visible');
}

function showError(message, error) {
  showHint(message);
  console.error(error);
}

function start() {
  // ---------------------------------------------------------------- renderer, scene, camera
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
  const smallScreen = Math.min(innerWidth, innerHeight) < 700;
  const maxPixelRatio = painted ? (smallScreen ? 1 : 1.25) : 2; // the brush filter is heavy, so cap its resolution
  renderer.setPixelRatio(Math.min(devicePixelRatio, maxPixelRatio));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 0.92;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(TWILIGHT);
  scene.fog = new THREE.FogExp2(TWILIGHT, 0.011);
  scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture;
  scene.environmentIntensity = 0.08;
  scene.add(new THREE.HemisphereLight(0x5a78b0, 0x0c1426, 0.42)); // soft, cool ambient light

  const camera = new THREE.PerspectiveCamera(38, 1, 0.1, 800);
  camera.position
    .setFromSphericalCoords(DISTANCE, Math.PI / 2 - ELEVATION, AZIMUTH)
    .add(TARGET);

  const controls = new OrbitControls(camera, canvas);
  controls.target.copy(TARGET);
  controls.enableDamping = true;
  controls.dampingFactor = 0.06;
  controls.enablePan = false;
  controls.rotateSpeed = 0.5;
  controls.minDistance = 17;
  controls.maxDistance = 34;
  controls.minAzimuthAngle = AZIMUTH - SWING;
  controls.maxAzimuthAngle = AZIMUTH + SWING;
  controls.minPolarAngle = degToRad(74);
  controls.maxPolarAngle = degToRad(90);
  controls.update();

  const snowfall = createSnowfall(TARGET);
  scene.add(snowfall.points);

  // ---------------------------------------------------------------- post-processing: glow, then brushstrokes
  const composer = new EffectComposer(renderer);
  composer.addPass(new RenderPass(scene, camera));
  composer.addPass(new UnrealBloomPass(new THREE.Vector2(innerWidth, innerHeight), 0.42, 0.5, 0.87));
  composer.addPass(new OutputPass());
  const paint = painted ? new PaintPass(camera) : null;
  if (paint) composer.addPass(paint);

  function resize() {
    const aspect = innerWidth / innerHeight;
    camera.aspect = aspect;
    // On tall phone screens, widen the view so the whole house and the lettering still fit.
    camera.fov = aspect >= 1.3 ? 38 : Math.min(72, radToDeg(2 * Math.atan((Math.tan(degToRad(19)) * 1.15) / aspect)));
    camera.updateProjectionMatrix();
    renderer.setSize(innerWidth, innerHeight);
    composer.setSize(innerWidth, innerHeight);
  }
  resize();
  addEventListener('resize', resize);

  // ---------------------------------------------------------------- the house
  function onModel({ scene: model }) {
    model.updateMatrixWorld(true);
    model.traverse((object) => {
      if (object.isPointLight) {
        object.distance = 9;
        object.decay = 2;
      }
      if (!object.isMesh) return;
      const material = object.material.name;
      if (material === 'TwilightSky') {
        object.material.fog = false;
        object.material.depthWrite = false;
        object.renderOrder = -1;
      }
      // The lettering and the little light bulbs stay crisp under the brush filter.
      if (material === 'SoftWhiteLetters' || material.startsWith('Bulb_')) paint?.keepCrisp(object);
    });
    scene.add(model);

    renderer.setAnimationLoop(frame);
    document.body.classList.add('ready');
    showHint('Drag to look around');
  }

  showHint('Lighting the windows…');
  new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).load(
    modelUrl,
    onModel,
    ({ loaded, total }) => {
      if (total) showHint(`Lighting the windows… ${Math.min(100, Math.round((100 * loaded) / total))}%`);
    },
    (error) => showError('Sorry, the card could not load. Please refresh to try again.', error),
  );

  // ---------------------------------------------------------------- animation
  const clock = new THREE.Clock();
  const offset = new THREE.Vector3();
  const spherical = new THREE.Spherical();
  let dragging = false;
  let idle = 0;
  controls.addEventListener('start', () => {
    dragging = true;
    hint.classList.remove('visible');
  });
  controls.addEventListener('end', () => {
    dragging = false;
    idle = 0;
  });

  function frame() {
    const dt = Math.min(clock.getDelta(), 0.05);
    const time = clock.elapsedTime;
    snowfall.update(dt, time);

    if (!dragging) idle += dt;
    if (!dragging && idle > 4) {
      spherical.setFromVector3(offset.copy(camera.position).sub(TARGET));
      spherical.theta += (AZIMUTH + Math.sin(time * 0.12) * DRIFT - spherical.theta) * 0.01;
      camera.position.setFromSpherical(spherical).add(TARGET);
    }
    controls.update();
    composer.render();
  }
}

setupMusic(document.getElementById('music'));
try {
  start();
} catch (error) {
  showError('Sorry, this card needs a browser with 3D graphics (WebGL) turned on.', error);
}

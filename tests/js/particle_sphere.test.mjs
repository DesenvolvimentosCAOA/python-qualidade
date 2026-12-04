import test from 'node:test';
import assert from 'node:assert/strict';

import {
  PARTICLE_SPHERE_PRESET,
  clampPitch,
  createFibonacciPositions,
  deriveParticleSphereSettings,
  radialForce,
} from '../../static/js/system/particle_sphere_model.mjs';
import { AdditiveBlending, Matrix4, Vector3 } from 'three';
import { mountParticleSphere } from '../../static/js/system/particle_sphere.mjs';


function createEventTarget() {
  const listeners = new Map();
  return {
    listeners,
    addEventListener(type, handler) {
      if (!listeners.has(type)) listeners.set(type, new Set());
      listeners.get(type).add(handler);
    },
    removeEventListener(type, handler) {
      listeners.get(type)?.delete(handler);
      if (listeners.get(type)?.size === 0) listeners.delete(type);
    },
    dispatch(type, event = {}) {
      for (const handler of listeners.get(type) ?? []) handler(event);
    },
  };
}


function createThreeEnvironment({ width = 1000, height = 648, reducedMotion = false } = {}) {
  const canvasTarget = createEventTarget();
  const documentTarget = createEventTarget();
  const frames = new Map();
  let nextFrameId = 1;
  const fake = {
    width,
    height,
    cancelledFrames: [],
    container: {
      children: [],
      getBoundingClientRect: () => ({ left: 0, top: 0, width, height }),
      appendChild(child) { this.children.push(child); child.parentNode = this; },
      removeChild(child) {
        this.children = this.children.filter((candidate) => candidate !== child);
        child.parentNode = null;
      },
    },
    canvas: {
      ...canvasTarget,
      style: {},
      parentNode: null,
      setPointerCapture() {},
      releasePointerCapture() {},
      getBoundingClientRect: () => ({ left: 0, top: 0, width, height }),
    },
    document: { ...documentTarget, hidden: false },
    rendererDisposed: false,
    rendererSize: null,
    latestScene: null,
    latestCamera: null,
  };

  fake.renderer = {
    domElement: fake.canvas,
    setClearColor() {},
    setPixelRatio(value) { fake.pixelRatio = value; },
    setSize(renderWidth, renderHeight) {
      fake.rendererSize = { width: renderWidth, height: renderHeight };
    },
    render(scene, camera) {
      fake.latestScene = scene;
      fake.latestCamera = camera;
      scene.updateMatrixWorld(true);
      camera.updateMatrixWorld(true);
    },
    dispose() { fake.rendererDisposed = true; },
    forceContextLoss() {},
  };

  fake.environment = {
    createRenderer: () => fake.renderer,
    document: fake.document,
    devicePixelRatio: 3,
    reducedMotion,
    requestFrame(callback) {
      const id = nextFrameId;
      nextFrameId += 1;
      frames.set(id, callback);
      return id;
    },
    cancelFrame(id) {
      fake.cancelledFrames.push(id);
      frames.delete(id);
    },
    now: () => 0,
  };

  fake.runFrame = (timestamp) => {
    const entry = frames.entries().next().value;
    assert.ok(entry, 'expected an animation frame to be scheduled');
    const [id, callback] = entry;
    frames.delete(id);
    callback(timestamp);
  };
  fake.dispatchCanvas = (type, event = {}) => {
    fake.canvas.dispatch(type, {
      clientX: width / 2,
      clientY: height / 2,
      pointerId: 1,
      cancelable: true,
      preventDefault() {},
      ...event,
    });
  };

  return fake;
}


function captureInstancePositions(mesh) {
  const matrix = new Matrix4();
  const position = new Vector3();
  const positions = [];
  for (let index = 0; index < mesh.count; index += 1) {
    mesh.getMatrixAt(index, matrix);
    position.setFromMatrixPosition(matrix);
    positions.push([position.x, position.y, position.z]);
  }
  return positions;
}


function maximumDisplacement(before, after) {
  let maximum = 0;
  for (let index = 0; index < before.length; index += 1) {
    maximum = Math.max(maximum, Math.hypot(
      after[index][0] - before[index][0],
      after[index][1] - before[index][1],
      after[index][2] - before[index][2],
    ));
  }
  return maximum;
}


function particleScreenState(fake, group, localPosition) {
  const world = new Vector3(...localPosition).applyMatrix4(group.matrixWorld);
  const projected = world.clone().project(fake.latestCamera);
  const canvasWidth = fake.width * 2.5;
  const canvasHeight = fake.height * 2.5;
  return {
    x: (projected.x * 0.5 + 0.5) * canvasWidth - (canvasWidth - fake.width) / 2,
    y: (-projected.y * 0.5 + 0.5) * canvasHeight - (canvasHeight - fake.height) / 2,
    z: world.z,
  };
}


function centralFrontParticle(fake, group, positions) {
  return positions
    .map((position, index) => ({
      index,
      ...particleScreenState(fake, group, position),
    }))
    .filter((particle) => (
      particle.z > 0
      && particle.x > 100
      && particle.x < fake.width - 100
      && particle.y > 100
      && particle.y < fake.height - 100
    ))
    .sort((left, right) => right.z - left.z)[0];
}


test('custom-style preset keeps every approved control value', () => {
  assert.deepEqual(PARTICLE_SPHERE_PRESET, {
    particlesCount: 2026,
    particleScale: 5,
    rotationDirection: 'clockwise',
    speed: 15,
    scale: 10,
    drag: true,
    smoothing: 0,
    dragSpeed: 12,
    stopOnHover: false,
    cursorOn: true,
    cursorRadiusUI: 75,
    cursorStrengthUI: 10,
    clickForce: 10,
    sphereColor: '#0DFF00',
  });
});


test('derived settings reproduce Originkit mappings', () => {
  const settings = deriveParticleSphereSettings(PARTICLE_SPHERE_PRESET);

  assert.ok(Math.abs(settings.rotationSpeed - 0.07222222222222223) < 1e-12);
  assert.equal(settings.scaleMultiplier, 1.25);
  assert.ok(Math.abs(settings.particleSize - 0.05) < 1e-12);
  assert.ok(Math.abs(settings.dragSensitivity - 0.0238) < 1e-12);
  assert.equal(settings.cursorRadius, 75);
  assert.equal(settings.cursorStrength, 15);
  assert.equal(settings.lerpFactor, 1);
  assert.equal(settings.velocityDecay, 0.7);
});


test('Fibonacci positions contain exactly 2026 points on the scaled sphere', () => {
  const positions = createFibonacciPositions(2026, 1.25);

  assert.equal(positions.length, 2026 * 3);
  for (const index of [0, 1012, 2025]) {
    const offset = index * 3;
    assert.ok(Math.abs(Math.hypot(
      positions[offset], positions[offset + 1], positions[offset + 2],
    ) - 1.25) < 1e-5);
  }
});


test('Fibonacci positions handle empty and single-point spheres', () => {
  assert.equal(createFibonacciPositions(0, 1).length, 0);
  assert.deepEqual([...createFibonacciPositions(1, 2)], [0, 2, 0]);
});


test('radial force falls to zero at the edge and pitch stays bounded', () => {
  assert.equal(radialForce(0, 75, 10), 10);
  assert.equal(radialForce(75, 75, 10), 0);
  assert.equal(radialForce(80, 75, 10), 0);
  assert.equal(clampPitch(Math.PI), Math.PI / 2);
  assert.equal(clampPitch(-Math.PI), -Math.PI / 2);
});


test('mount creates the exact green 2026-particle instanced sphere', () => {
  const fake = createThreeEnvironment();
  const controller = mountParticleSphere(fake.container, undefined, fake.environment);

  fake.runFrame(16.67);
  const mesh = fake.latestScene.getObjectByName('database-particle-sphere');
  assert.equal(mesh.count, 2026);
  assert.equal(mesh.material.color.getHexString().toUpperCase(), '0DFF00');
  assert.equal(mesh.material.blending, AdditiveBlending);
  assert.deepEqual(fake.rendererSize, { width: 2500, height: 1620 });
  assert.equal(fake.pixelRatio, 2);
  controller.destroy();
});


test('auto rotation remains active when reduced motion is reported', () => {
  const fake = createThreeEnvironment({ reducedMotion: true });
  const controller = mountParticleSphere(fake.container, undefined, fake.environment);

  fake.runFrame(16.67);
  const group = fake.latestScene.getObjectByName('database-particle-group');
  const firstRotation = group.rotation.y;
  fake.runFrame(33.34);
  assert.ok(group.rotation.y > firstRotation);
  controller.destroy();
});


test('destroy cancels frames, removes listeners and disposes WebGL resources', () => {
  const fake = createThreeEnvironment();
  const controller = mountParticleSphere(fake.container, undefined, fake.environment);

  assert.ok(fake.canvas.listeners.size > 0);
  controller.destroy();
  assert.ok(fake.cancelledFrames.length > 0);
  assert.equal(fake.canvas.listeners.size, 0);
  assert.equal(fake.rendererDisposed, true);
  assert.equal(fake.container.children.length, 0);
});


test('drag speed 12 rotates immediately and smoothing zero adds no throw', () => {
  const fake = createThreeEnvironment();
  const controller = mountParticleSphere(fake.container, undefined, fake.environment);
  fake.runFrame(16.67);
  const group = fake.latestScene.getObjectByName('database-particle-group');

  fake.dispatchCanvas('pointerdown', { clientX: 500, clientY: 300 });
  fake.dispatchCanvas('pointermove', { clientX: 560, clientY: 330 });
  fake.runFrame(33.34);
  const dragged = { x: group.rotation.x, y: group.rotation.y };
  assert.ok(dragged.x > 0);
  assert.ok(dragged.y > 0.5);

  fake.dispatchCanvas('pointerup', { clientX: 560, clientY: 330 });
  fake.runFrame(50.01);
  assert.equal(group.rotation.x, dragged.x);
  assert.ok(group.rotation.y > dragged.y);
  controller.destroy();
});


test('cursor repels only front particles within 75 pixels', () => {
  const fake = createThreeEnvironment();
  const controller = mountParticleSphere(fake.container, undefined, fake.environment);
  fake.runFrame(16.67);
  const mesh = fake.latestScene.getObjectByName('database-particle-sphere');
  const group = fake.latestScene.getObjectByName('database-particle-group');
  const before = captureInstancePositions(mesh);
  const cursorTarget = centralFrontParticle(fake, group, before);
  assert.ok(cursorTarget);
  const backIndices = before
    .map((position, index) => ({ index, ...particleScreenState(fake, group, position) }))
    .filter((particle) => particle.z <= 0)
    .map((particle) => particle.index);

  fake.dispatchCanvas('pointermove', {
    clientX: cursorTarget.x + 10,
    clientY: cursorTarget.y,
  });
  fake.runFrame(33.34);
  const after = captureInstancePositions(mesh);

  assert.ok(maximumDisplacement(before, after) > 0);
  for (const index of backIndices) assert.deepEqual(after[index], before[index]);
  controller.destroy();
});


test('click force 10 scatters in 3D, accumulates, and returns', () => {
  function displacementForClicks(clickCount, settleFrames = 0) {
    const fake = createThreeEnvironment();
    const controller = mountParticleSphere(fake.container, undefined, fake.environment);
    fake.runFrame(16.67);
    const mesh = fake.latestScene.getObjectByName('database-particle-sphere');
    const group = fake.latestScene.getObjectByName('database-particle-group');
    const baseline = captureInstancePositions(mesh);
    const target = centralFrontParticle(fake, group, baseline);
    for (let click = 0; click < clickCount; click += 1) {
      fake.dispatchCanvas('click', { clientX: target.x + 10, clientY: target.y });
    }
    fake.runFrame(33.34);
    const firstDisplacement = maximumDisplacement(
      baseline,
      captureInstancePositions(mesh),
    );
    for (let frame = 0; frame < settleFrames; frame += 1) {
      fake.runFrame(50.01 + frame * 16.67);
    }
    const settledDisplacement = maximumDisplacement(
      baseline,
      captureInstancePositions(mesh),
    );
    controller.destroy();
    return { firstDisplacement, settledDisplacement };
  }

  const single = displacementForClicks(1, 220);
  const double = displacementForClicks(2);
  assert.ok(single.firstDisplacement > 0);
  assert.ok(double.firstDisplacement > single.firstDisplacement * 1.9);
  assert.ok(single.settledDisplacement < 0.01);
});

import {
  AdditiveBlending,
  Color,
  Group,
  InstancedMesh,
  Matrix4,
  MeshBasicMaterial,
  PerspectiveCamera,
  Scene,
  SphereGeometry,
  SRGBColorSpace,
  Vector3,
  WebGLRenderer,
} from 'three';

import {
  PARTICLE_SPHERE_PRESET,
  clampPitch,
  createFibonacciPositions,
  deriveParticleSphereSettings,
} from './particle_sphere_model.mjs';


const CANVAS_OVERFLOW_MULTIPLIER = 2.5;
const BASE_FOV = 50;
const TARGET_FRAME_MS = 1000 / 60;
const CURSOR_FRICTION = 0.94;
const RETURN_FORCE = 0.015;
const SCATTER_FRICTION = 0.95;


function noopController() {
  return Object.freeze({ destroy() {} });
}


function adjustedFieldOfView() {
  return 2 * Math.atan(
    Math.tan((BASE_FOV * Math.PI) / 360) * CANVAS_OVERFLOW_MULTIPLIER,
  ) * (180 / Math.PI);
}


export function mountParticleSphere(container, options = {}, environment = {}) {
  if (!container?.appendChild || !container?.getBoundingClientRect) {
    return noopController();
  }

  const settings = deriveParticleSphereSettings({
    ...PARTICLE_SPHERE_PRESET,
    ...(options ?? {}),
  });
  const hostWindow = environment.window ?? globalThis.window ?? null;
  const hostDocument = environment.document ?? globalThis.document ?? null;
  const requestFrame = environment.requestFrame
    ?? hostWindow?.requestAnimationFrame?.bind(hostWindow)
    ?? ((callback) => globalThis.setTimeout(() => callback(Date.now()), TARGET_FRAME_MS));
  const cancelFrame = environment.cancelFrame
    ?? hostWindow?.cancelAnimationFrame?.bind(hostWindow)
    ?? globalThis.clearTimeout;
  const now = environment.now
    ?? (() => globalThis.performance?.now?.() ?? Date.now());
  const createRenderer = environment.createRenderer
    ?? ((rendererOptions) => new WebGLRenderer(rendererOptions));

  let renderer;
  try {
    renderer = createRenderer({ antialias: true, alpha: true });
  } catch {
    return noopController();
  }
  if (!renderer?.domElement) return noopController();

  const scene = new Scene();
  const camera = new PerspectiveCamera(adjustedFieldOfView(), 1, 0.1, 1000);
  camera.position.z = Math.max(3, settings.scaleMultiplier + 1);

  const basePositions = createFibonacciPositions(
    settings.particlesCount,
    settings.scaleMultiplier,
  );
  const displacements = new Float32Array(basePositions.length);
  const scatterVelocities = new Float32Array(basePositions.length);
  const geometry = new SphereGeometry(settings.particleSize * 0.15, 8, 8);
  const material = new MeshBasicMaterial({
    color: new Color(settings.sphereColor),
    blending: AdditiveBlending,
  });
  const mesh = new InstancedMesh(
    geometry,
    material,
    settings.particlesCount,
  );
  mesh.name = 'database-particle-sphere';

  const instanceMatrix = new Matrix4();
  for (let index = 0; index < settings.particlesCount; index += 1) {
    const offset = index * 3;
    instanceMatrix.makeTranslation(
      basePositions[offset],
      basePositions[offset + 1],
      basePositions[offset + 2],
    );
    mesh.setMatrixAt(index, instanceMatrix);
  }
  mesh.instanceMatrix.needsUpdate = true;

  const group = new Group();
  group.name = 'database-particle-group';
  group.add(mesh);
  scene.add(group);

  const canvas = renderer.domElement;
  canvas.style.position = 'absolute';
  canvas.style.display = 'block';
  canvas.style.cursor = 'grab';
  canvas.style.touchAction = 'pan-y';
  container.appendChild(canvas);

  renderer.setClearColor?.(0x000000, 0);
  renderer.setPixelRatio?.(Math.min(
    Math.max(1, environment.devicePixelRatio ?? hostWindow?.devicePixelRatio ?? 1),
    2,
  ));
  if ('outputColorSpace' in renderer) renderer.outputColorSpace = SRGBColorSpace;

  let destroyed = false;
  let frameId = null;
  let lastFrameTime = now();
  let resizeObserver = null;
  const removers = [];
  let canvasWidth = 1;
  let canvasHeight = 1;
  let offsetX = 0;
  let offsetY = 0;
  let isDragging = false;
  let isHovering = false;
  let activePointerId = null;
  let lastPointerX = 0;
  let lastPointerY = 0;
  let lastDragTime = 0;
  let dragMoved = false;
  let cursorX = null;
  let cursorY = null;
  let rotationYaw = 0;
  let rotationPitch = 0;
  let targetYaw = 0;
  let targetPitch = 0;
  let yawVelocity = 0;
  let pitchVelocity = 0;

  const localPosition = new Vector3();
  const worldPosition = new Vector3();
  const projectedPosition = new Vector3();
  const cameraRight = new Vector3();
  const cameraUp = new Vector3();
  const worldRepulsion = new Vector3();
  const localRepulsion = new Vector3();
  const clickRay = new Vector3();
  const cameraWorldPosition = new Vector3();
  const clickDirection = new Vector3();
  const clickWorldPosition = new Vector3();
  const radialDirection = new Vector3();
  const inverseGroupMatrix = new Matrix4();

  function listen(target, type, handler, listenerOptions) {
    if (!target?.addEventListener) return;
    target.addEventListener(type, handler, listenerOptions);
    removers.push(() => target.removeEventListener(type, handler, listenerOptions));
  }

  function resize() {
    const rect = container.getBoundingClientRect();
    const width = Math.max(1, Number(rect.width) || 1);
    const height = Math.max(1, Number(rect.height) || 1);
    canvasWidth = width * CANVAS_OVERFLOW_MULTIPLIER;
    canvasHeight = height * CANVAS_OVERFLOW_MULTIPLIER;
    offsetX = (canvasWidth - width) / 2;
    offsetY = (canvasHeight - height) / 2;

    renderer.setSize(canvasWidth, canvasHeight, false);
    canvas.style.left = `-${offsetX}px`;
    canvas.style.top = `-${offsetY}px`;
    canvas.style.width = `${canvasWidth}px`;
    canvas.style.height = `${canvasHeight}px`;
    camera.aspect = canvasWidth / canvasHeight;
    camera.fov = adjustedFieldOfView();
    camera.updateProjectionMatrix();
  }

  function schedule() {
    if (destroyed || frameId !== null || hostDocument?.hidden) return;
    frameId = requestFrame(animate);
  }

  function animate(timestamp) {
    frameId = null;
    if (destroyed || hostDocument?.hidden) return;
    const frameTime = Number.isFinite(timestamp) ? timestamp : now();
    const deltaFactor = Math.min(4, Math.max(0, (frameTime - lastFrameTime) / TARGET_FRAME_MS));
    lastFrameTime = frameTime;

    if (
      !isDragging
      && settings.rotationSpeed !== 0
      && (!settings.stopOnHover || !isHovering)
    ) {
      targetYaw += settings.rotationSpeed * 0.1 * deltaFactor;
    }

    if (!isDragging && settings.smoothing > 0) {
      targetYaw += yawVelocity * deltaFactor;
      targetPitch = clampPitch(targetPitch + pitchVelocity * deltaFactor);
      const velocityFactor = Math.pow(settings.velocityDecay, deltaFactor);
      yawVelocity *= velocityFactor;
      pitchVelocity *= velocityFactor;
    }

    const timeLerpFactor = 1 - Math.pow(1 - settings.lerpFactor, deltaFactor);
    rotationYaw += (targetYaw - rotationYaw) * timeLerpFactor;
    rotationPitch = clampPitch(
      rotationPitch + (targetPitch - rotationPitch) * timeLerpFactor,
    );
    group.rotation.y = rotationYaw;
    group.rotation.x = rotationPitch;
    group.updateMatrixWorld(true);
    camera.updateMatrixWorld(true);

    applyParticlePhysics(deltaFactor);
    renderer.render(scene, camera);
    schedule();
  }

  function applyParticlePhysics(deltaFactor) {
    const cursorFriction = Math.pow(CURSOR_FRICTION, deltaFactor);
    const returnMultiplier = Math.max(
      0,
      1 - RETURN_FORCE * settings.speedN * deltaFactor,
    );
    const scatterFriction = Math.pow(SCATTER_FRICTION, deltaFactor);
    const cursorActive = settings.cursorOn && cursorX !== null && cursorY !== null;

    if (cursorActive) {
      cameraRight.setFromMatrixColumn(camera.matrixWorld, 0).normalize();
      cameraUp.setFromMatrixColumn(camera.matrixWorld, 1).normalize();
      inverseGroupMatrix.copy(group.matrixWorld).invert();
    }

    for (let index = 0; index < settings.particlesCount; index += 1) {
      const offset = index * 3;
      const baseX = basePositions[offset];
      const baseY = basePositions[offset + 1];
      const baseZ = basePositions[offset + 2];

      if (cursorActive) {
        localPosition.set(
          baseX + displacements[offset],
          baseY + displacements[offset + 1],
          baseZ + displacements[offset + 2],
        );
        worldPosition.copy(localPosition).applyMatrix4(group.matrixWorld);
        projectedPosition.copy(worldPosition).project(camera);
        const screenX = (projectedPosition.x * 0.5 + 0.5) * canvasWidth;
        const screenY = (-projectedPosition.y * 0.5 + 0.5) * canvasHeight;
        const dx = cursorX - screenX;
        const dy = cursorY - screenY;
        const distanceSquared = dx * dx + dy * dy;

        if (
          worldPosition.z > 0
          && distanceSquared > 0
          && distanceSquared < settings.cursorRadius * settings.cursorRadius
        ) {
          const distance = Math.sqrt(distanceSquared);
          const force = (settings.cursorRadius - distance) / settings.cursorRadius;
          const angle = Math.atan2(dy, dx);
          const repulsion2D = force
            * settings.cursorStrength
            * settings.speedN
            * deltaFactor;
          worldRepulsion
            .copy(cameraRight)
            .multiplyScalar(-Math.cos(angle) * repulsion2D * 0.01)
            .addScaledVector(cameraUp, Math.sin(angle) * repulsion2D * 0.01);
          localRepulsion.copy(worldRepulsion).applyMatrix4(inverseGroupMatrix);
          displacements[offset] += localRepulsion.x;
          displacements[offset + 1] += localRepulsion.y;
          displacements[offset + 2] += localRepulsion.z;
        }
      }

      displacements[offset] *= cursorFriction * returnMultiplier;
      displacements[offset + 1] *= cursorFriction * returnMultiplier;
      displacements[offset + 2] *= cursorFriction * returnMultiplier;

      displacements[offset] += scatterVelocities[offset] * deltaFactor * 0.1;
      displacements[offset + 1] += scatterVelocities[offset + 1] * deltaFactor * 0.1;
      displacements[offset + 2] += scatterVelocities[offset + 2] * deltaFactor * 0.1;
      const scatterMultiplier = scatterFriction * returnMultiplier;
      scatterVelocities[offset] *= scatterMultiplier;
      scatterVelocities[offset + 1] *= scatterMultiplier;
      scatterVelocities[offset + 2] *= scatterMultiplier;

      instanceMatrix.makeTranslation(
        baseX + displacements[offset],
        baseY + displacements[offset + 1],
        baseZ + displacements[offset + 2],
      );
      mesh.setMatrixAt(index, instanceMatrix);
    }
    mesh.instanceMatrix.needsUpdate = true;
  }

  function onVisibilityChange() {
    if (hostDocument?.hidden) {
      if (frameId !== null) cancelFrame(frameId);
      frameId = null;
      return;
    }
    lastFrameTime = now();
    schedule();
  }

  function pointerInCanvas(event) {
    const rect = container.getBoundingClientRect();
    const x = Number(event.clientX) - rect.left;
    const y = Number(event.clientY) - rect.top;
    return {
      x,
      y,
      inside: x >= 0 && x <= rect.width && y >= 0 && y <= rect.height,
    };
  }

  function trackCursor(event) {
    const pointer = pointerInCanvas(event);
    if (!pointer.inside) {
      cursorX = null;
      cursorY = null;
      return pointer;
    }
    cursorX = pointer.x + offsetX;
    cursorY = pointer.y + offsetY;
    return pointer;
  }

  function onPointerEnter(event) {
    isHovering = true;
    trackCursor(event);
  }

  function onPointerDown(event) {
    const pointer = trackCursor(event);
    if (!settings.drag || !pointer.inside) return;
    isDragging = true;
    activePointerId = event.pointerId;
    lastPointerX = Number(event.clientX);
    lastPointerY = Number(event.clientY);
    lastDragTime = now();
    dragMoved = false;
    yawVelocity = 0;
    pitchVelocity = 0;
    canvas.style.cursor = 'grabbing';
    canvas.setPointerCapture?.(event.pointerId);
  }

  function onPointerMove(event) {
    trackCursor(event);
    if (!isDragging || event.pointerId !== activePointerId) return;

    const currentX = Number(event.clientX);
    const currentY = Number(event.clientY);
    const dx = currentX - lastPointerX;
    const dy = currentY - lastPointerY;
    const currentTime = now();
    const elapsed = currentTime - lastDragTime;
    targetYaw += dx * settings.dragSensitivity;
    targetPitch = clampPitch(targetPitch + dy * settings.dragSensitivity);
    dragMoved ||= Math.hypot(dx, dy) > 4;

    if (settings.smoothing > 0 && elapsed > 0) {
      const timeNormalization = TARGET_FRAME_MS / elapsed;
      yawVelocity = dx * settings.dragSensitivity * 0.3 * timeNormalization;
      pitchVelocity = dy * settings.dragSensitivity * 0.3 * timeNormalization;
    } else {
      yawVelocity = 0;
      pitchVelocity = 0;
    }

    lastPointerX = currentX;
    lastPointerY = currentY;
    lastDragTime = currentTime;
    if (Math.abs(dx) > Math.abs(dy) + 4 && event.cancelable) {
      event.preventDefault?.();
    }
  }

  function finishPointer(event) {
    if (!isDragging || event.pointerId !== activePointerId) return;
    canvas.releasePointerCapture?.(event.pointerId);
    isDragging = false;
    activePointerId = null;
    canvas.style.cursor = 'grab';
    if (settings.smoothing === 0) {
      yawVelocity = 0;
      pitchVelocity = 0;
    }
  }

  function onPointerLeave() {
    isHovering = false;
    if (!isDragging) {
      cursorX = null;
      cursorY = null;
    }
  }

  function onClick(event) {
    if (!settings.cursorOn || !settings.clickForce || dragMoved) {
      dragMoved = false;
      return;
    }
    const pointer = pointerInCanvas(event);
    if (!pointer.inside) return;

    group.updateMatrixWorld(true);
    camera.updateMatrixWorld(true);
    const clickX = pointer.x + offsetX;
    const clickY = pointer.y + offsetY;
    const ndcX = (clickX / canvasWidth) * 2 - 1;
    const ndcY = 1 - (clickY / canvasHeight) * 2;
    clickRay.set(ndcX, ndcY, 0.5).unproject(camera);
    cameraWorldPosition.setFromMatrixPosition(camera.matrixWorld);
    clickDirection.subVectors(clickRay, cameraWorldPosition).normalize();
    clickWorldPosition
      .copy(cameraWorldPosition)
      .addScaledVector(clickDirection, cameraWorldPosition.length());
    inverseGroupMatrix.copy(group.matrixWorld).invert();

    for (let index = 0; index < settings.particlesCount; index += 1) {
      const offset = index * 3;
      localPosition.set(
        basePositions[offset] + displacements[offset],
        basePositions[offset + 1] + displacements[offset + 1],
        basePositions[offset + 2] + displacements[offset + 2],
      );
      worldPosition.copy(localPosition).applyMatrix4(group.matrixWorld);
      projectedPosition.copy(worldPosition).project(camera);
      const screenX = (projectedPosition.x * 0.5 + 0.5) * canvasWidth;
      const screenY = (-projectedPosition.y * 0.5 + 0.5) * canvasHeight;
      const dx = clickX - screenX;
      const dy = clickY - screenY;
      const distanceSquared = dx * dx + dy * dy;
      if (
        distanceSquared <= 0
        || distanceSquared >= settings.cursorRadius * settings.cursorRadius
      ) continue;

      const distance = Math.sqrt(distanceSquared);
      const force = ((settings.cursorRadius - distance) / settings.cursorRadius)
        * settings.clickForce;
      radialDirection.subVectors(worldPosition, clickWorldPosition);
      if (radialDirection.lengthSq() <= 0.000001) continue;
      worldRepulsion.copy(radialDirection).normalize().multiplyScalar(force * 0.5);
      localRepulsion.copy(worldRepulsion).applyMatrix4(inverseGroupMatrix);
      scatterVelocities[offset] += localRepulsion.x;
      scatterVelocities[offset + 1] += localRepulsion.y;
      scatterVelocities[offset + 2] += localRepulsion.z;
    }
  }

  function destroy() {
    if (destroyed) return;
    destroyed = true;
    if (frameId !== null) cancelFrame(frameId);
    frameId = null;
    resizeObserver?.disconnect?.();
    for (const remove of removers.splice(0)) remove();
    scene.remove(group);
    geometry.dispose();
    material.dispose();
    renderer.dispose?.();
    renderer.forceContextLoss?.();
    if (canvas.parentNode === container) container.removeChild(canvas);
    displacements.fill(0);
    scatterVelocities.fill(0);
  }

  resize();
  listen(canvas, 'pointerenter', onPointerEnter, { passive: true });
  listen(canvas, 'pointerdown', onPointerDown, { passive: true });
  listen(canvas, 'pointermove', onPointerMove, { passive: false });
  listen(canvas, 'pointerup', finishPointer, { passive: true });
  listen(canvas, 'pointercancel', finishPointer, { passive: true });
  listen(canvas, 'pointerleave', onPointerLeave, { passive: true });
  listen(canvas, 'click', onClick, { passive: true });
  listen(hostDocument, 'visibilitychange', onVisibilityChange, { passive: true });

  const ResizeObserverClass = environment.ResizeObserver ?? hostWindow?.ResizeObserver;
  if (ResizeObserverClass) {
    resizeObserver = new ResizeObserverClass(resize);
    resizeObserver.observe(container);
  } else {
    listen(hostWindow, 'resize', resize, { passive: true });
  }

  schedule();
  return Object.freeze({ destroy });
}


const host = typeof document === 'undefined'
  ? null
  : document.querySelector('[data-particle-sphere-webgl]');

if (host) mountParticleSphere(host);

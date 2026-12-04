export const PARTICLE_SPHERE_PRESET = Object.freeze({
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


export function mapLinear(value, inMin, inMax, outMin, outMax) {
  if (inMax === inMin) return outMin;
  return outMin + ((value - inMin) / (inMax - inMin)) * (outMax - outMin);
}


export function deriveParticleSphereSettings(preset = PARTICLE_SPHERE_PRESET) {
  const speedN = preset.speed / 10;
  const smoothingN = preset.smoothing / 10;
  const scaleN = Math.max(0, Math.min(1, preset.scale / 10));
  const dragN = preset.dragSpeed / 10;
  const sizeN = Math.max(0.1, Math.min(1, preset.particleScale / 10));
  const strengthN = Math.max(0, Math.min(1, preset.cursorStrengthUI / 10));
  const baseRotationSpeed = mapLinear(speedN, 0.1, 1, 0.01, 0.05);

  return Object.freeze({
    ...preset,
    rotationSpeed: preset.rotationDirection === 'anticlockwise'
      ? -baseRotationSpeed
      : baseRotationSpeed,
    scaleMultiplier: mapLinear(scaleN, 0, 1, 0.25, 1.25),
    particleSize: mapLinear(sizeN, 0.1, 1, 0.01, 0.1),
    dragSensitivity: mapLinear(dragN, 0, 1, 0.001, 0.02),
    cursorRadius: preset.cursorRadiusUI,
    cursorStrength: mapLinear(strengthN, 0, 1, 0, 15),
    lerpFactor: smoothingN === 0 ? 1 : mapLinear(smoothingN, 0, 1, 0.4, 0.03),
    velocityDecay: mapLinear(smoothingN, 0, 1, 0.7, 0.96),
    speedN,
  });
}


export function createFibonacciPositions(count, radius = 1) {
  const safeCount = Math.max(0, Math.floor(Number(count) || 0));
  const safeRadius = Number.isFinite(Number(radius)) ? Number(radius) : 1;
  const positions = new Float32Array(safeCount * 3);
  const goldenAngle = Math.PI * (3 - Math.sqrt(5));

  if (safeCount === 1) {
    positions[1] = safeRadius;
    return positions;
  }

  for (let index = 0; index < safeCount; index += 1) {
    const y = 1 - (index / (safeCount - 1)) * 2;
    const ringRadius = Math.sqrt(Math.max(0, 1 - y * y));
    const theta = goldenAngle * index;
    const offset = index * 3;
    positions[offset] = Math.cos(theta) * ringRadius * safeRadius;
    positions[offset + 1] = y * safeRadius;
    positions[offset + 2] = Math.sin(theta) * ringRadius * safeRadius;
  }

  return positions;
}


export function radialForce(distance, radius, strength) {
  if (radius <= 0 || distance >= radius) return 0;
  return (1 - Math.max(0, distance) / radius) * strength;
}


export function clampPitch(value) {
  return Math.max(-Math.PI / 2, Math.min(Math.PI / 2, value));
}

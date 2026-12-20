import * as THREE from "three";
import { getCachedGeometry } from "../cache.ts";

function trigHash(x: number, y: number, z: number, seed: number): number {
  const v = Math.sin(x * 12.9898 + y * 78.233 + z * 37.719 + seed * 19.13) * 43758.5453;
  return (v - Math.floor(v)) * 2 - 1;
}

export function createDisplacedClusterGeometry(
  radius: number,
  detail: number,
  seed: number,
  yScale = 0.78
): THREE.BufferGeometry {
  const key = `cluster:${radius.toFixed(3)}:${detail}:${seed}:${yScale.toFixed(3)}`;
  return getCachedGeometry(key, () => {
    const geom = new THREE.IcosahedronGeometry(radius, detail);
    const pos = geom.attributes.position;
    for (let i = 0; i < pos.count; i++) {
      const vx = pos.getX(i);
      const vy = pos.getY(i);
      const vz = pos.getZ(i);
      const n = trigHash(
        Math.round(vx * 100),
        Math.round(vy * 100),
        Math.round(vz * 100),
        seed
      );
      const factor = 1 + n * 0.22;
      const droop = vy < 0 ? 1.06 : 0.94;
      pos.setXYZ(i, vx * factor, vy * factor * yScale * droop, vz * factor);
    }
    pos.needsUpdate = true;
    geom.computeVertexNormals();
    return geom;
  });
}

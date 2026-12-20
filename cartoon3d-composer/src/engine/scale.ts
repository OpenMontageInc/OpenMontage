/**
 * Real-world metric scale constants (1 Three.js unit = 1 meter)
 * and deterministic surface-grounding registry (`groundAt`).
 */
export const METRIC_SCALE = {
  CHARACTER_HEIGHT: 1.7,
  BABY_HEIGHT: 0.45,
  LEVER_HEIGHT: 1.35,
  PLATFORM_HEIGHT: 1.05,
  TRAIN_HEIGHT: 3.85,
  TRAIN_WIDTH: 2.9,
  TRAIN_CAR_LENGTH: 11.0,
  CANOPY_HEIGHT: 4.6,
  SIGNAL_HEIGHT: 5.2,
  TREE_HEIGHT_MIN: 5.5,
  TREE_HEIGHT_MAX: 8.5,
  LANDSLIDE_HEIGHT: 3.5,
} as const;

export interface SurfacePlate {
  name: string;
  y: number;
  x0: number;
  x1: number;
  z0: number;
  z1: number;
}

export interface SolidBox {
  name: string;
  x0: number;
  x1: number;
  y0: number;
  y1: number;
  z0: number;
  z1: number;
}

export interface SolidsRegistry {
  plates: SurfacePlate[];
  solids: SolidBox[];
  addPlate: (plate: SurfacePlate) => void;
  addSolid: (solid: SolidBox) => void;
  groundAt: (x: number, z: number, maxY?: number) => number;
}

export function groundAt(
  plates: readonly SurfacePlate[],
  x: number,
  z: number,
  fallbackY = 0,
  maxY = Infinity
): number {
  let bestY = -Infinity;
  for (const p of plates) {
    if (
      x >= p.x0 &&
      x <= p.x1 &&
      z >= p.z0 &&
      z <= p.z1 &&
      p.y <= maxY &&
      p.y > bestY
    ) {
      bestY = p.y;
    }
  }
  return bestY === -Infinity ? fallbackY : bestY;
}

export function createSolidsRegistry(): SolidsRegistry {
  const plates: SurfacePlate[] = [];
  const solids: SolidBox[] = [];
  return {
    plates,
    solids,
    addPlate(plate) {
      plates.push(plate);
    },
    addSolid(solid) {
      solids.push(solid);
    },
    groundAt(x, z, maxY = Infinity) {
      return groundAt(plates, x, z, 0, maxY);
    },
  };
}

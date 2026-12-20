import type { WorldPreset } from "../lib/schema.ts";
import { METRIC_SCALE, createSolidsRegistry } from "./scale.ts";

export function computeTrainWheelAngle(
  distanceM: number,
  wheelRadiusM = 0.55
): number {
  const r = Math.max(0.05, wheelRadiusM);
  return distanceM / r;
}

export function getWorldGroundY(
  preset: WorldPreset,
  x: number,
  z: number
): number {
  if (preset === "railway_station") {
    const reg = createSolidsRegistry();
    reg.addPlate({
      name: "ballast",
      y: 0,
      x0: -60,
      x1: 60,
      z0: -60,
      z1: 60,
    });
    reg.addPlate({
      name: "station_platform",
      y: METRIC_SCALE.PLATFORM_HEIGHT,
      x0: -14,
      x1: 14,
      z0: 1.8,
      z1: 9.0,
    });
    return reg.groundAt(x, z);
  }
  return 0;
}

export function createWorldRegistry<T>(
  builtins: Record<Exclude<WorldPreset, "custom">, T>
) {
  const customSets = new Map<string, T>();

  return {
    registerCustomSet(id: string, item: T) {
      customSets.set(id, item);
    },
    resolve(preset: WorldPreset, customSetId?: string): T {
      if (preset === "custom") {
        if (!customSetId || !customSets.has(customSetId)) {
          throw new Error(
            `Unknown customSetId "${customSetId ?? "<empty>"}" in world registry`
          );
        }
        return customSets.get(customSetId)!;
      }
      return builtins[preset];
    },
  };
}

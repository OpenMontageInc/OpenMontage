import React from "react";
import type { WorldPreset } from "../../lib/schema.ts";
import { createWorldRegistry, getWorldGroundY } from "../worldMath.ts";
import { RailwayWorld, type WorldRenderProps } from "./RailwayWorld.tsx";
import { TrainCabinWorld } from "./TrainCabinWorld.tsx";
import { CourtroomWorld, DioramaStageWorld } from "./StandardWorlds.tsx";

export type { WorldRenderProps };
export { getWorldGroundY };

const registry = createWorldRegistry<React.FC<WorldRenderProps>>({
  railway_station: RailwayWorld,
  railway_track: RailwayWorld,
  railway_switch: RailwayWorld,
  railway_landslide: RailwayWorld,
  train_cabin: TrainCabinWorld,
  diorama_stage: DioramaStageWorld,
  courtroom: CourtroomWorld,
});

export function registerCustomSet(
  id: string,
  component: React.FC<WorldRenderProps>
): void {
  registry.registerCustomSet(id, component);
}

export function resolveWorldComponent(
  preset: WorldPreset,
  customSetId?: string
): React.FC<WorldRenderProps> {
  return registry.resolve(preset, customSetId);
}

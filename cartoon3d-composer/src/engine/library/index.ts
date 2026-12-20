import React from "react";
import { resolveAssetSource } from "./catalogRegistry.ts";
import { GlbAsset } from "./GlbAsset.tsx";
import {
  BoulderCluster,
  BroadleafTree,
  LandslideMoundV3,
  OrganicPineTree,
} from "./FoliageParts.tsx";
import {
  ExpressLocomotiveV3,
  PassengerCarriageV3,
  SpokedWheel,
} from "./VehicleParts.tsx";
import {
  CabinSeatBenchV3,
  HangingLampV3,
  SignalTowerV3,
  StationCanopyV3,
  SwitchLeverV3,
  TrackBedV3,
} from "./ArchitectureParts.tsx";

export interface LibraryBuilderProps {
  position?: [number, number, number];
  rotationY?: number;
  heightM?: number;
  scale?: number;
  color?: string;
  frame?: number;
  fps?: number;
  windStrength?: number;
  [key: string]: unknown;
}

const PROCEDURAL_BUILDERS = new Map<string, React.FC<LibraryBuilderProps>>();

export function registerProceduralBuilder(
  builderId: string,
  component: React.FC<LibraryBuilderProps>
): void {
  PROCEDURAL_BUILDERS.set(builderId, component);
}

export function getRegisteredBuilderIds(): string[] {
  return Array.from(PROCEDURAL_BUILDERS.keys());
}

// Auto-register all 13 catalog builders
registerProceduralBuilder("tree_pine", OrganicPineTree);
registerProceduralBuilder("tree_broadleaf", BroadleafTree);
registerProceduralBuilder("boulder_cluster", BoulderCluster);
registerProceduralBuilder("landslide_mound", LandslideMoundV3);
registerProceduralBuilder("spoked_wheel", SpokedWheel);
registerProceduralBuilder("express_locomotive", ExpressLocomotiveV3);
registerProceduralBuilder("passenger_carriage", PassengerCarriageV3);
registerProceduralBuilder("track_bed_detailed", TrackBedV3);
registerProceduralBuilder("station_canopy_detailed", StationCanopyV3);
registerProceduralBuilder("signal_tower_detailed", SignalTowerV3);
registerProceduralBuilder("switch_lever_detailed", SwitchLeverV3);
registerProceduralBuilder("cabin_seat_bench", CabinSeatBenchV3);
registerProceduralBuilder("hanging_lamp", HangingLampV3);

export interface LibraryAssetProps extends LibraryBuilderProps {
  id: string;
  glbOverride?: string | null;
  disableGlbIds?: ReadonlySet<string>;
}

export const LibraryAsset: React.FC<LibraryAssetProps> = ({
  id,
  glbOverride,
  disableGlbIds,
  position = [0, 0, 0],
  rotationY = 0,
  heightM,
  scale = 1,
  ...rest
}) => {
  const resolved = resolveAssetSource(id, { glbOverride, disableGlbIds });
  const targetHeight = heightM ?? resolved.entry.defaultHeightM;

  if (resolved.kind === "glb") {
    const FallbackBuilder = resolved.fallbackBuilderId
      ? PROCEDURAL_BUILDERS.get(resolved.fallbackBuilderId)
      : undefined;
    const fallbackNode = FallbackBuilder
      ? React.createElement(FallbackBuilder, {
          position,
          rotationY,
          heightM: targetHeight,
          scale,
          ...rest,
        })
      : null;

    return React.createElement(GlbAsset, {
      file: resolved.glbFile,
      targetHeightM: targetHeight,
      position,
      rotationY,
      scale,
      fallback: fallbackNode,
    });
  }

  const Builder = PROCEDURAL_BUILDERS.get(resolved.builderId);
  if (!Builder) {
    return null;
  }
  return React.createElement(Builder, {
    position,
    rotationY,
    heightM: targetHeight,
    scale,
    ...rest,
  });
};

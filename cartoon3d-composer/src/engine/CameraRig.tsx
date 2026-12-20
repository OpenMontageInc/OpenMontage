import React from "react";
import { useThree } from "@react-three/fiber";
import * as THREE from "three";
import type { ShotCamera, VfxEvent } from "../lib/schema.ts";
import { computeCameraState } from "./cameraMath.ts";

export interface CameraRigProps {
  camera: ShotCamera;
  shotLocalFrame: number;
  shotDurationFrames: number;
  fps: number;
  vfxEvents: VfxEvent[];
  globalSec: number;
}

export const CameraRig: React.FC<CameraRigProps> = ({
  camera: shotCam,
  shotLocalFrame,
  shotDurationFrames,
  fps,
  vfxEvents,
  globalSec,
}) => {
  const { camera } = useThree();
  const state = computeCameraState(
    shotCam,
    shotLocalFrame,
    shotDurationFrames,
    fps,
    vfxEvents,
    globalSec
  );

  camera.position.set(state.position[0], state.position[1], state.position[2]);
  camera.lookAt(state.lookAt[0], state.lookAt[1], state.lookAt[2]);
  if (state.rollRad !== 0) {
    camera.rotateZ(state.rollRad);
  }
  if (camera instanceof THREE.PerspectiveCamera) {
    if (Math.abs(camera.fov - state.fov) > 0.01) {
      camera.fov = state.fov;
      camera.updateProjectionMatrix();
    }
  }

  return null;
};

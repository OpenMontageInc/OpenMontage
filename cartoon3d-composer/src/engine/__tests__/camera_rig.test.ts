import test from "node:test";
import assert from "node:assert/strict";
import { computeCameraState } from "../cameraMath.ts";

const BASE_CAM = {
  from: [0, 1.8, 6.0] as [number, number, number],
  to: [0, 1.8, 4.0] as [number, number, number],
  lookFrom: [0, 1.2, 0] as [number, number, number],
  lookTo: [0, 1.2, 0] as [number, number, number],
  fovFrom: 42,
  fovTo: 38,
  rollDeg: -4,
  zoom: 1.0,
  safeCenter: [0.44, 0.44] as [number, number],
  ease: "smooth" as const,
};

test("computeCameraState glides smoothly and handles 1-frame shot without NaN", () => {
  const single = computeCameraState(BASE_CAM, 0, 1, 30, [], 0);
  assert.ok(single.position.every(Number.isFinite));
  assert.ok(Number.isFinite(single.fov));

  const start = computeCameraState(BASE_CAM, 0, 60, 30, [], 0);
  const mid = computeCameraState(BASE_CAM, 30, 60, 30, [], 1.0);
  const end = computeCameraState(BASE_CAM, 59, 60, 30, [], 1.97);
  assert.ok(start.position[2] > mid.position[2] && mid.position[2] > end.position[2]);
  assert.ok(mid.fov < start.fov && end.fov <= mid.fov);
});

test("cameraZoom narrows effective FOV and camera_shake applies deterministic kick offset", () => {
  const normal = computeCameraState({ ...BASE_CAM, zoom: 1.0 }, 15, 60, 30, [], 0.5);
  const zoomed = computeCameraState({ ...BASE_CAM, zoom: 1.25 }, 15, 60, 30, [], 0.5);
  assert.ok(zoomed.fov < normal.fov, "cameraZoom > 1 must tighten FOV");

  const shakenA = computeCameraState(
    BASE_CAM,
    15,
    60,
    30,
    [{ type: "camera_shake", start_sec: 0.4, end_sec: 1.0, intensity: 0.9 }],
    0.55
  );
  const shakenB = computeCameraState(
    BASE_CAM,
    15,
    60,
    30,
    [{ type: "camera_shake", start_sec: 0.4, end_sec: 1.0, intensity: 0.9 }],
    0.55
  );
  assert.deepEqual(shakenA, shakenB);
  assert.notEqual(shakenA.position[0], normal.position[0]);
});

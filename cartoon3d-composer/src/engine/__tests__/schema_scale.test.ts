import test from "node:test";
import assert from "node:assert/strict";
import { C3DSceneSpecSchema, C3DStorySpecSchema } from "../../lib/schema.ts";
import { METRIC_SCALE, createSolidsRegistry } from "../scale.ts";

test("legacy C3DSceneSpecSchema remains backwards-compatible", () => {
  const parsed = C3DSceneSpecSchema.parse({ comp: "DioramaShort", durationInFrames: 150 });
  assert.equal(parsed.comp, "DioramaShort");
  assert.equal(parsed.fps, 30);
});

test("C3DStorySpecSchema parses multi-shot story with cast, shots, vfxEvents, captions", () => {
  const spec = C3DStorySpecSchema.parse({
    comp: "StoryShort3D",
    durationInFrames: 300,
    fps: 30,
    styleMode: "painted",
    cast: {
      minh: { id: "minh", name: "Ông Minh", hat: "rail_cap", outfitPrimary: "#1d4ed8" },
    },
    shots: [
      {
        id: "sh01",
        start_sec: 0,
        end_sec: 5,
        worldPreset: "railway_station",
        lightingPreset: "storm_night",
        camera: {
          from: [0, 1.8, 6.2],
          to: [0, 1.7, 5.0],
          lookFrom: [0, 1.2, 0],
          lookTo: [0, 1.2, 0],
          safeCenter: [0.44, 0.44],
        },
        actors: [{ castId: "minh", position: [0, 0, 0], rotationY: 0, action: "talk", expression: "serious" }],
      },
    ],
    vfxEvents: [{ type: "stat_callout", start_sec: 0.5, end_sec: 3.0, text: "300 MẠNG NGƯỜI" }],
  });
  assert.equal(spec.comp, "StoryShort3D");
  assert.equal(spec.shots[0].transitionIn.type, "cut");
  assert.equal(spec.cast.minh.heightM, 1.7);
});

test("metric scale enforces real-world ratios and groundAt resolves elevated platforms", () => {
  assert.ok(METRIC_SCALE.TREE_HEIGHT_MIN >= METRIC_SCALE.CHARACTER_HEIGHT * 3.0);
  assert.ok(METRIC_SCALE.TRAIN_HEIGHT >= METRIC_SCALE.CHARACTER_HEIGHT * 2.1);
  assert.ok(METRIC_SCALE.SIGNAL_HEIGHT >= METRIC_SCALE.CHARACTER_HEIGHT * 3.0);

  const reg = createSolidsRegistry();
  reg.addPlate({ name: "ballast", y: 0.0, x0: -20, x1: 20, z0: -20, z1: 20 });
  reg.addPlate({ name: "platform", y: METRIC_SCALE.PLATFORM_HEIGHT, x0: -6, x1: 6, z0: 2.0, z1: 7.0 });
  assert.equal(reg.groundAt(0, 0), 0.0);
  assert.equal(reg.groundAt(0, 4.0), METRIC_SCALE.PLATFORM_HEIGHT);
});

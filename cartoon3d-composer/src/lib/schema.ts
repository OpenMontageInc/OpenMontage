import { z } from "zod";

export const SHORTS_SAFE_ZONE = {
  xMin: 0.04,
  xMax: 0.84,
  yMin: 0.08,
  yMax: 0.75,
} as const;

export const CompositionIdSchema = z.enum([
  "DioramaShort",
  "PaintedShort",
  "CourtPBRShort",
]);

export type CompositionId = z.infer<typeof CompositionIdSchema>;

export const WordCaptionSchema = z.object({
  word: z.string(),
  start_sec: z.number().nonnegative(),
  end_sec: z.number().nonnegative(),
  pageBreakAfter: z.boolean().optional(),
});

export type WordCaption = z.infer<typeof WordCaptionSchema>;

export const CaptionsConfigSchema = z.object({
  enabled: z.boolean().default(true),
  words: z.array(WordCaptionSchema).default([]),
  wordsPerPage: z.number().int().positive().max(12).default(5),
  bottomOffset: z.number().nonnegative().default(340),
  highlightColor: z.string().default("#FACC15"),
});

export type CaptionsConfig = z.infer<typeof CaptionsConfigSchema>;

export const RigTupleSchema = z.tuple([z.number(), z.number(), z.number()]);
export type RigTuple = z.infer<typeof RigTupleSchema>;

export const PaletteSchema = z.object({
  background: z.string().default("#1c2333"),
  floor: z.string().default("#e5dccb"),
  wall: z.string().default("#334155"),
  accent: z.string().default("#f97316"),
  primary: z.string().default("#2563eb"),
  secondary: z.string().default("#f59e0b"),
  ink: z.string().default("#0f172a"),
});

export type Palette = z.infer<typeof PaletteSchema>;

export const LightingSchema = z.object({
  ambientIntensity: z.number().min(0).max(5).default(0.5),
  keyIntensity: z.number().min(0).max(10).default(2.4),
  keyPosition: z
    .tuple([z.number(), z.number(), z.number()])
    .default([4.5, 7.5, 5.0]),
  keyColor: z.string().default("#fff7ed"),
  rimIntensity: z.number().min(0).max(10).default(1.2),
  rimColor: z.string().default("#93c5fd"),
  rimPosition: z
    .tuple([z.number(), z.number(), z.number()])
    .default([-4.0, 4.5, -3.5]),
  shadowEnabled: z.boolean().default(true),
});

export type Lighting = z.infer<typeof LightingSchema>;

export const CameraSchema = z.object({
  position: z
    .tuple([z.number(), z.number(), z.number()])
    .default([0, 2.0, 5.8]),
  fov: z.number().min(15).max(100).default(42),
  center: z
    .tuple([z.number().min(0).max(1), z.number().min(0).max(1)])
    .default([0.44, 0.44]),
});

export type CameraConfig = z.infer<typeof CameraSchema>;

export const LayerItemSchema = z.object({
  primitive: z
    .enum(["backdrop", "arch", "pillars", "bench", "trees", "desk", "none"])
    .default("backdrop"),
  color: z.string().optional(),
  scale: z.number().positive().default(1),
  position: z
    .tuple([z.number(), z.number(), z.number()])
    .default([0, 0, 0]),
  glbPath: z.string().optional(),
});

export type LayerItem = z.infer<typeof LayerItemSchema>;

export const LayersSchema = z.object({
  background: LayerItemSchema.default({ primitive: "backdrop" }),
  midground: LayerItemSchema.default({ primitive: "arch" }),
  foreground: LayerItemSchema.default({ primitive: "none" }),
});

export type LayersConfig = z.infer<typeof LayersSchema>;

export const HeroPropSchema = z.object({
  type: z
    .enum(["box", "book", "gavel", "lantern", "scroll", "cup", "none"])
    .default("box"),
  color: z.string().default("#f97316"),
  position: z
    .tuple([z.number(), z.number(), z.number()])
    .default([-1.25, -0.35, 0.5]),
  scale: z.number().positive().default(0.85),
  glbPath: z.string().optional(),
});

export type HeroProp = z.infer<typeof HeroPropSchema>;

export const CharacterExpressionSchema = z.enum([
  "neutral",
  "happy",
  "surprised",
  "serious",
  "thinking",
]);

export type CharacterExpression = z.infer<typeof CharacterExpressionSchema>;

export const CharacterBibleSchema = z.object({
  id: z.string().default("narrator"),
  name: z.string().default("Nhân vật"),
  silhouette: z
    .enum(["round", "tall", "chibi", "scholar", "judge"])
    .default("chibi"),
  skinColor: z.string().default("#fcd5b5"),
  hairColor: z.string().default("#1f2937"),
  hairStyle: z
    .enum(["bob", "spiky", "bun", "cap", "short"])
    .default("short"),
  outfitPrimary: z.string().default("#2563eb"),
  outfitSecondary: z.string().default("#f59e0b"),
  expression: CharacterExpressionSchema.default("neutral"),
  prop: z
    .enum(["none", "book", "mic", "gavel", "coffee", "pointer"])
    .default("none"),
  paperEdgeColor: z.string().default("#ffffff"),
  paperEdgeWidth: z.number().min(0).max(24).default(10),
  position: z
    .tuple([z.number(), z.number(), z.number()])
    .default([0, 0.15, 0.2]),
  scale: z.number().positive().default(1),
});

export type CharacterBible = z.infer<typeof CharacterBibleSchema>;

export const BeatSchema = z.object({
  start_sec: z.number().nonnegative(),
  end_sec: z.number().nonnegative(),
  action: z
    .enum(["idle", "talk", "point", "nod", "jump", "lean"])
    .default("talk"),
  expression: CharacterExpressionSchema.optional(),
  cameraZoom: z.number().min(0.6).max(1.8).optional(),
});

export type Beat = z.infer<typeof BeatSchema>;

export const C3DSceneSpecSchema = z.object({
  comp: CompositionIdSchema.default("DioramaShort"),
  durationInFrames: z.number().int().positive().default(150),
  fps: z.number().int().positive().default(30),
  palette: PaletteSchema.default({}),
  lighting: LightingSchema.default({}),
  camera: CameraSchema.default({}),
  layers: LayersSchema.default({}),
  hero_prop: HeroPropSchema.default({}),
  character_bible: CharacterBibleSchema.default({}),
  beats: z.array(BeatSchema).default([]),
  rigTuples: z.array(RigTupleSchema).default([]),
  captions: CaptionsConfigSchema.default({}),
  captionText: z.string().optional(),
});

export type C3DSceneSpec = z.infer<typeof C3DSceneSpecSchema>;

export const C3DScenePropsSchema = C3DSceneSpecSchema;
export type C3DSceneProps = C3DSceneSpec;

// ============================================================================
// Cartoon 3D Engine v2 — Multi-Shot Story Schema (StoryShort3D)
// ============================================================================

export const StoryExpressionSchema = z.enum([
  "neutral",
  "happy",
  "surprised",
  "serious",
  "worried",
  "panicked",
  "straining",
  "relieved",
  "sleeping",
  "angry",
  "proud",
  "thinking",
]);
export type StoryExpression = z.infer<typeof StoryExpressionSchema>;

export const StoryActionSchema = z.enum([
  "idle",
  "talk",
  "point",
  "walk",
  "run",
  "pull_lever",
  "wave",
  "sit_calm",
  "sit_sleeping",
  "hold_baby",
  "panicked",
  "relieved",
  "look_up",
]);
export type StoryAction = z.infer<typeof StoryActionSchema>;

export const HandPropSchema = z.enum([
  "none",
  "lantern",
  "paper_notice",
  "whistle",
  "baby_bundle",
  "flag",
  "wrench",
  "gavel",
  "mic",
  "book",
]);
export type HandProp = z.infer<typeof HandPropSchema>;

export const WorldPresetSchema = z.enum([
  "railway_station",
  "railway_track",
  "railway_switch",
  "railway_landslide",
  "train_cabin",
  "diorama_stage",
  "courtroom",
  "custom",
]);
export type WorldPreset = z.infer<typeof WorldPresetSchema>;

export const LightingPresetSchema = z.enum([
  "storm_night",
  "warm_station",
  "cabin_warm",
  "golden_relief",
  "day_bright",
  "dramatic_court",
]);
export type LightingPreset = z.infer<typeof LightingPresetSchema>;

export const TransitionTypeSchema = z.enum([
  "cut",
  "dip_warm",
  "dip_black",
  "flash",
]);
export type TransitionType = z.infer<typeof TransitionTypeSchema>;

export const StickmanCastSchema = z.object({
  id: z.string(),
  name: z.string(),
  heightM: z.number().positive().default(1.7),
  build: z.enum(["slim", "regular", "stout"]).default("regular"),
  skinColor: z.string().default("#fcd5b5"),
  hairStyle: z
    .enum(["bald", "short", "bob", "bun", "spiky"])
    .default("short"),
  hairColor: z.string().default("#1f2937"),
  hat: z
    .enum(["none", "rail_cap", "conductor_cap", "flat_cap", "bowler"])
    .default("none"),
  outfitPrimary: z.string().default("#1d4ed8"),
  outfitSecondary: z.string().default("#f97316"),
  pantsColor: z.string().default("#1e293b"),
  vestStyle: z.enum(["jacket", "vest", "coat", "dress"]).default("coat"),
  mustacheColor: z.string().optional(),
  glasses: z.boolean().default(false),
});
export type StickmanCast = z.infer<typeof StickmanCastSchema>;

export const ShotActorSchema = z.object({
  castId: z.string(),
  position: z.tuple([z.number(), z.number(), z.number()]),
  moveTo: z.tuple([z.number(), z.number(), z.number()]).optional(),
  rotationY: z.number().default(0),
  action: StoryActionSchema.default("idle"),
  expression: StoryExpressionSchema.default("neutral"),
  prop: HandPropSchema.default("none"),
  isSpeaking: z.boolean().default(false),
  lookAtCamera: z.boolean().default(false),
  seatIndex: z.number().int().nonnegative().optional(),
});
export type ShotActor = z.infer<typeof ShotActorSchema>;

export const ShotCrowdSchema = z.object({
  preset: z.enum(["cabin_passengers", "station_waiters"]).default("cabin_passengers"),
  count: z.number().int().positive().max(24).default(6),
  seed: z.number().int().default(1),
  mood: StoryExpressionSchema.default("neutral"),
});
export type ShotCrowd = z.infer<typeof ShotCrowdSchema>;

export const ShotCameraSchema = z.object({
  from: z.tuple([z.number(), z.number(), z.number()]),
  to: z.tuple([z.number(), z.number(), z.number()]),
  lookFrom: z.tuple([z.number(), z.number(), z.number()]),
  lookTo: z.tuple([z.number(), z.number(), z.number()]),
  fovFrom: z.number().min(18).max(95).default(42),
  fovTo: z.number().min(18).max(95).default(40),
  rollDeg: z.number().min(-25).max(25).default(0),
  zoom: z.number().min(0.5).max(3).default(1),
  safeCenter: z
    .tuple([
      z.number().min(SHORTS_SAFE_ZONE.xMin).max(SHORTS_SAFE_ZONE.xMax),
      z.number().min(SHORTS_SAFE_ZONE.yMin).max(SHORTS_SAFE_ZONE.yMax),
    ])
    .default([0.44, 0.44]),
  ease: z.enum(["linear", "smooth", "easeOut"]).default("smooth"),
});
export type ShotCamera = z.infer<typeof ShotCameraSchema>;

export const ShotTransitionSchema = z.object({
  type: TransitionTypeSchema.default("cut"),
  durationFrames: z.number().int().nonnegative().max(45).default(8),
});
export type ShotTransition = z.infer<typeof ShotTransitionSchema>;

export const ShotWeatherSchema = z.object({
  rainIntensity: z.number().min(0).max(1).default(0),
  fogDensity: z.number().min(0).max(1).default(0.25),
  windStrength: z.number().min(0).max(1).default(0.2),
});
export type ShotWeather = z.infer<typeof ShotWeatherSchema>;

export const WorldStateSchema = z
  .object({
    trainProgress: z.tuple([z.number(), z.number()]).optional(),
    trainSpeedKmh: z.number().nonnegative().optional(),
    headlightIntensity: z.number().min(0).max(5).optional(),
    signalState: z.enum(["red", "green", "flicker", "blackout"]).optional(),
    signalBlackoutAtSec: z.number().nonnegative().optional(),
    leverAngle: z.tuple([z.number(), z.number()]).optional(),
    switchTrack: z.enum(["broken", "safe"]).optional(),
    switchSnapAtSec: z.number().nonnegative().optional(),
    sparksAtSec: z.number().nonnegative().optional(),
    landslideSeverity: z.number().min(0).max(1).optional(),
  })
  .passthrough()
  .default({});
export type WorldState = z.infer<typeof WorldStateSchema>;

export const ShotPropSchema = z.object({
  assetId: z.string().min(1),
  position: z.tuple([z.number(), z.number(), z.number()]),
  rotationY: z.number().default(0),
  heightM: z.number().positive().optional(),
  scale: z.number().positive().default(1),
  color: z.string().optional(),
  glbOverride: z.string().optional(),
});
export type ShotProp = z.infer<typeof ShotPropSchema>;

export const CatalogAssetEntrySchema = z.object({
  id: z.string().min(1),
  category: z.string().min(1),
  tags: z.array(z.string()).default([]),
  defaultHeightM: z.number().positive(),
  source: z.enum(["glb", "procedural"]),
  builderId: z.string().nullable(),
  glbFile: z.string().nullable(),
  animated: z.boolean().default(false),
  maxTriangles: z.number().int().positive().default(30000),
});
export type CatalogAssetEntry = z.infer<typeof CatalogAssetEntrySchema>;

export const QualityTierSchema = z.enum(["high", "lite"]);
export type QualityTier = z.infer<typeof QualityTierSchema>;

export const StoryShotSchema = z.object({
  id: z.string(),
  start_sec: z.number().nonnegative(),
  end_sec: z.number().positive(),
  label: z.string().optional(),
  worldPreset: WorldPresetSchema.default("railway_station"),
  customSetId: z.string().optional(),
  lightingPreset: LightingPresetSchema.default("storm_night"),
  weather: ShotWeatherSchema.default({}),
  camera: ShotCameraSchema,
  transitionIn: ShotTransitionSchema.default({}),
  actors: z.array(ShotActorSchema).default([]),
  crowds: z.array(ShotCrowdSchema).default([]),
  props: z.array(ShotPropSchema).default([]),
  worldState: WorldStateSchema,
  rigTuples: z.array(RigTupleSchema).default([]),
});
export type StoryShot = z.infer<typeof StoryShotSchema>;

export const VfxEventSchema = z.object({
  type: z.enum([
    "lightning_flash",
    "impact_flash",
    "camera_shake",
    "speed_lines",
    "stat_callout",
    "countdown_badge",
    "vignette_pulse",
  ]),
  start_sec: z.number().nonnegative(),
  end_sec: z.number().nonnegative(),
  intensity: z.number().min(0).max(1).default(0.85),
  text: z.string().optional(),
  subtext: z.string().optional(),
  accentColor: z.string().optional(),
  position: z.enum(["top", "upper_mid"]).optional(),
});
export type VfxEvent = z.infer<typeof VfxEventSchema>;

export const C3DStorySpecSchema = z.object({
  comp: z.literal("StoryShort3D").default("StoryShort3D"),
  fps: z.number().int().positive().default(30),
  durationInFrames: z.number().int().positive().default(300),
  styleMode: z.enum(["painted", "diorama", "pbr"]).default("painted"),
  qualityTier: QualityTierSchema.default("high"),
  disabledGlbAssetIds: z.array(z.string()).default([]),
  cast: z.record(z.string(), StickmanCastSchema).default({}),
  shots: z.array(StoryShotSchema).min(1),
  vfxEvents: z.array(VfxEventSchema).default([]),
  captions: CaptionsConfigSchema.default({}),
});
export type C3DStorySpec = z.infer<typeof C3DStorySpecSchema>;

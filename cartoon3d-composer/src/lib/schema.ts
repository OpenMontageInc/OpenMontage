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

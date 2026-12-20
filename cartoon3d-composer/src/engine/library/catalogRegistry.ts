import catalogJson from "./catalog.json" with { type: "json" };
import { CatalogAssetEntrySchema, type CatalogAssetEntry } from "../../lib/schema.ts";

const CATALOG_ENTRIES: CatalogAssetEntry[] = (catalogJson as unknown[]).map((raw) =>
  CatalogAssetEntrySchema.parse(raw)
);
const CATALOG_MAP = new Map<string, CatalogAssetEntry>(
  CATALOG_ENTRIES.map((entry) => [entry.id, entry])
);

const SAFE_GLB_NAME_RE = /^[a-zA-Z0-9._-]+\.glb$/;

export function getCatalogEntries(): CatalogAssetEntry[] {
  return CATALOG_ENTRIES;
}

export function findCatalogAsset(id: string): CatalogAssetEntry | undefined {
  return CATALOG_MAP.get(id);
}

export function searchCatalogAssets(query: {
  category?: string;
  tag?: string;
}): CatalogAssetEntry[] {
  return CATALOG_ENTRIES.filter((entry) => {
    if (query.category && entry.category !== query.category) return false;
    if (query.tag && !entry.tags.includes(query.tag)) return false;
    return true;
  });
}

export function sanitizeGlbFileName(file: string | null | undefined): string | null {
  if (!file || typeof file !== "string") return null;
  const trimmed = file.trim();
  if (!trimmed || trimmed.includes("..") || trimmed.includes("/") || trimmed.includes("\\")) {
    return null;
  }
  return SAFE_GLB_NAME_RE.test(trimmed) ? trimmed : null;
}

export type ResolvedAssetSource =
  | {
      kind: "glb";
      glbFile: string;
      fallbackBuilderId: string | null;
      entry: CatalogAssetEntry;
    }
  | {
      kind: "procedural";
      builderId: string;
      entry: CatalogAssetEntry;
    };

export function resolveAssetSource(
  id: string,
  opts?: {
    glbOverride?: string | null;
    disableGlbIds?: ReadonlySet<string>;
  }
): ResolvedAssetSource {
  const entry = findCatalogAsset(id);
  if (!entry) {
    throw new Error(`Unknown catalog assetId "${id}". Check src/engine/library/catalog.json.`);
  }

  const glbDisabled = opts?.disableGlbIds?.has(id) ?? false;
  const overrideFile = sanitizeGlbFileName(opts?.glbOverride);
  const catalogFile = entry.source === "glb" ? sanitizeGlbFileName(entry.glbFile) : null;
  const chosenGlb = !glbDisabled ? overrideFile ?? catalogFile : null;

  if (chosenGlb) {
    return {
      kind: "glb",
      glbFile: chosenGlb,
      fallbackBuilderId: entry.builderId,
      entry,
    };
  }

  if (!entry.builderId) {
    throw new Error(`Catalog asset "${id}" has no procedural builderId and no valid GLB.`);
  }
  return {
    kind: "procedural",
    builderId: entry.builderId,
    entry,
  };
}

export function computeGlbNormalizationTransform(
  boxMin: readonly [number, number, number],
  boxMax: readonly [number, number, number],
  targetHeightM: number
): { scale: number; offset: [number, number, number] } {
  const allFinite =
    boxMin.every(Number.isFinite) &&
    boxMax.every(Number.isFinite) &&
    Number.isFinite(targetHeightM) &&
    targetHeightM > 0;
  if (!allFinite) {
    return { scale: 1, offset: [0, 0, 0] };
  }

  const sizeY = boxMax[1] - boxMin[1];
  if (!Number.isFinite(sizeY) || sizeY <= 1e-4) {
    return { scale: 1, offset: [0, 0, 0] };
  }

  const scale = targetHeightM / sizeY;
  const centerX = (boxMin[0] + boxMax[0]) * 0.5;
  const centerZ = (boxMin[2] + boxMax[2]) * 0.5;
  return {
    scale,
    offset: [
      -centerX * scale || 0,
      -boxMin[1] * scale || 0,
      -centerZ * scale || 0,
    ],
  };
}

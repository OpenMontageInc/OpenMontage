import type { LightingPreset } from "../lib/schema.ts";

export interface SkyPalette {
  zenith: string;
  mid: string;
  horizon: string;
  silhouette: string;
  showMoon: boolean;
}

const SKY_PALETTES: Record<LightingPreset, SkyPalette> = {
  storm_night: {
    zenith: "#091124",
    mid: "#152645",
    horizon: "#23395d",
    silhouette: "#0b1528",
    showMoon: true,
  },
  warm_station: {
    zenith: "#0f172a",
    mid: "#1e2d48",
    horizon: "#3b4259",
    silhouette: "#111827",
    showMoon: true,
  },
  cabin_warm: {
    zenith: "#0b1120",
    mid: "#162138",
    horizon: "#26334d",
    silhouette: "#0a101d",
    showMoon: false,
  },
  golden_relief: {
    zenith: "#1e293b",
    mid: "#6b4c63",
    horizon: "#f59e0b",
    silhouette: "#2b2136",
    showMoon: false,
  },
  day_bright: {
    zenith: "#2563eb",
    mid: "#60a5fa",
    horizon: "#bae6fd",
    silhouette: "#334155",
    showMoon: false,
  },
  dramatic_court: {
    zenith: "#0f172a",
    mid: "#1e293b",
    horizon: "#334155",
    silhouette: "#090d16",
    showMoon: false,
  },
};

export function getSkyPalette(preset: LightingPreset): SkyPalette {
  return SKY_PALETTES[preset] ?? SKY_PALETTES.storm_night;
}

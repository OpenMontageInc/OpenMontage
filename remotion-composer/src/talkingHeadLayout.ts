// Where a TalkingHead overlay goes and how much its content shrinks to fit there.
// The panels were drawn for 1080x1920; everything else is derived from that frame.

export interface Size {
  width: number;
  height: number;
}

/** The parts of an overlay that decide how much room it needs. */
export interface OverlayContent {
  type: string;
  position?: string;
  text?: string;
  title?: string;
  stat?: string;
  subtitle?: string;
  leftLabel?: string;
  rightLabel?: string;
  leftValue?: string;
  rightValue?: string;
  fontSize?: number;
  chartData?: any[];
  chartSeries?: any[];
  columns?: number;
}

export interface OverlayLayoutInput {
  overlay: OverlayContent;
  frame: Size;
  /** The caption box: distance from the bottom of the frame and height. */
  captions?: { bottom: number; height: number };
}

const CHART_TYPES = new Set(["bar_chart", "line_chart", "pie_chart", "kpi_grid"]);
const MIN_SCALE = 0.25;

const WIDE = /[\u1100-\u11ff\u2e80-\u9fff\uac00-\ud7af\uf900-\ufaff\uff00-\uff60]/g;

/** Rough text width in px, on the wide side: a card may end up slightly smaller, never cut. */
function textWidth(text: string, fontSize: number): number {
  const wide = text.match(WIDE)?.length ?? 0;
  return (wide + (text.length - wide) * 0.6) * fontSize;
}

function textHeight(text: string | undefined, fontSize: number, lineHeight: number, width: number): number {
  if (!text) {
    return 0;
  }
  const lines = text.split("\n").map((line) => Math.max(1, Math.ceil(textWidth(line, fontSize) / width)));
  return lines.reduce((sum, count) => sum + count, 0) * fontSize * lineHeight;
}

const longest = (items: any[] | undefined, width: (item: any) => number) => Math.max(0, ...(items ?? []).map(width));

/** Narrowest area where the content is complete at its own font sizes. */
function minWidth({ type, chartData, chartSeries }: OverlayContent, columns: number): number {
  switch (type) {
    case "callout":
      return 640;
    case "comparison":
      return 860;
    case "bar_chart": {
      const label = longest(chartData, (d) => textWidth(String(d.label ?? ""), 20));
      return Math.max(760, 360 + (chartData?.length ?? 0) * (label + 12));
    }
    case "line_chart":
      return Math.max(760, 100 + (chartSeries?.length ?? 0) * 160);
    case "pie_chart":
      return 900;
    case "kpi_grid": {
      const card = longest(chartData, (m) =>
        Math.max(textWidth(`${m.prefix ?? ""}00.0K${m.suffix ?? ""}`, 56), textWidth(String(m.label ?? ""), 22)) + 52);
      return 200 + columns * Math.max(250, card) + (columns - 1) * 28;
    }
    default:
      return 440;
  }
}

/** Height the content takes when it is laid out `width` px wide. */
function neededHeight(overlay: OverlayContent, width: number, columns: number): number {
  const { type, text, title, stat, subtitle, fontSize = 64, chartData } = overlay;
  switch (type) {
    case "text_card":
      return textHeight(text, fontSize, 1.3, width * 0.8) + 40;
    case "stat_card":
      return textHeight(stat, 128, 1.1, width) + 16 + textHeight(subtitle, 36, 1.25, width) + 30;
    case "callout": {
      const inner = Math.min(width * 0.72, 1380) - 172;
      return textHeight(title, 38, 1.3, inner) + 12 + textHeight(text, 32, 1.6, inner) + 110;
    }
    case "comparison": {
      const half = width * 0.4 - 64;
      const side = (label?: string, value?: string) => textHeight(label, 32, 1.3, half) + textHeight(value, 72, 1.1, half);
      return textHeight(title, 44, 1.8, width * 0.8) + 230 +
        Math.max(side(overlay.leftLabel, overlay.leftValue), side(overlay.rightLabel, overlay.rightValue));
    }
    case "bar_chart":
    case "line_chart":
      return 410;
    case "pie_chart":
      return Math.max(410, (chartData?.length ?? 0) * 44 + (title ? 200 : 130));
    case "kpi_grid": {
      const rows = Math.ceil((chartData?.length ?? 1) / columns);
      const card = chartData?.some((metric) => metric.icon) ? 230 : 180;
      return (title ? 200 : 80) + rows * card + (rows - 1) * 28 + 80;
    }
    case "hero_title":
      return textHeight(text, 72, 1.2, width * 0.85) + textHeight(subtitle, 28, 1.3, width * 0.6) + 80;
    default:
      return 270;
  }
}

function panel(position: string | undefined, { width, height }: Size, captions?: { bottom: number; height: number }) {
  const unit = Math.min(width, height) / 1080;
  const y = height / 1920;
  const margin = 40 * unit;
  const captionTop = captions ? captions.bottom + captions.height + 20 : 0;
  const sideWidth = 480 * unit;
  const side = { top: 200 * y, width: sideWidth, height: Math.min(1320 * y, height - captionTop - 200 * y) };

  switch (position) {
    case "full_overlay":
      return { left: 0, top: 0, width, height };
    case "upper_third":
      return { left: margin, top: 80 * y, width: width - 2 * margin, height: 480 * y };
    case "left_panel":
      return { ...side, left: margin };
    case "right_panel":
      return { ...side, left: width - margin - sideWidth };
    default: {
      let cardHeight = 480 * y;
      let bottom = Math.max(320 * y, captionTop);
      // Captions raised well above the bottom edge leave room for the card under them.
      const below = Math.min(cardHeight, (captions?.bottom ?? 0) - margin - 20);
      if (below >= 280 * y) {
        cardHeight = below;
        bottom = Math.min(320 * y, captions!.bottom - 20 - below);
      }
      return { left: margin, top: height - bottom - cardHeight, width: width - 2 * margin, height: cardHeight };
    }
  }
}

/**
 * `box` is the panel in frame pixels. The content is laid out in `area` and drawn
 * at `scale`, so a card that needs more room than the panel has shrinks instead of
 * being cut off.
 */
export function overlayLayout({ overlay, frame, captions }: OverlayLayoutInput) {
  const box = panel(overlay.position, frame, captions);
  // Full-frame charts draw down to the bottom edge, where the captions are.
  const reserved = overlay.position === "full_overlay" && CHART_TYPES.has(overlay.type) && captions
    ? captions.bottom + captions.height + 20
    : 0;
  const room = { width: box.width, height: box.height - reserved };
  const unit = Math.min(frame.width, frame.height) / 1080;

  const fit = (columns: number) => {
    let scale = Math.min(unit, room.width / minWidth(overlay, columns));
    while (scale > MIN_SCALE * unit && neededHeight(overlay, room.width / scale, columns) * scale > room.height) {
      scale *= 0.97;
    }
    return scale;
  };

  let columns = overlay.type === "kpi_grid" ? Math.max(1, Math.min(overlay.columns ?? 3, overlay.chartData?.length ?? 1)) : 1;
  let scale = fit(columns);
  // Fewer KPI columns when that keeps the numbers larger, e.g. in a side panel.
  for (let fewer = columns - 1; fewer >= 1; fewer--) {
    const candidate = fit(fewer);
    if (candidate > scale) {
      scale = candidate;
      columns = fewer;
    }
  }
  return { box, reserved, scale, columns, area: { width: room.width / scale, height: room.height / scale } };
}

/** White or dark text, whichever reads on the card; undefined for a color it cannot parse. */
export function readableTextColor(cardColor: string): string | undefined {
  const hex = /^#([0-9a-f]{3,8})$/i.exec(cardColor)?.[1];
  const channels = hex
    ? (hex.length < 6 ? [...hex].map((c) => c + c) : hex.match(/../g)!).slice(0, 3).map((c) => parseInt(c, 16))
    : /^rgba?\(\s*(\d+)[\s,]+(\d+)[\s,]+(\d+)/i.exec(cardColor)?.slice(1, 4).map(Number);
  if (!channels) {
    return undefined;
  }
  const [r, g, b] = channels;
  return 0.299 * r + 0.587 * g + 0.114 * b < 140 ? "#FFFFFF" : "#1F2937";
}

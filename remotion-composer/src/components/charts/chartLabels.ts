/**
 * Places chart names so they stay readable: wrap first, then make room, then
 * shrink, and cut with an ellipsis only when nothing else fits. Names that
 * already fit keep the position and size the charts have always used.
 */

/** Width in px of `text` at `fontSize`. */
export type MeasureText = (text: string, fontSize: number) => number;

const CANVAS_WIDTH = 1920;
const CANVAS_MARGIN = 40;
const FONT_SIZE = 20;
const SLIGHTLY_SMALLER = 17;
const MIN_FONT_SIZE = 14;
/** Smallest space between two neighbouring names. */
const LABEL_GAP = 8;

let context: CanvasRenderingContext2D | null = null;

/** Measures with the browser, so any script and any font gets its real width. */
export function createMeasure(fontFamily: string, fontWeight: number): MeasureText {
  context = context ?? document.createElement("canvas").getContext("2d");
  return (text, fontSize) => {
    if (!context) return text.length * fontSize * 0.6;
    context.font = `${fontWeight} ${fontSize}px ${fontFamily}`;
    return context.measureText(text).width;
  };
}

const CJK = "\\p{Script=Han}\\p{Script=Hiragana}\\p{Script=Katakana}ー";
const OPENERS = "（「『《〈【";
// Chinese and Japanese break between characters; punctuation stays with its character.
const CJK_UNITS = new RegExp(
  `[${OPENERS}]*[${CJK}][^\\p{L}\\p{N}${OPENERS}]*|[^${CJK}]+?(?=[${OPENERS}]*[${CJK}]|$)`,
  "gu"
);

/** Greedy wrap. A single word wider than `maxWidth` gets a line of its own. */
export function wrapLabel(label: string, maxWidth: number, measure: (text: string) => number): string[] {
  const lines: string[] = [];
  for (const word of label.split(/\s+/).filter(Boolean)) {
    (word.match(CJK_UNITS) ?? [word]).forEach((unit, i) => {
      const joined = lines.length ? lines[lines.length - 1] + (i ? "" : " ") + unit : unit;
      if (lines.length && measure(joined) <= maxWidth) lines[lines.length - 1] = joined;
      else lines.push(unit);
    });
  }
  return lines;
}

function ellipsize(text: string, maxWidth: number, measure: (text: string) => number): string {
  if (measure(text) <= maxWidth) return text;
  // The right-to-left mark keeps the ellipsis at the end of Arabic and Hebrew text.
  const end = /[\p{Script=Arabic}\p{Script=Hebrew}]/u.test(text) ? "…\u200F" : "…";
  const chars = Array.from(text);
  while (chars.length > 1 && measure(chars.join("").trimEnd() + end) > maxWidth) chars.pop();
  return chars.join("").trimEnd() + end;
}

const MAX_BAR_LINES = 3;
/** Bars never get wider than this to make room for their names. */
const MAX_BAR_WIDTH = 320;

export interface BarLabel {
  fontSize: number;
  lines: string[];
}

/** Bar width, and the font size and lines of each name, for a bar chart. */
export function layoutBarLabels(
  names: string[],
  barWidth: number,
  barGap: number,
  chartWidth: number,
  measure: MeasureText
): { barWidth: number; labels: BarLabel[] } {
  const widths = names.map((name) => measure(name, FONT_SIZE));
  const pitch = barWidth + barGap;
  const fitsAsIs = widths.every((width, i) => {
    const center = CANVAS_WIDTH / 2 + (i - (names.length - 1) / 2) * pitch;
    const side = Math.min(center, CANVAS_WIDTH - center) - CANVAS_MARGIN;
    return width / 2 <= side && (i === 0 || (widths[i - 1] + width) / 2 + LABEL_GAP <= pitch);
  });
  if (fitsAsIs) return { barWidth, labels: names.map((name) => ({ fontSize: FONT_SIZE, lines: [name] })) };

  const roomFor = (bar: number) => bar + barGap - LABEL_GAP;
  const wrap = (name: string, bar: number, fontSize: number) =>
    wrapLabel(name, roomFor(bar), (text) => measure(text, fontSize));
  const fits = (name: string, bar: number, fontSize: number) => {
    const lines = wrap(name, bar, fontSize);
    return lines.length <= MAX_BAR_LINES && lines.every((line) => measure(line, fontSize) <= roomFor(bar));
  };

  // Widen the bars only as far as the names need.
  const slot = (chartWidth - barGap * (names.length + 1)) / names.length;
  const widest = Math.max(barWidth, Math.min(slot, MAX_BAR_WIDTH));
  let bar = barWidth;
  while (bar < widest && !names.every((name) => fits(name, bar, FONT_SIZE))) bar = Math.min(bar + 4, widest);

  // Shrink the names that still do not fit. All names keep one size when the step is
  // small or most of them need it; otherwise one huge name would make the rest tiny.
  const tooLong = names.filter((name) => !fits(name, bar, FONT_SIZE));
  let small = FONT_SIZE;
  while (small > MIN_FONT_SIZE && !tooLong.every((name) => fits(name, bar, small))) small--;
  const shrinkAll = small >= SLIGHTLY_SMALLER || tooLong.length > names.length / 2;

  return {
    barWidth: bar,
    labels: names.map((name) => {
      const fontSize = shrinkAll || tooLong.includes(name) ? small : FONT_SIZE;
      const all = wrap(name, bar, fontSize);
      const lines = all.slice(0, MAX_BAR_LINES);
      if (all.length > MAX_BAR_LINES) lines[MAX_BAR_LINES - 1] += ` ${all[MAX_BAR_LINES]}`;
      return { fontSize, lines: lines.map((line) => ellipsize(line, roomFor(bar), (text) => measure(text, fontSize))) };
    }),
  };
}

const LEGEND_PITCH = 160;
/** Swatch plus the space before the name. */
const LEGEND_TEXT_OFFSET = 32;
const LEGEND_GAP = 40;
const LEGEND_WIDTH = 1600;
/** Two entries always fit on a row, so eight series need four rows at most. */
const LEGEND_MAX_ENTRY = (LEGEND_WIDTH - LEGEND_GAP) / 2;

/** Position of each legend entry. Rows are centred and counted from the top. */
export function layoutLegend(
  labels: string[],
  measure: MeasureText
): { rows: number; entries: { x: number; row: number; text: string }[] } {
  const measureAt = (text: string) => measure(text, FONT_SIZE);
  const firstX = CANVAS_WIDTH / 2 - (labels.length * LEGEND_PITCH) / 2;
  const fitsAsIs =
    firstX >= CANVAS_MARGIN &&
    labels.every((label) => LEGEND_TEXT_OFFSET + measureAt(label) + LABEL_GAP <= LEGEND_PITCH);
  if (fitsAsIs) {
    return { rows: 1, entries: labels.map((text, i) => ({ x: firstX + i * LEGEND_PITCH, row: 0, text })) };
  }

  const rows: { width: number; items: { offset: number; text: string }[] }[] = [];
  for (const label of labels) {
    const text = ellipsize(label, LEGEND_MAX_ENTRY - LEGEND_TEXT_OFFSET, measureAt);
    const width = LEGEND_TEXT_OFFSET + measureAt(text);
    const last = rows[rows.length - 1];
    if (last && last.width + LEGEND_GAP + width <= LEGEND_WIDTH) {
      last.items.push({ offset: last.width + LEGEND_GAP, text });
      last.width += LEGEND_GAP + width;
    } else {
      rows.push({ width, items: [{ offset: 0, text }] });
    }
  }
  return {
    rows: rows.length,
    entries: rows.flatMap(({ width, items }, row) =>
      items.map(({ offset, text }) => ({ x: (CANVAS_WIDTH - width) / 2 + offset, row, text }))
    ),
  };
}

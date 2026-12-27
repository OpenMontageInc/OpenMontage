/**
 * The vertical axis of BarChart and LineChart, from `top` to `bottom` in SVG pixels.
 * Zero is always on it, so negative values get their own room below the zero line.
 */
export function valueAxis(min: number, max: number, top: number, bottom: number, intervals = 5) {
  const low = Math.min(min, 0);
  const high = Math.max(max, 0);
  const toY = (value: number) =>
    bottom - ((value - low) / (high - low || 1)) * (bottom - top);
  const ticks = Array.from({ length: intervals + 1 }, (_, i) => {
    const value = low + ((high - low) / intervals) * i;
    return { value, y: toY(value) };
  });
  return { toY, ticks };
}

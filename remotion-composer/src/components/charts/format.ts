// Number formatting for the chart components.
//
// A KPI keeps the precision it was written with, up to a limit. Rounding the count-up to an integer
// showed 1.76 as "2", and remotion's spring settles at 0.9999999999999998, so 12.5
// stayed at "12" on every frame.

/** Decimal places a value is written with; 20 is the limit of toFixed. */
export const decimalsOf = (n: number): number => {
  if (!Number.isFinite(n) || Number.isInteger(n)) return 0;
  const [mantissa, exponent] = String(n).split("e");
  const fraction = (mantissa.split(".")[1] ?? "").length;
  return Math.min(Math.max(fraction - Number(exponent ?? 0), 0), 20);
};

/**
 * The number a KPI shows: at most four decimals, so 100/3 fits its card and 0.1 + 0.2 reads 0.3.
 * Below 1 the limit is four significant digits instead, so a small value never reads as 0.
 */
const roundForKpi = (n: number): number =>
  Number(Math.abs(n) < 1 ? n.toPrecision(4) : n.toFixed(4));

/** KPI counter at `progress` (0..1). Scale and digits come from the target, so they never jump. */
export function formatKpiValue(target: number, progress: number): string {
  const end = roundForKpi(target);
  const decimals = decimalsOf(end);
  const factor = 10 ** decimals;
  const current = Math.round(end * progress * factor) / factor;
  if (end >= 1_000_000) return `${(current / 1_000_000).toFixed(1)}M`;
  if (end >= 1_000) return `${(current / 1_000).toFixed(1)}K`;
  return current.toFixed(decimals);
}

/** Size of a percentage change: at least one decimal ("12.0"), more when it is written with more. */
export function formatKpiChange(change: number): string {
  const size = Math.abs(roundForKpi(change));
  return size.toFixed(Math.max(decimalsOf(size), 1));
}

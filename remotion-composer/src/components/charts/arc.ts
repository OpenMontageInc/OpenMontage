/**
 * Build an SVG arc path for a pie/donut slice.
 */
export function describeArc(
  cx: number,
  cy: number,
  outerR: number,
  innerR: number,
  startAngle: number,
  endAngle: number
): string {
  // The slice angles are summed up, so a 100% slice can end just short of a full turn.
  if (endAngle - startAngle > 2 * Math.PI - 1e-6) {
    const circle = describeCircle(cx, cy, outerR, startAngle, 1);
    return innerR <= 0 ? circle : `${circle} ${describeCircle(cx, cy, innerR, startAngle, 0)}`;
  }

  const outerStart = polarToCartesian(cx, cy, outerR, startAngle);
  const outerEnd = polarToCartesian(cx, cy, outerR, endAngle);
  const largeArc = endAngle - startAngle > Math.PI ? 1 : 0;

  if (innerR <= 0) {
    // Full pie slice
    return [
      `M ${cx} ${cy}`,
      `L ${outerStart.x} ${outerStart.y}`,
      `A ${outerR} ${outerR} 0 ${largeArc} 1 ${outerEnd.x} ${outerEnd.y}`,
      "Z",
    ].join(" ");
  }

  // Donut slice
  const innerStart = polarToCartesian(cx, cy, innerR, startAngle);
  const innerEnd = polarToCartesian(cx, cy, innerR, endAngle);

  return [
    `M ${outerStart.x} ${outerStart.y}`,
    `A ${outerR} ${outerR} 0 ${largeArc} 1 ${outerEnd.x} ${outerEnd.y}`,
    `L ${innerEnd.x} ${innerEnd.y}`,
    `A ${innerR} ${innerR} 0 ${largeArc} 0 ${innerStart.x} ${innerStart.y}`,
    "Z",
  ].join(" ");
}

/** A whole circle as two half circles: SVG draws nothing for an arc that ends where it starts. */
function describeCircle(
  cx: number,
  cy: number,
  r: number,
  startAngle: number,
  sweep: 0 | 1
): string {
  const start = polarToCartesian(cx, cy, r, startAngle);
  const half = polarToCartesian(cx, cy, r, startAngle + Math.PI);
  return [
    `M ${start.x} ${start.y}`,
    `A ${r} ${r} 0 0 ${sweep} ${half.x} ${half.y}`,
    `A ${r} ${r} 0 0 ${sweep} ${start.x} ${start.y}`,
    "Z",
  ].join(" ");
}

function polarToCartesian(
  cx: number,
  cy: number,
  r: number,
  angle: number
): { x: number; y: number } {
  return {
    x: cx + r * Math.cos(angle),
    y: cy + r * Math.sin(angle),
  };
}

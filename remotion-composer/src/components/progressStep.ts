/**
 * Progress in percent of the "step" animation. `time` goes from 0 to 1, and the bar moves
 * to `progress` in equal steps.
 */
export function steppedProgress(time: number, steps: number, progress: number): number {
  return (Math.floor(time * steps) / steps) * progress;
}

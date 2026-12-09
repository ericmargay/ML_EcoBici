// A y-axis that starts at zero and ends on a clean number.

const STEPS = [1, 2, 5, 10];

/** Tick values from 0 up to the first clean number at or above `dataMax`, about `target` steps. */
export function niceTicks(dataMax: number, target = 4): number[] {
  if (!(dataMax > 0)) return [0, 1];
  const rough = dataMax / target;
  const magnitude = 10 ** Math.floor(Math.log10(rough));
  const step = (STEPS.find((candidate) => candidate * magnitude >= rough) ?? 10) * magnitude;
  const ticks: number[] = [];
  for (let index = 0; index * step < dataMax + step - 1e-9; index += 1) {
    ticks.push(Number((index * step).toPrecision(12)));
  }
  return ticks;
}

/** Map a value in [0, max] to a pixel position in [from, to]. */
export function linear(value: number, max: number, from: number, to: number): number {
  return from + (max === 0 ? 0 : value / max) * (to - from);
}

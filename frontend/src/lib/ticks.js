/** Round-number ticks covering [lo, hi]; the axis always includes zero (no truncated bars). */
export function niceTicks(lo, hi, count = 4) {
  const min = Math.min(0, lo);
  const max = Math.max(0, hi);
  if (!Number.isFinite(min) || !Number.isFinite(max) || min === max) return [0, 1];
  const raw = (max - min) / count;
  const magnitude = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * magnitude).find((s) => (max - min) / s <= count) || raw;
  const start = Math.floor(min / step) * step;
  const end = Math.ceil(max / step) * step;
  const ticks = [];
  for (let value = start; value <= end + step / 2; value += step) ticks.push(Number(value.toFixed(10)));
  return ticks;
}

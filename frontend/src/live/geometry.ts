export type LonLat = [number, number];

/** The point a given fraction of the way along a line. */
export function along(line: LonLat[], fraction: number): LonLat {
  if (line.length < 2) return line[0] ?? [0, 0];
  const reached = [0];
  for (let i = 1; i < line.length; i++) {
    const [a, b] = [line[i - 1], line[i]];
    reached.push(reached[i - 1] + Math.hypot(b[0] - a[0], b[1] - a[1]));
  }
  const target = Math.min(Math.max(fraction, 0), 1) * reached[reached.length - 1];
  let i = 1;
  while (i < line.length - 1 && reached[i] < target) i++;
  const span = reached[i] - reached[i - 1];
  const share = span > 0 ? (target - reached[i - 1]) / span : 0;
  const [a, b] = [line[i - 1], line[i]];
  return [a[0] + (b[0] - a[0]) * share, a[1] + (b[1] - a[1]) * share];
}

/** The part of a line that has not been driven yet. */
export function remaining(line: LonLat[], fraction: number): LonLat[] {
  if (line.length < 2) return [];
  const here = along(line, fraction);
  let total = 0;
  const reached = [0];
  for (let i = 1; i < line.length; i++) {
    total += Math.hypot(line[i][0] - line[i - 1][0], line[i][1] - line[i - 1][1]);
    reached.push(total);
  }
  return [here, ...line.filter((_, i) => reached[i] > fraction * total)];
}

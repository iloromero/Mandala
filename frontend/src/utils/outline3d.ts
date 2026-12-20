type Point = [number, number];

/** Drop points that change an outline by less than `tolerance` mm; 3D needs far fewer than cutting does. */
export function thinned(points: Point[], tolerance = 0.08): Point[] {
  if (points.length < 9) return points;
  const keep = new Uint8Array(points.length);
  const last = points.length - 1;
  // A closed outline needs two fixed points, so split it at the one farthest from the start
  let far = 0;
  let reach = -1;
  for (let i = 1; i <= last; i++) {
    const d = Math.hypot(points[i][0] - points[0][0], points[i][1] - points[0][1]);
    if (d > reach) [reach, far] = [d, i];
  }
  keep[0] = keep[far] = keep[last] = 1;
  const open: [number, number][] = [
    [0, far],
    [far, last],
  ];
  while (open.length) {
    const [a, b] = open.pop()!;
    const [ax, ay] = points[a];
    const dx = points[b][0] - ax;
    const dy = points[b][1] - ay;
    const length = Math.hypot(dx, dy) || 1e-9;
    let worst = tolerance;
    let at = -1;
    for (let i = a + 1; i < b; i++) {
      const off = Math.abs(dx * (points[i][1] - ay) - dy * (points[i][0] - ax)) / length;
      if (off > worst) [worst, at] = [off, i];
    }
    if (at > 0) {
      keep[at] = 1;
      open.push([a, at], [at, b]);
    }
  }
  return points.filter((_, i) => keep[i]);
}

/** True when a point lies inside a closed outline. */
export function contains(outline: Point[], [x, y]: Point): boolean {
  let inside = false;
  for (let i = 0, j = outline.length - 1; i < outline.length; j = i++) {
    const [xi, yi] = outline[i];
    const [xj, yj] = outline[j];
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

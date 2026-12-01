// Orthogonal routing uses card boundaries as obstacles and keeps connection
// meaning separate from its geometry. All coordinates are canvas coordinates.
const SIDES = ['top', 'right', 'bottom', 'left'];
const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
const direction = { top: [0, -1], right: [1, 0], bottom: [0, 1], left: [-1, 0] };

export function nearestAnchor(box, point) {
  const distances = [
    { side: 'top', distance: Math.abs(point.y - box.y) },
    { side: 'right', distance: Math.abs(point.x - box.x - box.width) },
    { side: 'bottom', distance: Math.abs(point.y - box.y - box.height) },
    { side: 'left', distance: Math.abs(point.x - box.x) },
  ].sort((a, b) => a.distance - b.distance);
  const side = distances[0].side;
  const offset = side === 'top' || side === 'bottom'
    ? (point.x - box.x) / box.width
    : (point.y - box.y) / box.height;
  return { side, offset: clamp(offset, 0.04, 0.96) };
}

export function anchorPoint(box, anchor) {
  const offset = clamp(Number.isFinite(anchor?.offset) ? anchor.offset : 0.5, 0, 1);
  const side = SIDES.includes(anchor?.side) ? anchor.side : 'right';
  const points = {
    top: { x: box.x + box.width * offset, y: box.y },
    right: { x: box.x + box.width, y: box.y + box.height * offset },
    bottom: { x: box.x + box.width * offset, y: box.y + box.height },
    left: { x: box.x, y: box.y + box.height * offset },
  };
  return { ...points[side], side };
}

export function connectionArrow(end, length) {
  const [dx, dy] = direction[end.side];
  const x = end.x + dx * length, y = end.y + dy * length;
  const wing = length * .47;
  return `M${x - dy * wing},${y + dx * wing} L${end.x},${end.y} L${x + dy * wing},${y - dx * wing}`;
}

function automaticAnchors(source, target) {
  const dx = target.x + target.width / 2 - source.x - source.width / 2;
  const dy = target.y + target.height / 2 - source.y - source.height / 2;
  if (Math.abs(dx) / Math.max(source.width, target.width) > Math.abs(dy) / Math.max(source.height, target.height)) {
    return [{ side: dx >= 0 ? 'right' : 'left', offset: .5 }, { side: dx >= 0 ? 'left' : 'right', offset: .5 }];
  }
  return [{ side: dy >= 0 ? 'bottom' : 'top', offset: .5 }, { side: dy >= 0 ? 'top' : 'bottom', offset: .5 }];
}

export function spreadConnectionAnchors(edges, boxesByNode) {
  const assignments = new Map();
  const buckets = new Map();
  for (const edge of edges) {
    const source = boxesByNode.get(edge.source), target = boxesByNode.get(edge.target);
    if (!source || !target || source.id === target.id) continue;
    const defaults = automaticAnchors(source, target);
    assignments.set(edge.id, { source_anchor: edge.source_anchor, target_anchor: edge.target_anchor });
    for (const [index, endpoint] of ['source', 'target'].entries()) {
      const box = index === 0 ? source : target;
      const opposite = index === 0 ? target : source;
      const explicit = edge[`${endpoint}_anchor`];
      const side = explicit?.side || defaults[index].side;
      const key = `${box.id}:${side}`;
      if (!buckets.has(key)) buckets.set(key, { side, length: ['top', 'bottom'].includes(side) ? box.width : box.height, fixed: [], automatic: [] });
      const bucket = buckets.get(key);
      if (explicit) bucket.fixed.push(clamp(Number.isFinite(explicit.offset) ? explicit.offset : .5, 0, 1));
      else bucket.automatic.push({ edgeId: edge.id, endpoint, position: ['top', 'bottom'].includes(side) ? opposite.x + opposite.width / 2 : opposite.y + opposite.height / 2 });
    }
  }
  for (const bucket of buckets.values()) {
    const count = bucket.automatic.length;
    if (!count) continue;
    bucket.automatic.sort((a, b) => a.position - b.position || a.edgeId.localeCompare(b.edgeId) || a.endpoint.localeCompare(b.endpoint));
    const gutter = Math.min(.2, Math.max(.04, 18 / bucket.length));
    const boundaries = [gutter, ...new Set(bucket.fixed.filter(offset => offset > gutter && offset < 1 - gutter).sort((a, b) => a - b)), 1 - gutter];
    const gaps = boundaries.slice(1).map((end, index) => {
      const start = boundaries[index];
      const quota = count * (end - start) / (1 - 2 * gutter);
      return { start, end, count: Math.floor(quota), remainder: quota % 1 };
    });
    const remaining = count - gaps.reduce((sum, gap) => sum + gap.count, 0);
    const priority = [...gaps].sort((a, b) => b.remainder - a.remainder || a.start - b.start);
    for (let index = 0; index < remaining; index++) priority[index].count++;
    const offsets = gaps.flatMap(gap => Array.from({ length: gap.count }, (_, index) => gap.start + (index + 1) * (gap.end - gap.start) / (gap.count + 1)));
    bucket.automatic.forEach((item, index) => { assignments.get(item.edgeId)[`${item.endpoint}_anchor`] = { side: bucket.side, offset: offsets[index] }; });
  }
  return assignments;
}

function inside(point, rectangle) {
  return point.x > rectangle.left + .01 && point.x < rectangle.right - .01
    && point.y > rectangle.top + .01 && point.y < rectangle.bottom - .01;
}
function blocked(a, b, obstacles) {
  return obstacles.some(rectangle => {
    if (a.x === b.x) {
      return a.x > rectangle.left + .01 && a.x < rectangle.right - .01
        && Math.max(a.y, b.y) > rectangle.top + .01 && Math.min(a.y, b.y) < rectangle.bottom - .01;
    }
    return a.y > rectangle.top + .01 && a.y < rectangle.bottom - .01
      && Math.max(a.x, b.x) > rectangle.left + .01 && Math.min(a.x, b.x) < rectangle.right - .01;
  });
}
function crossingPenalty(a, b, segments) {
  let cost = 0;
  const horizontal = a.y === b.y;
  for (const [c, d] of segments) {
    if (horizontal === (c.y === d.y)) {
      const along = horizontal ? 'x' : 'y', across = horizontal ? 'y' : 'x';
      if (Math.abs(a[across] - c[across]) < 1) {
        const shared = Math.min(Math.max(a[along], b[along]), Math.max(c[along], d[along]))
          - Math.max(Math.min(a[along], b[along]), Math.min(c[along], d[along]));
        if (shared > 2) cost += shared;
      }
      continue;
    }
    const h1 = horizontal ? a : c, h2 = horizontal ? b : d;
    const v1 = horizontal ? c : a, v2 = horizontal ? d : b;
    if (v1.x > Math.min(h1.x, h2.x) + 2 && v1.x < Math.max(h1.x, h2.x) - 2
      && h1.y > Math.min(v1.y, v2.y) + 2 && h1.y < Math.max(v1.y, v2.y) - 2) cost += 85;
  }
  return cost;
}

function directRoute(start, end, obstacles, segments) {
  const middleX = (start.x + end.x) / 2, middleY = (start.y + end.y) / 2;
  const candidates = [
    [start, { x: end.x, y: start.y }, end],
    [start, { x: start.x, y: end.y }, end],
    [start, { x: middleX, y: start.y }, { x: middleX, y: end.y }, end],
    [start, { x: start.x, y: middleY }, { x: end.x, y: middleY }, end],
  ];
  for (const points of candidates) {
    const route = simplify(points);
    if (route.slice(1).every((point, index) => !blocked(route[index], point, obstacles) && !crossingPenalty(route[index], point, segments))) return route;
  }
  return null;
}

// A binary heap avoids repeatedly sorting the full search frontier.
function enqueue(queue, item) {
  queue.push(item);
  let index = queue.length - 1;
  while (index > 0) {
    const parent = Math.floor((index - 1) / 2);
    if (queue[parent].score <= item.score) break;
    queue[index] = queue[parent]; index = parent;
  }
  queue[index] = item;
}
function dequeue(queue) {
  const first = queue[0], last = queue.pop();
  if (!queue.length) return first;
  let index = 0;
  while (index * 2 + 1 < queue.length) {
    let child = index * 2 + 1;
    if (child + 1 < queue.length && queue[child + 1].score < queue[child].score) child++;
    if (last.score <= queue[child].score) break;
    queue[index] = queue[child]; index = child;
  }
  queue[index] = last;
  return first;
}

function shortestRoute(start, end, obstacles, segments) {
  const direct = directRoute(start, end, obstacles, segments);
  if (direct) return direct;
  const xs = [...new Set([start.x, end.x, ...obstacles.flatMap(box => [box.left, box.right])])].sort((a, b) => a - b);
  const ys = [...new Set([start.y, end.y, ...obstacles.flatMap(box => [box.top, box.bottom])])].sort((a, b) => a - b);
  xs.unshift(xs[0] - 35); xs.push(xs.at(-1) + 35);
  ys.unshift(ys[0] - 35); ys.push(ys.at(-1) + 35);
  const width = xs.length;
  const startIndex = ys.indexOf(start.y) * width + xs.indexOf(start.x);
  const endIndex = ys.indexOf(end.y) * width + xs.indexOf(end.x);
  const pointAt = index => ({ x: xs[index % width], y: ys[Math.floor(index / width)] });
  const queue = [{ index: startIndex, direction: '', cost: 0, score: 0, previous: null }];
  const best = new Map();
  const passable = new Map();
  const crossings = new Map();
  let visited = 0;
  while (queue.length && visited < 14000) {
    const current = dequeue(queue);
    const key = `${current.index}:${current.direction}`;
    if (best.has(key) && best.get(key) < current.cost) continue;
    if (current.index === endIndex) {
      const route = [];
      let step = current;
      while (step) { route.push(pointAt(step.index)); step = step.previous; }
      return route.reverse();
    }
    visited++;
    const x = current.index % width, y = Math.floor(current.index / width);
    const neighbors = [];
    if (x) neighbors.push(current.index - 1);
    if (x + 1 < width) neighbors.push(current.index + 1);
    if (y) neighbors.push(current.index - width);
    if (y + 1 < ys.length) neighbors.push(current.index + width);
    const a = pointAt(current.index);
    for (const index of neighbors) {
      const b = pointAt(index);
      const segmentKey = `${Math.min(current.index, index)}:${Math.max(current.index, index)}`;
      if (!passable.has(segmentKey)) passable.set(segmentKey, !obstacles.some(box => inside(b, box)) && !blocked(a, b, obstacles));
      if (!passable.get(segmentKey)) continue;
      const nextDirection = a.x === b.x ? 'v' : 'h';
      const length = Math.abs(a.x - b.x) + Math.abs(a.y - b.y);
      const bend = current.direction && current.direction !== nextDirection ? 24 : 0;
      if (!crossings.has(segmentKey)) crossings.set(segmentKey, crossingPenalty(a, b, segments));
      const cost = current.cost + length + bend + crossings.get(segmentKey);
      const nextKey = `${index}:${nextDirection}`;
      if (best.has(nextKey) && best.get(nextKey) <= cost) continue;
      best.set(nextKey, cost);
      enqueue(queue, { index, direction: nextDirection, cost, score: cost + Math.abs(end.x - b.x) + Math.abs(end.y - b.y), previous: current });
    }
  }
  return null;
}

function simplify(points) {
  const result = [];
  for (const point of points) {
    const previous = result.at(-1), before = result.at(-2);
    if (previous && previous.x === point.x && previous.y === point.y) continue;
    if (before && ((before.x === previous.x && previous.x === point.x) || (before.y === previous.y && previous.y === point.y))) result.pop();
    result.push(point);
  }
  return result;
}
function roundedPath(points, clearance) {
  if (points.length < 2) return '';
  let path = `M${points[0].x},${points[0].y}`;
  for (let index = 1; index < points.length - 1; index++) {
    const before = points[index - 1], point = points[index], after = points[index + 1];
    const firstLength = Math.hypot(point.x - before.x, point.y - before.y);
    const nextLength = Math.hypot(after.x - point.x, after.y - point.y);
    const radius = Math.min(13, clearance, firstLength / 2, nextLength / 2);
    const entry = { x: point.x + (before.x - point.x) * radius / firstLength, y: point.y + (before.y - point.y) * radius / firstLength };
    const exit = { x: point.x + (after.x - point.x) * radius / nextLength, y: point.y + (after.y - point.y) * radius / nextLength };
    path += ` L${entry.x},${entry.y} Q${point.x},${point.y} ${exit.x},${exit.y}`;
  }
  const last = points.at(-1);
  return `${path} L${last.x},${last.y}`;
}

// Bend an existing route with its two endpoints while the layout settles.
// Keeping the original waypoints also keeps the final route stable.
export function moveConnectionEndpoints(route, start, end) {
  const points = [start];
  const totalLength = route.segments.reduce((length, [a, b]) => length + Math.hypot(b.x - a.x, b.y - a.y), 0);
  let distance = 0;
  for (const [index, [a, b]] of route.segments.entries()) {
    distance += Math.hypot(b.x - a.x, b.y - a.y);
    if (index === route.segments.length - 1) break;
    const weight = totalLength ? distance / totalLength : 0;
    const point = {
      x: b.x + (start.x - route.start.x) * (1 - weight) + (end.x - route.end.x) * weight,
      y: b.y + (start.y - route.start.y) * (1 - weight) + (end.y - route.end.y) * weight,
    };
    const previous = points.at(-1);
    if (Math.hypot(point.x - previous.x, point.y - previous.y) > .01 && Math.hypot(point.x - end.x, point.y - end.y) > .01) points.push(point);
  }
  return roundedPath([...points, end], route.clearance);
}

export function routeConnection(source, target, allBoxes, edge, occupiedSegments = [], overview = false) {
  const defaults = automaticAnchors(source, target);
  const start = anchorPoint(source, edge.source_anchor || defaults[0]);
  const end = anchorPoint(target, edge.target_anchor || defaults[1]);
  if (overview) {
    const [sx, sy] = direction[start.side], [tx, ty] = direction[end.side];
    const exit = { x: start.x + 16 * sx, y: start.y + 16 * sy };
    const approach = { x: end.x + 16 * tx, y: end.y + 16 * ty };
    const horizontal = ['left', 'right'].includes(start.side);
    const middle = horizontal ? (exit.x + approach.x) / 2 : (exit.y + approach.y) / 2;
    const bends = horizontal
      ? [{ x: middle, y: exit.y }, { x: middle, y: approach.y }]
      : [{ x: exit.x, y: middle }, { x: approach.x, y: middle }];
    const points = simplify([start, exit, ...bends, approach, end]);
    const segments = points.slice(1).map((point, index) => [points[index], point]);
    return { start, end, path: roundedPath(points, 13), segments, clearance: 13, label: { x: (start.x + end.x) / 2, y: (start.y + end.y) / 2 } };
  }
  const bounds = { left: Math.min(source.x, target.x) - 180, right: Math.max(source.x + source.width, target.x + target.width) + 180, top: Math.min(source.y, target.y) - 180, bottom: Math.max(source.y + source.height, target.y + target.height) + 180 };
  let boxes = allBoxes.length > 60 ? allBoxes.filter(box => box.x <= bounds.right && box.x + box.width >= bounds.left && box.y <= bounds.bottom && box.y + box.height >= bounds.top) : allBoxes;
  const relevantSegments = occupiedSegments.filter(([a, b]) => Math.min(a.x, b.x) <= bounds.right && Math.max(a.x, b.x) >= bounds.left && Math.min(a.y, b.y) <= bounds.bottom && Math.max(a.y, b.y) >= bounds.top);
  let clearance = 17;
  let middle = null;
  let startExit, endExit;
  for (const candidate of [17, 8, 3, 1]) {
    clearance = candidate;
    const obstacles = boxes.map(box => ({
      left: box.x - clearance, right: box.x + box.width + clearance,
      top: box.y - clearance, bottom: box.y + box.height + clearance,
    }));
    const startDirection = direction[start.side], endDirection = direction[end.side];
    startExit = { x: start.x + startDirection[0] * clearance, y: start.y + startDirection[1] * clearance };
    endExit = { x: end.x + endDirection[0] * clearance, y: end.y + endDirection[1] * clearance };
    if (obstacles.some(box => inside(startExit, box) || inside(endExit, box))) continue;
    middle = shortestRoute(startExit, endExit, obstacles, relevantSegments);
    if (middle) {
      // A nearby obstacle can push a route outside the initial neighborhood.
      // Validate against every card before accepting that shorter search.
      const omitted = allBoxes.filter(box => !boxes.includes(box));
      const routeSegments = middle.slice(1).map((point, index) => [middle[index], point]);
      const blockers = omitted.filter(box => routeSegments.some(([a, b]) => blocked(a, b, [{ left: box.x, right: box.x + box.width, top: box.y, bottom: box.y + box.height }])));
      if (!blockers.length) break;
      boxes = [...boxes, ...blockers];
      middle = null;
    }
  }
  // Overlapping cards can occlude every exit. A direct elbow remains selectable
  // until the cards are separated. Separated cards route around the obstacles.
  const route = simplify([start, ...(middle || [startExit, { x: startExit.x, y: endExit.y }, endExit]), end]);
  const segments = route.slice(1).map((point, index) => [route[index], point]);
  const longest = [...segments].sort((a, b) => Math.hypot(b[0].x - b[1].x, b[0].y - b[1].y) - Math.hypot(a[0].x - a[1].x, a[0].y - a[1].y))[0];
  return {
    start, end, path: roundedPath(route, clearance), segments, clearance,
    label: longest ? { x: (longest[0].x + longest[1].x) / 2, y: (longest[0].y + longest[1].y) / 2 } : start,
  };
}

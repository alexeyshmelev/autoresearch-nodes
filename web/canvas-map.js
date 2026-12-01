const folderColors = {
  sage: '#91a084', green: '#91a084', terracotta: '#b7967f', peach: '#b7967f', blue: '#849aa2',
};
const paths = new WeakMap();

function pathFor(owner, data) {
  const prior = paths.get(owner);
  if (prior?.data === data) return prior.path;
  const path = new Path2D(data);
  paths.set(owner, { data, path });
  return path;
}

function screenBox(element, camera, width, height, pixelRatio) {
  // The hit targets keep the original geometry. Snap the painted outline to device pixels.
  const snap = value => Math.round(value * pixelRatio) / pixelRatio;
  const left = Number.parseFloat(element.style.getPropertyValue('--world-x'));
  const top = Number.parseFloat(element.style.getPropertyValue('--world-y'));
  const x = snap(camera.x + left * camera.zoom), y = snap(camera.y + top * camera.zoom);
  const right = snap(camera.x + (left + Number.parseFloat(element.style.width)) * camera.zoom);
  const bottom = snap(camera.y + (top + Number.parseFloat(element.style.height)) * camera.zoom);
  if (right < 0 || bottom < 0 || x > width || y > height || right <= x || bottom <= y) return null;
  return { x, y, width: right - x, height: bottom - y };
}

function boxOutline(context, box, radius) {
  context.beginPath();
  context.roundRect(box.x, box.y, box.width, box.height, Math.min(radius, box.width / 5, box.height / 5));
}

function mapLabel(context, text, box) {
  if (!text || box.width < 86 || box.height < 24) return;
  context.font = '600 11px system-ui, sans-serif';
  context.textBaseline = 'top';
  const space = box.width - 12;
  if (context.measureText(text).width > space) {
    let low = 0, high = text.length;
    while (low < high) {
      const mid = Math.ceil((low + high) / 2);
      if (context.measureText(`${text.slice(0, mid)}…`).width <= space) low = mid;
      else high = mid - 1;
    }
    text = `${text.slice(0, low).trimEnd()}…`;
  }
  context.fillStyle = '#51493e';
  context.fillText(text, box.x + 6, box.y + 6);
}

function paintEdges(context, records, camera, selected, hovered, pixelRatio) {
  context.setTransform(camera.zoom * pixelRatio, 0, 0, camera.zoom * pixelRatio, camera.x * pixelRatio, camera.y * pixelRatio);
  context.lineCap = 'round';
  context.lineJoin = 'round';
  for (const record of records) {
    const { edge, continued, active, flowClass, hit, mapArrow } = record;
    const highlighted = edge.id === selected || edge.id === hovered;
    context.strokeStyle = highlighted ? '#a36447' : active ? (flowClass === 'repairing' ? '#9b751b' : '#3e7c50') : edge.links ? '#78886d' : '#9b8c75';
    context.globalAlpha = continued && !highlighted ? .28 : .86;
    context.lineWidth = (highlighted ? 1.5 : active ? 1.2 : .8) / camera.zoom;
    if (edge.proposed) context.setLineDash([3 / camera.zoom, 3 / camera.zoom]);
    context.stroke(pathFor(hit, hit.getAttribute('d')));
    if (edge.proposed) context.setLineDash([]);
    if (mapArrow) context.stroke(pathFor(record, mapArrow));
  }
  context.globalAlpha = 1;
  context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
}

export function paintCanvasMap({ surface, camera, width, height, groups, edges, selectedEdge, hoveredEdge }) {
  const context = surface.getContext('2d');
  const ratio = Math.min(2, window.devicePixelRatio || 1);
  const pixelWidth = Math.round(width * ratio), pixelHeight = Math.round(height * ratio);
  if (surface.width !== pixelWidth) surface.width = pixelWidth;
  if (surface.height !== pixelHeight) surface.height = pixelHeight;
  context.setTransform(ratio, 0, 0, ratio, 0, 0);
  context.clearRect(0, 0, width, height);
  for (const group of groups) {
    const box = screenBox(group, camera, width, height, ratio);
    if (!box) continue;
    const collapsed = group.classList.contains('collapsed');
    const color = folderColors[group.dataset.color] || '#a79b85';
    boxOutline(context, box, 4);
    context.fillStyle = collapsed ? '#ebe7d9' : `${color}19`;
    context.strokeStyle = color;
    context.lineWidth = 1;
    context.fill(); context.stroke();
    mapLabel(context, group.title, box);
  }
  paintEdges(context, edges, camera, selectedEdge, hoveredEdge, ratio);
}

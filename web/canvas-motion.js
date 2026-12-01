import { connectionArrow, moveConnectionEndpoints } from './routing.js';

function layerItems(layer, attribute) {
  return new Map(Array.from(layer.children, element => [element.dataset[attribute], element]));
}

export function captureLayout(world) {
  const capture = (layer, attribute) => new Map(Array.from(layerItems(layer, attribute),
    ([id, element]) => [id, element.getBoundingClientRect()]));
  return {
    cards: capture(world.querySelector('#nodes-layer'), 'nodeId'),
    folders: capture(world.querySelector('#groups-layer'), 'groupId'),
  };
}

function openingOrigin(folder, card) {
  const width = Math.min(folder.width * .82, card.width * .64);
  const height = Math.min(folder.height * .82, card.height * .64);
  return { left: folder.left + (folder.width - width) / 2, top: folder.top + (folder.height - height) / 2, width, height };
}

function movePoint(point, box, motion, remaining) {
  if (!motion) return point;
  return {
    ...point,
    x: point.x + (motion.x + (point.x - box.x) * motion.width) * remaining,
    y: point.y + (motion.y + (point.y - box.y) * motion.height) * remaining,
  };
}

export function animateLayout({ world, previous, opening, routes, folderEndpoints, zoom, frames, onFinish }) {
  const moving = new Map();
  const add = (element, origin, destination, id, entering = false) => {
    if (!origin || destination.width <= 0 || destination.height <= 0) return;
    const x = (origin.left - destination.left) / zoom, y = (origin.top - destination.top) / zoom;
    const width = origin.width / destination.width - 1, height = origin.height / destination.height - 1;
    if (!entering && Math.max(Math.abs(x * zoom), Math.abs(y * zoom),
      Math.abs(origin.width - destination.width), Math.abs(origin.height - destination.height)) < .75) return;
    moving.set(id, { element, x, y, width, height, entering });
  };
  const folders = layerItems(world.querySelector('#groups-layer'), 'groupId');
  for (const [id, element] of folders) {
    add(element, previous.folders.get(id), element.getBoundingClientRect(), folderEndpoints.get(id) || `group:${id}`);
  }
  for (const [id, element] of layerItems(world.querySelector('#nodes-layer'), 'nodeId')) {
    const destination = element.getBoundingClientRect();
    const origin = previous.cards.get(id);
    const entering = !origin && opening?.members.has(id);
    const folder = entering && (previous.folders.get(opening.from) || folders.get(opening.id)?.getBoundingClientRect());
    add(element, folder ? openingOrigin(folder, destination) : origin, destination, id, Boolean(entering));
  }
  if (!moving.size || moving.size > 120) return null;

  const lines = layerItems(world.querySelector('#edges'), 'edgeId');
  const arrows = layerItems(world.querySelector('#edge-arrows'), 'edgeId');
  const connections = [];
  for (const { id, route, source, target } of routes) {
    const from = moving.get(source.id), to = moving.get(target.id);
    if (!from && !to) continue;
    const line = lines.get(id);
    if (!line) continue;
    const paths = [...line.querySelectorAll('path')];
    const arrow = arrows.get(id);
    const label = line.querySelector('.edge-label');
    connections.push({ route, source, target, from, to, paths, arrow, arrowPath: arrow?.getAttribute('d'), label });
  }
  if (connections.length > 260) return null;

  world.classList.add('layout-moving');
  const arrowLength = Math.min(20, Math.max(6, 6 / zoom));
  const paint = remaining => {
    for (const { element, x, y, width, height, entering } of moving.values()) {
      element.style.transform = `translate(${x * remaining}px, ${y * remaining}px) scale(${1 + width * remaining}, ${1 + height * remaining})`;
      if (entering) element.style.opacity = String(1 - .84 * remaining);
    }
    for (const { route, source, target, from, to, paths, arrow, label } of connections) {
      const start = movePoint(route.start, source, from, remaining), end = movePoint(route.end, target, to, remaining);
      const path = moveConnectionEndpoints(route, start, end);
      for (const element of paths) element.setAttribute('d', path);
      arrow?.setAttribute('d', connectionArrow(end, arrowLength));
      if (label) label.style.opacity = String(1 - remaining);
    }
  };
  let started, finished = false;
  const duration = opening ? 760 : 560;
  const finish = () => {
    if (finished) return;
    finished = true;
    frames.cancel('layout');
    for (const { element } of moving.values()) {
      element.style.removeProperty('transform');
      element.style.removeProperty('opacity');
    }
    for (const { route, paths, arrow, arrowPath, label } of connections) {
      for (const element of paths) element.setAttribute('d', route.path);
      arrow?.setAttribute('d', arrowPath);
      label?.style.removeProperty('opacity');
    }
    world.classList.remove('layout-moving');
    onFinish();
  };
  const tick = now => {
    started ??= now;
    const progress = Math.min(1, (now - started) / duration);
    if (progress === 1) finish();
    else {
      paint((1 + Math.cos(Math.PI * progress)) / 2);
      frames.schedule('layout', tick);
    }
  };
  paint(1);
  frames.schedule('layout', tick);
  return finish;
}

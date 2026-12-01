// Index individual card edges and the neighborhood shown when browsing a folder.
export function indexFolderConnections(nodes, groups, edges) {
  const cards = new Map(nodes.map(node => [node.id, node]));
  const folders = new Map(groups.map(group => [group.id, group]));
  const byFolder = new Map(groups.map(group => [group.id, { internal: 0, inputs: new Map(), outputs: new Map() }]));
  const visibleEdges = [];
  function add(routes, card, folderId, edge) {
    const folder = folders.get(folderId);
    const key = JSON.stringify([Boolean(folder), folder?.id || card.id]);
    if (!routes.has(key)) {
      routes.set(key, { id: folder?.id || card.id, folder: Boolean(folder),
        title: folder?.title || card.title, number: folder ? null : card.number, count: 0, labels: [] });
    }
    const route = routes.get(key);
    route.count++;
    if (edge.label && route.labels.length < 2 && !route.labels.includes(edge.label)) route.labels.push(edge.label);
  }
  for (const edge of edges) {
    const source = cards.get(edge.source), target = cards.get(edge.target);
    if (!source || !target) continue;
    const from = folders.get(source.group_id), to = folders.get(target.group_id);
    if (!from?.collapsed && !to?.collapsed) visibleEdges.push(edge);
    if (from && from === to) {
      byFolder.get(from.id).internal++;
      continue;
    }
    if (from) add(byFolder.get(from.id).outputs, target, to?.id, edge);
    if (to) add(byFolder.get(to.id).inputs, source, from?.id, edge);
  }
  return { visibleEdges, byFolder };
}

// A repeated numbered batch series can be browsed as a single entry on the canvas.
export function folderSeriesView(groups, counts, pinned) {
  const batches = new Map();
  const usedIds = new Set(groups.map(group => group.id));
  const series = new Map(), byMember = new Map();
  for (const group of groups) {
    if (!group.collapsed || pinned.has(group.id)) continue;
    const match = group.title?.match(/^(.+?)\s+·\s+(\d{1,7})$/);
    if (!match) continue;
    const title = match[1].trim();
    if (!title) continue;
    if (!batches.has(title)) batches.set(title, []);
    batches.get(title).push({ group, number: Number(match[2]) });
  }
  for (const [title, batch] of batches) {
    const distinct = new Set(batch.map(item => item.number));
    if (distinct.size < 4 || distinct.size !== batch.length) continue;
    batch.sort((a, b) => a.number - b.number);
    const children = batch.map(item => item.group);
    let id = `folder-series:${title}`;
    while (usedIds.has(id)) id += ':';
    usedIds.add(id);
    const origin = savedGroupBox(children[0]);
    const entry = {
      id, title, collapsed: true, color: children[0].color,
      x: origin.x, y: origin.y, width: CLOSED_FOLDER_WIDTH,
      seriesChildren: children,
      cardCount: children.reduce((count, child) => count + (counts.get(child.id) || 0), 0),
    };
    series.set(id, entry);
    for (const child of children) byMember.set(child.id, entry);
  }
  const entries = [];
  const seen = new Set();
  for (const group of groups) {
    const entry = byMember.get(group.id) || group;
    if (seen.has(entry.id)) continue;
    seen.add(entry.id);
    entries.push(entry);
  }
  return { entries, series, byMember };
}

export const CLOSED_FOLDER_WIDTH = 288;
export const CLOSED_FOLDER_HEIGHT = 88;
const gap = 22;
const finite = (value, fallback) => Number.isFinite(value) ? value : fallback;

export function savedGroupBox(group) {
  return {
    id: `group:${group.id}`, x: finite(group.x, 0), y: finite(group.y, 0),
    width: group.collapsed ? Math.min(finite(group.width, CLOSED_FOLDER_WIDTH), CLOSED_FOLDER_WIDTH) : finite(group.width, 600),
    height: group.collapsed ? CLOSED_FOLDER_HEIGHT : finite(group.height, 500),
  };
}

function freeCanvasPosition(box, preferred, occupied) {
  const clear = (x, y) => occupied.every(other =>
    x + box.width + gap <= other.x || x >= other.x + other.width + gap ||
    y + box.height + gap <= other.y || y >= other.y + other.height + gap);
  if (clear(preferred.x, preferred.y)) return preferred;
  for (let ring = 1; ring <= 5; ring++) {
    for (let row = 0; row <= ring; row++) {
      const dx = (ring - row) * (box.width + gap), dy = row * (box.height + gap);
      for (const x of dx ? [preferred.x + dx, preferred.x - dx] : [preferred.x]) {
        for (const y of dy ? [preferred.y + dy, preferred.y - dy] : [preferred.y]) {
          if (clear(x, y)) return { x, y };
        }
      }
    }
  }
  const right = occupied.reduce((limit, other) => Math.max(limit, other.x + other.width), preferred.x);
  return { x: right + gap, y: preferred.y };
}

export function incrementalCanvasPositions(items, obstacles, edges, previous) {
  const placements = new Map();
  const occupied = new Map(obstacles.map(box => [box.id, box]));
  const pending = [];
  function place(box, position) {
    const entry = { x: position.x, y: position.y, savedX: box.x, savedY: box.y };
    if (box.stamp) entry.stamp = box.stamp;
    placements.set(box.key, entry);
    occupied.set(box.id, { ...box, x: entry.x, y: entry.y });
  }
  for (const box of items) {
    const last = previous.get(box.key);
    // An explicit edit wins even when it overlaps. Peers keep their displayed positions.
    if (last && last.savedX === box.x && last.savedY === box.y && (last.stamp || 0) === (box.stamp || 0)) place(box, last);
    else if (last || !box.autoPlace) place(box, box);
    else pending.push(box);
  }
  if (!pending.length) return placements;

  const neighbors = new Map(pending.map(box => [box.id, new Map()]));
  for (const edge of edges) {
    if (edge.proposed) continue;
    const weight = edge.links?.length || 1;
    for (const [id, peer, side] of [[edge.target, edge.source, 1], [edge.source, edge.target, -1]]) {
      const links = neighbors.get(id);
      if (!links) continue;
      const prior = links.get(peer);
      links.set(peer, { side: prior?.side ?? side, weight: (prior?.weight || 0) + weight });
    }
  }
  for (const box of pending) {
    let preferred = { x: box.x, y: box.y }, strength = 0;
    for (const [id, { side, weight }] of neighbors.get(box.id)) {
      const peer = occupied.get(id);
      if (!peer || weight <= strength) continue;
      preferred = { x: side > 0 ? peer.x + peer.width + gap : peer.x - box.width - gap, y: peer.y };
      strength = weight;
    }
    place(box, freeCanvasPosition(box, preferred, [...occupied.values()]));
  }
  return placements;
}

export function compactFolderPositions(groups, workBoxes, occupiedBoxes, pinned, force = false) {
  const positions = new Map();
  const folders = groups.filter(group => group.collapsed && !pinned.has(group.id)).map(group => ({ group, box: savedGroupBox(group) }));
  if (!folders.length || (!force && folders.length < 6)) return positions;
  folders.sort((a, b) => a.box.y - b.box.y || a.box.x - b.box.x || a.group.id.localeCompare(b.group.id));
  const rowStep = CLOSED_FOLDER_HEIGHT + gap;
  const columnStep = CLOSED_FOLDER_WIDTH + gap;
  const left = workBoxes.length ? Math.min(...workBoxes.map(box => box.x)) : Math.min(...folders.map(({ box }) => box.x));
  const workWidth = workBoxes.length ? Math.max(...workBoxes.map(box => box.x + box.width)) - left : 0;
  const columns = Math.min(9, Math.max(3, Math.ceil(Math.sqrt(folders.length * 0.65)), Math.floor((workWidth + gap) / columnStep)));
  const width = Math.max(...folders.map(({ box }) => box.x + box.width)) - Math.min(...folders.map(({ box }) => box.x));
  const height = folders.at(-1).box.y - folders[0].box.y + CLOSED_FOLDER_HEIGHT;
  if (!force && height < Math.ceil(folders.length / columns) * rowStep * 2 && width < columns * columnStep * 2) return positions;

  const obstacles = occupiedBoxes.concat(groups.filter(group => !group.collapsed || pinned.has(group.id)).map(savedGroupBox));
  const shelfWidth = Math.min(columns, folders.length) * columnStep - gap;
  const baseX = Math.round(left + Math.max(0, (workWidth - shelfWidth) / 2));
  const baseY = Math.round(workBoxes.length ? Math.max(...workBoxes.map(box => box.y + box.height)) + 72 : folders[0].box.y);
  let row = 0, nextFolder = 0;
  while (nextFolder < folders.length) {
    const y = baseY + row * rowStep;
    const covering = obstacles.filter(box => box.y - gap < y + CLOSED_FOLDER_HEIGHT && box.y + box.height + gap > y);
    for (let column = 0; column < columns && nextFolder < folders.length; column++) {
      const x = baseX + column * columnStep;
      if (covering.some(box => box.x - gap < x + CLOSED_FOLDER_WIDTH && box.x + box.width + gap > x)) continue;
      positions.set(folders[nextFolder++].group.id, { x, y });
    }
    row++;
  }
  return positions;
}

export function currentCanvas(nodes, edges, folderView, protectedCards, savedLayout) {
  if (savedLayout) return { nodes, folders: folderView.entries };
  const historicalSeries = group => group.seriesChildren && /^(earlier|older|previous|past|historical|history|archive)\b/i.test(group.title);
  const historicalGroups = new Set(folderView.entries.filter(historicalSeries).flatMap(group => group.seriesChildren.map(child => child.id)));
  const obsolete = node => node.tags?.includes('canvas:history') || node.stale || node.superseded_by || ['stale', 'superseded'].includes(node.status);
  const inUse = node => protectedCards.has(node.id) || node.hold_requested ||
    ['running', 'repairing', 'recovering', 'queued', 'planned', 'held', 'blocked'].includes(node.status);
  const pinnedIds = new Set(nodes.filter(inUse).map(node => node.id));
  const activeInputs = new Set(edges.filter(edge => !edge.proposed && pinnedIds.has(edge.target) &&
    ['input', 'ancestry', undefined].includes(edge.relation)).map(edge => edge.source));
  const standalone = nodes.filter(node => !historicalGroups.has(node.group_id));
  const standaloneIds = new Set(standalone.map(node => node.id));
  const retained = new Set(nodes.filter(node => pinnedIds.has(node.id) || activeInputs.has(node.id) ||
    (standaloneIds.has(node.id) && !obsolete(node))).map(node => node.id));
  const inputs = new Map();
  for (const edge of edges) {
    if (edge.proposed || !['input', 'ancestry', undefined].includes(edge.relation) || !standaloneIds.has(edge.source)) continue;
    if (!inputs.has(edge.target)) inputs.set(edge.target, []);
    inputs.get(edge.target).push(edge.source);
  }
  // Iteration includes additions. A source remains visible while current work relies on it.
  for (const id of retained) for (const source of inputs.get(id) || []) retained.add(source);
  const current = nodes.filter(node => retained.has(node.id));
  const occupiedGroups = new Set(current.map(node => node.group_id));
  const busyGroups = new Set(current.filter(node => pinnedIds.has(node.id) || activeInputs.has(node.id)).map(node => node.group_id));
  const nonempty = new Set(nodes.map(node => node.group_id));
  const folders = folderView.entries.filter(group => {
    if (historicalSeries(group)) {
      return group.seriesChildren.some(child => busyGroups.has(child.id));
    }
    if (group.seriesChildren) return group.seriesChildren.some(child => occupiedGroups.has(child.id));
    return occupiedGroups.has(group.id) || !group.collapsed && !nonempty.has(group.id) && !!group.owner_positioned;
  });
  return { nodes: current, folders };
}

export function placeConnectedFolders(groups, cards, edges, endpoints, pinned, fallback) {
  const positions = new Map(fallback);
  const boxes = new Map(cards.map(card => [card.id, card]));
  const ids = new Map(groups.map(group => [group.id, endpoints.get(group.id) || savedGroupBox(group).id]));
  for (const group of groups) boxes.set(ids.get(group.id), { ...savedGroupBox(group), ...positions.get(group.id) });
  const neighbors = new Map();
  const add = (id, peer, weight) => {
    if (!neighbors.has(id)) neighbors.set(id, new Map());
    const connections = neighbors.get(id);
    connections.set(peer, (connections.get(peer) || 0) + weight);
  };
  for (const edge of edges) {
    if (edge.proposed || !boxes.has(edge.source) || !boxes.has(edge.target)) continue;
    const weight = Math.sqrt(edge.links?.length || 1);
    add(edge.source, edge.target, weight);
    add(edge.target, edge.source, weight);
  }
  const strength = id => [...(neighbors.get(id)?.values() || [])].reduce((sum, weight) => sum + weight, 0);
  const movable = groups.filter(group => group.collapsed && !pinned.has(group.id) && neighbors.has(ids.get(group.id)))
    .sort((a, b) => strength(ids.get(b.id)) - strength(ids.get(a.id)) || a.id.localeCompare(b.id));
  const gutter = 42;
  for (const group of movable) {
    const id = ids.get(group.id), box = boxes.get(id);
    const peers = [...neighbors.get(id)].map(([peer, weight]) => ({ box: boxes.get(peer), weight }));
    const obstacles = [...boxes].filter(([key]) => key !== id).map(([, item]) => item);
    const { width, height } = box;
    const score = ({ x, y }) => peers.reduce((sum, { box: peer, weight }) => sum + weight * (
      Math.max(peer.x - x - width, x - peer.x - peer.width, 0)
      + Math.max(peer.y - y - height, y - peer.y - peer.height, 0)
    ), 0);
    const clear = ({ x, y }) => obstacles.every(peer =>
      x + width + gutter <= peer.x || peer.x + peer.width + gutter <= x ||
      y + height + gutter <= peer.y || peer.y + peer.height + gutter <= y);
    let best = box, distance = clear(box) ? score(box) : Infinity;
    for (const { box: peer } of peers) {
      for (const offset of [0, -1, 1, -2, 2]) {
        const x = Math.round(peer.x + (peer.width - width) / 2 + offset * (width + gutter));
        const y = Math.round(peer.y + (peer.height - height) / 2 + offset * (height + gutter));
        for (const candidate of [
          { x, y: peer.y - height - gutter }, { x, y: peer.y + peer.height + gutter },
          { x: peer.x - width - gutter, y }, { x: peer.x + peer.width + gutter, y },
        ]) {
          const cost = score(candidate);
          if (cost < distance && clear(candidate)) { best = candidate; distance = cost; }
        }
      }
    }
    if (best !== box) {
      positions.set(group.id, best);
      boxes.set(id, { ...box, ...best });
    }
  }
  return positions;
}

export function projectTreeView(nodes) {
  const trees = nodes.filter(node => node.project_tree || Object.hasOwn(node, 'file_tree_host'));
  const local = node => ['local', 'local-mac', 'localhost'].includes(node.file_tree_host);
  const primary = trees.find(node => node.project_tree) || trees.find(local) || trees[0];
  return {
    primary,
    aliases: new Map(trees.filter(node => node !== primary).map(node => [node.id, primary.id])),
  };
}

// Preserve direct edges and represent each ordered pair of closed endpoints with one selectable link.
export function canvasConnections(nodes, groups, edges, folderView, treeAliases) {
  const cards = new Map(nodes.map(node => [node.id, node]));
  const folders = new Map(groups.filter(group => group.collapsed).map(group => [group.id, group]));
  const direct = [], bundles = new Map();
  const reserved = new Set([...cards.keys(), ...edges.map(edge => edge.id)]);
  const folderEndpoints = new Map();
  function endpoint(cardId) {
    const id = treeAliases.get(cardId) || cardId;
    const card = cards.get(id);
    if (!card) return null;
    const folder = folders.get(card.group_id);
    if (!folder) return { id, card };
    const entry = folderView.byMember.get(folder.id) || folder;
    if (!folderEndpoints.has(entry.id)) {
      let key = `canvas-folder:${entry.id}`;
      while (reserved.has(key)) key += ':';
      reserved.add(key);
      folderEndpoints.set(entry.id, key);
    }
    return { id: folderEndpoints.get(entry.id), folder: entry };
  }
  for (const edge of edges) {
    const from = endpoint(edge.source), to = endpoint(edge.target);
    if (!from || !to || from.id === to.id) continue;
    if (!from.folder && !to.folder && edge.source === from.id && edge.target === to.id) {
      direct.push(edge);
      continue;
    }
    const pair = JSON.stringify([from.id, to.id]);
    if (!bundles.has(pair)) {
      let id = 'canvas-links:' + pair;
      while (reserved.has(id)) id += ':';
      reserved.add(id);
      bundles.set(pair, { id, source: from.id, target: to.id, from, to, links: [] });
    }
    bundles.get(pair).links.push(edge);
  }
  const list = [...bundles.values()];
  return { edges: [...direct, ...list], bundles: new Map(list.map(bundle => [bundle.id, bundle])), folderEndpoints };
}

// Work cards share a row grid. The reading order respects direct dependencies and the saved order
// among unrelated cards. Expanded folders and positions chosen by the owner act as obstacles.
export function alignCanvasCards(cards, directEdges, obstacles) {
  const positions = new Map();
  if (!cards.length) return positions;
  const byId = new Map(cards.map(card => [card.id, card]));
  const incoming = new Map(cards.map(card => [card.id, 0]));
  const neighbors = new Map(cards.map(card => [card.id, []]));
  for (const edge of directEdges) {
    if (edge.proposed || edge.relation === 'guidance' || !byId.has(edge.source) || !byId.has(edge.target)) continue;
    incoming.set(edge.target, incoming.get(edge.target) + 1);
    neighbors.get(edge.source).push(edge.target);
  }
  const priority = card => card.role === 'Project' ? 0 : card.isTree ? 1 : 2;
  const original = [...cards].sort((a, b) => priority(a) - priority(b) || a.y - b.y || a.x - b.x || a.id.localeCompare(b.id));
  const remaining = new Set(original.map(card => card.id));
  const placed = [];
  while (remaining.size) {
    const next = original.find(card => remaining.has(card.id) && incoming.get(card.id) === 0)
      || byId.get(remaining.values().next().value);
    remaining.delete(next.id);
    placed.push(next);
    for (const id of neighbors.get(next.id)) incoming.set(id, incoming.get(id) - 1);
  }

  const columns = Math.min(5, Math.max(1, Math.ceil(Math.sqrt(cards.length))));
  const lanes = Array.from({ length: columns }, () => []);
  placed.forEach((card, index) => lanes[index % columns].push(card));
  const xOrigin = Math.round(Math.min(...cards.map(card => card.x)));
  let y = Math.round(Math.min(...cards.map(card => card.y)));
  let left = xOrigin;
  const slots = lanes.map(lane => {
    const slot = { lane, x: left, next: 0 };
    left += Math.max(320, ...lane.map(card => card.width)) + 72;
    return slot;
  });
  while (positions.size < placed.length) {
    let rowHeight = 0;
    let nextClearY = Infinity;
    for (const slot of slots) {
      const card = slot.lane[slot.next];
      if (!card) continue;
      let blockedUntil = y;
      for (const box of obstacles) {
        if (slot.x < box.x + box.width + 24 && slot.x + card.width + 24 > box.x
          && y < box.y + box.height + 24 && y + card.height + 24 > box.y) {
          blockedUntil = Math.max(blockedUntil, Math.ceil(box.y + box.height) + 32);
        }
      }
      if (blockedUntil > y) {
        nextClearY = Math.min(nextClearY, blockedUntil);
        continue;
      }
      positions.set(card.id, { x: slot.x, y });
      slot.next++;
      rowHeight = Math.max(rowHeight, card.height);
    }
    y = rowHeight ? y + rowHeight + 54 : nextClearY;
  }
  return positions;
}

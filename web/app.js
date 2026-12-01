import { icon, hydrateIcons } from './icons.js';
import { anchorPoint, connectionArrow, moveConnectionEndpoints, nearestAnchor, routeConnection, spreadConnectionAnchors } from './routing.js';
import { renderMarkdown } from './markdown.js';
import { alignCanvasCards, canvasConnections, compactFolderPositions, currentCanvas, folderSeriesView, incrementalCanvasPositions, indexFolderConnections, placeConnectedFolders, projectTreeView, savedGroupBox } from './folders.js';
import { animateLayout, captureLayout } from './canvas-motion.js';
import { paintCanvasMap } from './canvas-map.js';
import { cameraTransform, canvasPresentation, cardPresentation } from './canvas-camera.js';
import { dragPreview } from './canvas-drag.js';
import { createCanvasFrames } from './canvas-frame.js';
import { createCardReveal, restoreCardScroll } from './card-reveal.js';
import { canvasContentUpdate, mergeCanvasUpdate, newestCanvasUpdate, protectsCard } from './project-sync.js';

const $ = selector => document.querySelector(selector);
const escape = value => String(value ?? '').replace(/[&<>"']/g, character => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[character]));
const clamp = (value, low, high) => Math.max(low, Math.min(high, value));
const number = (value, fallback = 0) => Number.isFinite(Number(value)) ? Number(value) : fallback;
const uid = prefix => `${prefix}-${crypto.randomUUID()}`;
const FRESHNESS_MS = 5 * 60 * 1000;
const motionPreference = matchMedia('(prefers-reduced-motion: reduce)');
const motionReduced = () => motionPreference.matches || Boolean(state.project?.settings?.reduce_motion);
const supportsCanvasMap = typeof Path2D === 'function' && Boolean($('#map-layer').getContext('2d'));
const types = {
  card: { label: 'Card', description: 'An idea, evidence, or a direction to explore', icon: 'note' },
  note: { label: 'Note', description: 'An idea, question, or direction', icon: 'note' },
  experiment: { label: 'Experiment', description: 'A test and everything learned from it', icon: 'experiment' },
  data: { label: 'Data', description: 'A dataset or source of information', icon: 'data' },
  reference: { label: 'Reference', description: 'A paper, link, or useful source', icon: 'reference' },
  file: { label: 'File or image', description: 'An attachment from your Mac', icon: 'file' },
  overview: { label: 'Overview', description: 'The larger question and current findings', icon: 'overview' },
};
const state = {
  project: null, projects: [], viewport: { x: 0, y: 0, zoom: 1 }, selected: null,
  selection: new Set(), drawer: null, recent: [], connecting: null, drag: null,
  dirty: false, busy: 0, insertPosition: null, toastTimer: null,
  drafts: new Map(), quickDrafts: new Map(), conflicts: new Set(), selectionGeneration: 0,
  connectionAnchor: null, resourceQuery: '', skills: null, skillPath: null, skillGeneration: 0, pendingForms: new Set(),
  fieldCatalog: [], localResources: null, attachmentTarget: null, graphIndex: null,
  routeCache: new Map(), pendingPointer: null,
  mountedEdges: [],
  canvasCoverage: null, canvasCoverageZoom: null, canvasOverview: false, viewportIdle: null,
  canvasLayerOrigin: { x: 0, y: 0 },
  viewportChangedAt: 0, viewportPaintedAt: 0,
  cameraBounds: null, saveCamera: false, overviewScroll: null, canvasMap: false,
  layoutMotion: null, canvasPlacements: new Map(),
  replays: new Map(), domMarkup: new WeakMap(), modalGeneration: 0,
  mediaFocus: null, savedFolderPositions: false, projectTree: null,
  contentPages: new Map(), visits: new Map(), showUnusedResources: false, canvasFocus: null, questionNodeId: null,
  inbox: null, inboxRequest: 0, inboxLoading: null, openQuestion: null,
  favicon: { count: 0, animated: false, timer: null },
  grid: { x: 0, y: 0, viewX: 0, viewY: 0, pitch: 22 },
  selectedEdge: null, hoveredEdge: null, edgeHoverTimer: null, edgeControls: new Map(), reconnecting: null, wheelGesture: null, drawerCloseTimer: null,
  tooltipPath: null, tooltipPoint: null, tooltipSize: null, tooltipTimer: null, layoutSave: null,
  attachmentHover: null, attachmentHoverTimer: null,
  cardPreparation: null,
};
let mutationQueue = Promise.resolve();
let viewportTimer;
let cardScrollTimer = null;
let lastCardScrollAt = 0;
const pendingCardScrolls = [];
let dragDepth = 0;
const canvasFrames = createCanvasFrames(['camera', 'settle', 'pointer', 'scroll', 'scroll-settle', 'layout', 'project', 'prepare', 'map'],
  callback => requestAnimationFrame(callback), id => cancelAnimationFrame(id));
const cardReveal = createCardReveal();
const CARD_REVEAL_LIMIT = 24;

function safeURL(value) {
  if (!value) return '';
  try {
    const url = new URL(value, location.origin);
    return ['http:', 'https:'].includes(url.protocol) ? url.href : '';
  } catch { return ''; }
}
function evidenceURL(value) {
  if (typeof value !== 'string' || !value.trim() || value.startsWith('#')) return null;
  try {
    const url = new URL(value, location.origin);
    return ['http:', 'https:', 'file:'].includes(url.protocol) ? url : null;
  } catch { return null; }
}
function isLocalEvidence(url) {
  return url.protocol === 'file:' || url.origin === location.origin
    || /^(localhost|.+\.(localhost|local)|\[::1\])$/.test(url.hostname)
    || /^(127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)[\d.]+$/.test(url.hostname);
}
function evidenceLink(nodeId, value, label, style = 'markdown-link') {
  const url = evidenceURL(value);
  if (!url) return '';
  const text = escape(label || value);
  if (isLocalEvidence(url)) {
    return `<button type="button" class="${style}" data-action="open-evidence" data-id="${escape(nodeId)}" data-url="${escape(value)}" data-label="${text}">${text}${icon('chevron-right')}</button>`;
  }
  return `<a class="${style}" href="${escape(url.href)}" target="_blank" rel="noopener noreferrer">${text}${icon('external')}</a>`;
}
function nodeMarkdown(node, text) {
  return renderMarkdown(text, { renderLink: (value, label, image) => {
    const url = evidenceURL(value);
    if (!url || !isLocalEvidence(url)) return null;
    if (image && url.origin === location.origin && /^\/(files|demo-assets)\//.test(url.pathname)) return null;
    return evidenceLink(node.id, value, label);
  } });
}
function ago(date) {
  if (!date) return 'No observation yet';
  const seconds = Math.max(0, Math.floor((Date.now() - new Date(date).getTime()) / 1000));
  if (!Number.isFinite(seconds)) return 'Unknown time';
  if (seconds < 15) return 'just now';
  if (seconds < 60) return `${seconds}s ago`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ago`;
  return `${Math.floor(seconds / 86400)}d ago`;
}
function bytes(value) {
  const size = number(value);
  if (size < 1024) return `${size} B`;
  if (size < 1048576) return `${(size / 1024).toFixed(1)} KB`;
  if (size >= 1099511627776) return `${(size / 1099511627776).toFixed(1)} TB`;
  if (size >= 1073741824) return `${(size / 1073741824).toFixed(1)} GB`;
  return `${(size / 1048576).toFixed(1)} MB`;
}
function canvasPlacementKey(projectId) { return `autoresearch:canvas-positions:${projectId}`; }
function loadCanvasPlacements(projectId) {
  try {
    const entries = new Map(JSON.parse(localStorage.getItem(canvasPlacementKey(projectId))));
    return new Map([...entries].filter(([key, position]) => typeof key === 'string' && position &&
      [position.x, position.y, position.savedX, position.savedY].every(Number.isFinite)));
  } catch { return new Map(); }
}
function clearCanvasPlacements() {
  state.canvasPlacements.clear();
  try { localStorage.removeItem(canvasPlacementKey(state.project.id)); } catch { /* Placement is still usable in memory. */ }
}
function rememberCanvasPlacements(placements, activeKeys) {
  const stored = state.canvasPlacements;
  let changed = false;
  for (const key of stored.keys()) if (!activeKeys.has(key)) changed = stored.delete(key) || changed;
  for (const [key, position] of placements) {
    const last = stored.get(key);
    if (last?.x === position.x && last.y === position.y && last.savedX === position.savedX && last.savedY === position.savedY
      && (last.stamp || 0) === (position.stamp || 0)) continue;
    stored.set(key, position);
    changed = true;
  }
  if (changed) {
    try { localStorage.setItem(canvasPlacementKey(state.project.id), JSON.stringify([...stored])); }
    catch { /* Placement is still usable in memory. */ }
  }
}
function graphIndex() {
  if (state.graphIndex?.project === state.project) return state.graphIndex;
  const nodes = state.project?.nodes || [];
  const nodesById = new Map(nodes.map(node => [node.id, node]));
  const groups = (state.project?.groups || []).filter(group => !group.archived);
  const groupIds = new Set(groups.map(group => group.id));
  const edges = (state.project?.edges || []).filter(edge => !edge.archived && !edge.deleted);
  const collapsed = new Set(groups.filter(group => group.collapsed).map(group => group.id));
  const active = nodes.filter(node => !node.archived && !node.deleted);
  const counts = new Map();
  for (const node of active) counts.set(node.group_id, (counts.get(node.group_id) || 0) + 1);
  const tree = projectTreeView(active);
  const { byFolder } = indexFolderConnections(active, groups, edges);
  const pinned = new Set([...(state.project?.owner_positioned_groups || []), ...groups.filter(group => group.owner_positioned).map(group => group.id)]);
  const folderView = state.savedFolderPositions ? { entries: groups, series: new Map(), byMember: new Map() } : folderSeriesView(groups, counts, pinned);
  const compact = !state.savedFolderPositions && (folderView.series.size > 0 || groups.length >= 6);
  // Old, emptied groups can retain the dimensions of an entire experiment lane.
  // Give these unpositioned folders a closed tile until explicitly opened.
  const emptyTiles = new Set();
  if (compact) folderView.entries = folderView.entries.map(group => {
    if (group.collapsed || pinned.has(group.id) || counts.has(group.id) || (number(group.height) <= 800 && number(group.width) <= 1200)) return group;
    emptyTiles.add(group.id);
    return { ...group, collapsed: true };
  });
  const protectedCards = new Set((state.project?.questions || []).filter(question =>
    question.node_id && !question.answer && acceptsQuestions(question)).map(question => question.node_id));
  for (const event of state.project?.events || []) {
    if (protectsCard(event)) {
      for (const id of event.payload?.node_ids || []) protectedCards.add(id);
    }
  }
  const current = currentCanvas(active, edges, folderView, protectedCards, state.savedFolderPositions);
  const canvasFolderIds = new Set(current.folders.map(group => group.id));
  const canvasNodes = current.nodes.filter(node => !node.group_id || canvasFolderIds.has(folderView.byMember.get(node.group_id)?.id || node.group_id)
    || !groupIds.has(node.group_id));
  const visible = canvasNodes.filter(node => !collapsed.has(node.group_id) && !tree.aliases.has(node.id));
  const connections = canvasConnections(canvasNodes, groups, edges, folderView, tree.aliases);
  const visibleEdges = connections.edges.filter(edge => !edge.links);
  const pinnedCards = new Set(state.project?.owner_positioned_nodes || []);
  const aligned = new Map(), folderPositions = new Map();
  if (state.project && !state.savedFolderPositions && !isScopedCanvas()) {
    const boxes = visible.map(node => ({ id: node.id, role: node.role, isTree: tree.primary?.id === node.id, groupId: node.group_id,
      movable: !node.group_id && !node.owner_positioned && !pinnedCards.has(node.id),
      stamp: node.dashboard_position || 0,
      x: number(node.x), y: number(node.y), ...dimensions(node) }));
    const cards = boxes.filter(box => box.movable).map(box => ({ ...box, key: `card:${box.id}`, autoPlace: compact }));
    const folders = current.folders.map(group => ({ ...savedGroupBox(group),
      id: connections.folderEndpoints.get(group.id) || Symbol(group.id), groupId: group.id,
      key: `folder:${group.id}`, movable: group.collapsed && !pinned.has(group.id), autoPlace: true }));
    const obstacles = boxes.filter(box => !box.movable).concat(folders.filter(box => !box.movable));
    const items = cards.concat(folders.filter(box => box.movable));
    let placements;
    if (state.canvasPlacements.size) {
      placements = incrementalCanvasPositions(items, obstacles, connections.edges, state.canvasPlacements);
      for (const box of items) {
        const { x, y } = placements.get(box.key);
        if (x !== box.x || y !== box.y) (box.groupId ? folderPositions : aligned).set(box.groupId || box.id, { x, y });
      }
    } else {
      // Arrange a compact view once. Subsequent updates only place new items.
      if (compact && visible.length >= 12) {
        for (const [id, position] of alignCanvasCards(cards, visibleEdges, obstacles)) aligned.set(id, position);
      }
      const displayed = boxes.map(box => ({ ...box, ...aligned.get(box.id) }));
      const fallback = compactFolderPositions(current.folders, displayed.filter(box => !box.groupId), displayed, pinned,
        folderView.series.size > 0 || emptyTiles.size > 0);
      for (const [id, position] of placeConnectedFolders(current.folders, displayed, connections.edges, connections.folderEndpoints, pinned, fallback)) {
        folderPositions.set(id, position);
      }
      placements = new Map(items.map(box => {
        const { x, y } = (box.groupId ? folderPositions.get(box.groupId) : aligned.get(box.id)) || box;
        return [box.key, { x, y, savedX: box.x, savedY: box.y, stamp: box.stamp || 0 }];
      }));
    }
    const activeKeys = new Set(active.map(node => `card:${node.id}`));
    for (const group of [...groups, ...folderView.series.values()]) activeKeys.add(`folder:${group.id}`);
    rememberCanvasPlacements(placements, activeKeys);
  }
  const questions = (state.project?.questions || []).filter(question => {
    if (question.trigger === 'comprehension' || !acceptsQuestions(question)) return false;
    return !question.node_id || (isScopedCanvas() && !nodesById.has(question.node_id)) || acceptsQuestions(nodesById.get(question.node_id));
  });
  const pendingByCard = new Map();
  for (const question of questions) {
    if (!question.node_id || question.answer || question.status === 'answered') continue;
    if (!pendingByCard.has(question.node_id)) pendingByCard.set(question.node_id, []);
    pendingByCard.get(question.node_id).push(question);
  }
  const answerEvents = new Map();
  for (const event of state.project?.events || []) {
    if (event.kind === 'question.answer' && event.actor === 'user' && !answerEvents.has(event.entity_id)) answerEvents.set(event.entity_id, event);
  }
  state.graphIndex = {
    project: state.project, nodes: nodesById, questions, pendingByCard, answerEvents,
    resources: new Map((state.project?.resources || []).map(resource => [resource.id, resource])),
    groups: new Map(groups.map(group => [group.id, group])), counts, edges, visibleEdges, byFolder, folderPositions, folderView, emptyTiles, aligned, connections, tree, active, visible,
    canvasFolders: current.folders, canvasFolderIds, canvasNodeIds: new Set(canvasNodes.map(node => node.id)),
    incoming: new Set(edges.map(edge => edge.target)),
    events: new Map((state.project?.events || []).map(event => [event.id, event])),
  };
  return state.graphIndex;
}
function visibleNodes() { return graphIndex().visible; }
function activeNodes() { return graphIndex().active; }
function nodeById(id) { return graphIndex().nodes.get(id); }
function resourceById(id) { return graphIndex().resources.get(id); }
function titleText(node) {
  if (node?.project_tree || (node && Object.hasOwn(node, 'file_tree_host'))) return 'Project tree';
  return String(node?.title || 'Untitled').replace(/[\p{Extended_Pictographic}\uFE0F\u200D]/gu, '').replace(/^\s*#\d+\s*/, '').trim();
}
function nodeLabel(node) { return `${node?.number ? `#${node.number} ` : ''}${titleText(node)}`; }
function fieldVisible(kind) { return !kind || state.project?.settings?.field_visibility?.[kind] !== false; }
function isScopedCanvas() { return Boolean(state.project?._scope); }
function projectGraphPath(projectId, focus = state.canvasFocus, scoped = Boolean(focus), revision = null) {
  const base = `/api/projects/${encodeURIComponent(projectId)}`;
  if (!scoped) return `${base}/sync${revision === null ? '' : `?base=${revision}`}`;
  return focus ? `${base}/canvas?${new URLSearchParams({ focus })}` : `${base}/canvas`;
}
function canvasPreview(node) {
  if (!isScopedCanvas()) return '';
  const counts = node._preview_counts || {};
  const shown = { rows: node.table?.rows?.length || 0, body: node.body?.length || 0 };
  for (const key of ['fields', 'metrics', 'attachments', 'comments', 'links', 'paths']) shown[key] = node[key]?.length || 0;
  const omitted = Object.entries(counts).filter(([key, total]) => total > (shown[key] || 0)).map(([key, total]) => key === 'body' ? 'Text excerpt' : `${shown[key] || 0} of ${total} ${key}`);
  const url = `/api/projects/${encodeURIComponent(state.project.id)}/nodes/${encodeURIComponent(node.id)}`;
  return `<div class="canvas-preview" data-part="canvas-preview"><span>${escape(omitted.length ? `Preview · ${omitted.join(' · ')}` : 'Focused preview')}</span><a href="${escape(url)}" download>Download full card record ${icon('download')}</a></div>`;
}
function loadVisits(projectId) {
  state.visits = new Map();
  try {
    const prefix = `autoresearch:visit:${projectId}:`;
    for (let index = 0; index < localStorage.length; index++) {
      const key = localStorage.key(index);
      if (key?.startsWith(prefix)) state.visits.set(key.slice(prefix.length), localStorage.getItem(key));
    }
  }
  catch { state.visits = new Map(); }
  for (const node of state.project?.id === projectId ? state.project.nodes || [] : []) {
    const visited = latestVisit(node.last_visited_at, state.visits.get(node.id));
    if (visited) state.visits.set(node.id, visited);
  }
  state.recent = [...state.visits].sort((a, b) => String(b[1]).localeCompare(String(a[1]))).map(([id]) => id).slice(0, 12);
}
function latestVisit(...values) {
  return values.filter(value => Number.isFinite(Date.parse(value))).sort((a, b) => Date.parse(b) - Date.parse(a))[0];
}
async function visitNode(id) {
  const projectId = state.project?.id;
  if (!projectId) return;
  state.visits.set(id, new Date().toISOString());
  state.recent = [id, ...state.recent.filter(value => value !== id)].slice(0, 12);
  const key = `autoresearch:visit:${projectId}:${id}`;
  try { localStorage.setItem(key, state.visits.get(id)); }
  catch { /* Visit hints remain available for this browser session. */ }
  try {
    const receipt = await request(`/api/projects/${encodeURIComponent(projectId)}/visits`, { method: 'POST', body: JSON.stringify({ node_id: id }) });
    try {
      const stored = latestVisit(localStorage.getItem(key), receipt.last_visited_at);
      if (stored) localStorage.setItem(key, stored);
    } catch { /* The server retains the visit when browser storage is unavailable. */ }
    if (state.project?.id !== projectId) return;
    state.visits.set(id, latestVisit(state.visits.get(id), receipt.last_visited_at));
    const node = nodeById(id);
    if (node) node.last_visited_at = latestVisit(node.last_visited_at, receipt.last_visited_at);
  } catch { /* Keep the local visit hint if the server is temporarily unavailable. */ }
}
function nodeTimestamps(node) {
  return [['Created', node.created_at], ['Updated', node.updated_at], ['Last visited', latestVisit(node.last_visited_at, state.visits.get(node.id))]];
}
function timestampDetails(node) {
  return `<dl class="node-timestamps">${nodeTimestamps(node).map(([label, value]) => `<div><dt>${label}</dt><dd>${value ? `<time datetime="${escape(value)}">${escape(new Date(value).toLocaleString())}</time>` : 'Not recorded'}</dd></div>`).join('')}</dl>`;
}
function latestActivityNode(project) {
  const recorded = project.latest_research_activity?.node_id;
  const active = (project.nodes || []).filter(node => !node.archived && !node.deleted);
  if (recorded && (project._scope || active.some(node => node.id === recorded))) return recorded;
  let latest = null, latestTime = 0;
  for (const node of active) {
    if (node.id === project.explanation_memory_id || 'file_tree_host' in node) continue;
    const time = Math.max(Date.parse(node.observed_at) || 0, Date.parse(node.updated_at) || 0, Date.parse(node.created_at) || 0);
    if (time > latestTime) { latest = node.id; latestTime = time; }
  }
  return latest;
}
function acceptsQuestions(record) {
  return record && !record.archived && !record.deleted && !record.stale && !record.superseded_by
    && !['closed', 'archived', 'stale', 'superseded'].includes(record.status);
}
function relevantQuestions() { return graphIndex().questions; }
function nodeBox(node) {
  const saved = { id: node.id, x: number(node.x), y: number(node.y), ...dimensions(node) };
  const drag = state.drag || state.layoutSave;
  return { ...saved, ...graphIndex().aligned.get(node.id), ...drag?.preview?.cards.get(node.id) };
}
async function loadProjectTree() {
  const id = state.project?.id;
  if (!id || !graphIndex().tree.primary || (state.projectTree?.id === id && Date.now() - state.projectTree.at < 60000)) return;
  const previous = state.projectTree?.id === id ? state.projectTree : null;
  const loading = { id, at: Date.now(), text: previous?.text ?? null, structure: previous?.structure ?? null };
  state.projectTree = loading;
  try {
    const result = await request(`/api/projects/${encodeURIComponent(id)}/file-tree`, { signal: AbortSignal.timeout(8000) });
    if (state.projectTree !== loading || state.project?.id !== id) return;
    loading.text = result.tree || '';
    loading.structure = result.structure || null;
  } catch {
    if (state.projectTree !== loading || state.project?.id !== id) return;
    loading.text ??= '';
  }
  loading.pendingPaint = true;
  canvasFrames.schedule('project', () => settleCanvasChanges());
}
function paintProjectTree() {
  const tree = state.projectTree;
  if (!tree?.pendingPaint || tree.id !== state.project?.id || document.hidden || canvasBusy()) return;
  tree.pendingPaint = false;
  const markup = projectTreeContents();
  for (const element of document.querySelectorAll('[data-part="project-tree"]')) {
    if (element.innerHTML !== markup) patchContents(element, markup);
  }
}
function projectTreeHTML() {
  return `<div data-part="project-tree">${projectTreeContents()}</div>`;
}
function projectTreeContents() {
  const tree = state.projectTree?.id === state.project?.id ? state.projectTree : null;
  if (tree?.structure) {
    const row = item => {
      if (item.kind === 'more') return '<span class="tree-note">More entries…</span>';
      if (item.kind === 'unavailable') return '<span class="tree-note">Folder unavailable</span>';
      const glyph = {folder: 'folder', recorded: 'folder', link: 'external', file: 'file'}[item.kind] || 'file';
      return `<span class="tree-row ${glyph === 'folder' ? 'tree-folder' : ''}">${icon(glyph)}<span>${escape(item.name)}</span></span>`;
    };
    const branches = entries => entries?.length
      ? `<ul class="tree-branch" role="list">${entries.map(item => `<li>${row(item)}${branches(item.children)}</li>`).join('')}</ul>` : '';
    return `<div class="project-tree" aria-label="Project folders and files">${row(tree.structure)}${branches(tree.structure.children)}</div>`;
  }
  const text = tree?.text ?? null;
  return text ? `<pre class="project-tree-text" aria-label="Project folders and files">${escape(text)}</pre>`
    : `<p class="project-tree-empty">${text === null ? 'Reading project folders…' : 'No project paths recorded.'}</p>`;
}
function groupBox(group) {
  const index = graphIndex();
  const compact = index.emptyTiles?.has(group.id);
  const box = savedGroupBox(compact ? { ...group, collapsed: true } : group);
  const drag = state.drag || state.layoutSave;
  const position = !compact && !group.collapsed ? undefined : index.folderPositions.get(group.id);
  return { ...box, ...position, ...(drag?.id === group.id ? drag.preview?.folder : null) };
}
function viewportBounds(margin = 180) {
  const { x, y, zoom } = state.viewport;
  return expandBounds({ x: -x / zoom, y: -y / zoom, width: $('#canvas').clientWidth / zoom, height: $('#canvas').clientHeight / zoom }, margin / zoom);
}
function expandBounds(bounds, margin) {
  return { x: bounds.x - margin, y: bounds.y - margin, width: bounds.width + 2 * margin, height: bounds.height + 2 * margin };
}
function intersects(first, second) {
  return first.x <= second.x + second.width && first.x + first.width >= second.x && first.y <= second.y + second.height && first.y + first.height >= second.y;
}
function canvasItems(bounds = state.canvasCoverage || viewportBounds()) {
  const focused = document.activeElement?.closest('.node')?.dataset.nodeId;
  const nodes = visibleNodes().filter(node => node.id === focused || node.id === state.connecting || intersects(nodeBox(node), bounds));
  const groups = graphIndex().canvasFolders.filter(group => intersects(groupBox(group), bounds));
  return { nodes, groups };
}
function dimensions(node) {
  const defaults = node.size === 'compact' ? { width: 260, height: 165 } : node.size === 'large' ? { width: 380, height: 410 } : { width: 300, height: 280 };
  return { width: number(node.width, defaults.width), height: number(node.height, defaults.height) };
}
function worldBoxStyle({ x, y, width, height }) {
  return `--world-x:${x}px;--world-y:${y}px;width:${width}px;height:${height}px`;
}
function positionCanvasItem(element, { x, y }) {
  if (!element) return;
  element.style.setProperty('--world-x', `${x}px`);
  element.style.setProperty('--world-y', `${y}px`);
}
function toast(message, error = false) {
  const element = $('#toast');
  clearTimeout(state.toastTimer);
  element.textContent = message;
  element.classList.toggle('error', error);
  element.hidden = false;
  state.toastTimer = setTimeout(() => { element.hidden = true; }, error ? 6500 : 3500);
}
async function request(path, options = {}) {
  const response = await fetch(path, { ...options, headers: { ...(options.body && typeof options.body === 'string' ? { 'Content-Type': 'application/json' } : {}), ...options.headers } });
  const content = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(content.error || `Request failed (${response.status})`);
    error.status = response.status;
    throw error;
  }
  return content;
}
function canvasBusy() {
  return Boolean(state.drag || state.layoutSave || state.viewportIdle !== null || state.layoutMotion || cardScrollTimer !== null);
}
function acceptProject(result, options = {}) {
  const project = result.project || result;
  if (!project?.id || project.id !== state.project?.id || (project._scope?.focus || null) !== state.canvasFocus) return false;
  if (number(project.revision) < number(state.project.revision)) return false;
  if (document.hidden || canvasBusy()) {
    state.deferredProject = newestCanvasUpdate(state.deferredProject, project, options);
    return false;
  }
  const index = state.graphIndex?.project === state.project && state.graphIndex;
  const changes = index && !options.forceCanvas && !options.forceDrawer && canvasContentUpdate(state.project, project);
  const previous = state.project;
  state.project = project;
  if (changes) {
    refreshCanvasContent(index, previous, changes);
    return 'content';
  }
  renderAll(options);
  return 'scene';
}
function acceptDeferredProject(options = {}) {
  if (!state.deferredProject || canvasBusy()) return false;
  const pending = state.deferredProject;
  state.deferredProject = null;
  if (number(pending.project.revision) === number(state.project.revision) && !pending.options.forceDrawer) return false;
  return acceptProject(pending.project, { ...pending.options, ...options });
}
function settleCanvasChanges(options = {}) {
  if (document.hidden) return false;
  const painted = acceptDeferredProject(options);
  paintProjectTree();
  if (state.localUsagePendingPaint) renderLocalUsage();
  return painted;
}
function dispatch(action, data, options = {}) {
  const projectId = options.projectId || state.project.id;
  const scoped = isScopedCanvas() && projectId === state.project.id;
  const canvasFocus = state.canvasFocus;
  const generation = state.selectionGeneration;
  const currentView = () => state.project?.id === projectId && state.canvasFocus === canvasFocus && state.selectionGeneration === generation;
  const safeProjectEdit = action === 'project.update' && !Object.hasOwn(data, 'viewport');
  if (scoped && !safeProjectEdit && !['comment.add', 'question.answer', 'node.rate'].includes(action)) return Promise.reject(new Error('Use card feedback, comments or questions to guide work from this focused view.'));
  const perform = async () => {
    state.busy++;
    try {
      const body = { action, data, actor: 'user' };
      if (options.expectedRevision !== undefined) body.expected_revision = options.expectedRevision;
      const result = await request(`/api/projects/${encodeURIComponent(projectId)}/actions${scoped || options.receipt ? '?receipt=1' : ''}`, { method: 'POST', body: JSON.stringify(body) });
      if (scoped) {
        if (currentView()) await refreshProject(true);
        return result;
      }
      if (options.receipt || !currentView()) return result;
      if (options.render !== false) acceptProject(result, { forceDrawer: options.forceDrawer });
      else {
        const project = result.project || result;
        if (state.drag) {
          state.deferredProject = newestCanvasUpdate(state.deferredProject, project, {});
        } else if (number(project.revision) >= number(state.project.revision)) {
          state.project = project;
        }
      }
      return result;
    } catch (error) {
      toast(error.status === 409 ? 'This item changed while you were editing. Review the latest details and try again.' : error.message, true);
      if (error.status === 409 && currentView()) {
        captureDrawerDraft();
        if (data.id) state.conflicts.add(`${projectId}:${data.id}`);
        await refreshProject(true);
        if (state.drawer && !canvasBusy()) renderDrawer();
      }
      throw error;
    } finally { state.busy--; }
  };
  const operation = mutationQueue.then(perform);
  mutationQueue = operation.catch(() => {});
  return operation;
}
async function refreshProject(force = false) {
  if (!state.project || (!force && (document.hidden || canvasBusy() || state.busy || state.refreshPending || $('#modal').open))) return;
  const pending = { generation: state.selectionGeneration };
  state.refreshPending = pending;
  try {
    const previous = state.project;
    const projectId = previous.id;
    const revision = previous.revision;
    const focus = state.canvasFocus;
    if (!force) {
      const listing = await request('/api/projects', { signal: AbortSignal.timeout(8000) });
      if (pending.generation !== state.selectionGeneration || state.project !== previous ||
          state.project.revision !== revision || state.canvasFocus !== focus) return;
      state.projects = listing.projects || state.projects;
      if (state.projects.find(project => project.id === projectId)?.revision === state.project.revision) return;
    }
    const scoped = isScopedCanvas();
    const result = await request(projectGraphPath(projectId, focus, scoped, force ? null : revision), { signal: AbortSignal.timeout(8000) });
    if (pending.generation !== state.selectionGeneration || state.project?.id !== projectId || state.canvasFocus !== focus) return;
    if (!scoped && !result.project && (state.project !== previous || state.project.revision !== revision)) return;
    const project = scoped ? result : mergeCanvasUpdate(previous, result);
    if (!project) return;
    if (force || project.revision !== state.project.revision) acceptProject(project);
    else updateFreshness();
  } catch (error) {
    if (pending.generation !== state.selectionGeneration) return;
    if (force) toast(error.message, true);
    $('#last-update').textContent = 'Connection interrupted · retrying';
  } finally { if (state.refreshPending === pending) state.refreshPending = null; }
}
async function selectProject(id, focus = null) {
  const summary = state.projects.find(project => project.id === id);
  const nodeCount = number(summary?.summary?.node_count, number(summary?.node_count));
  const scoped = Boolean(focus) || nodeCount > 2000;
  const generation = ++state.selectionGeneration;
  const drag = state.drag;
  state.drag = null;
  state.layoutSave = null;
  if (drag) {
    clearDragAppearance(drag);
    if ($('#canvas').hasPointerCapture(drag.pointerId)) $('#canvas').releasePointerCapture(drag.pointerId);
  }
  state.deferredProject = null;
  cancelPointerFrame();
  cancelCardScroll();
  clearCanvasHover();
  stopLayoutMotion();
  clearCameraGesture();
  cardReveal.cancel();
  state.cardPreparation = null;
  canvasFrames.cancel('map');
  canvasFrames.cancel('project');
  state.cameraBounds = null;
  state.saveCamera = false;
  state.canvasCoverage = null;
  state.canvasCoverageZoom = null;
  state.canvasOverview = false;
  state.canvasMap = false;
  state.overviewScroll = null;
  clearTimeout(viewportTimer);
  closePopover();
  closeDrawer();
  state.selected = null;
  state.selection.clear();
  state.recent = [];
  state.connecting = null;
  state.reconnecting = null;
  state.selectedEdge = null;
  state.wheelGesture = null;
  state.questionNodeId = null;
  state.openQuestion = null;
  try {
    const result = await request(projectGraphPath(id, focus, scoped));
    if (generation !== state.selectionGeneration) return;
    // A workspace owns its cards and form controls, even when imported IDs match.
    for (const selector of ['#nodes-layer', '#groups-layer', '#edges', '#edge-arrows', '#edge-controls']) $(selector).replaceChildren();
    state.domMarkup = new WeakMap();
    state.graphIndex = null;
    state.hoveredEdge = null;
    clearTimeout(state.edgeHoverTimer);
    state.project = result.project || result;
    state.canvasPlacements = loadCanvasPlacements(id);
    if (state.inbox?.projectId !== id) state.inbox = null;
    try { state.savedFolderPositions = localStorage.getItem(`autoresearch:folder-positions:${id}`) === 'saved'; }
    catch { state.savedFolderPositions = false; }
    state.canvasFocus = state.project._scope?.focus || null;
    loadVisits(id);
    const url = new URL(location.href);
    url.searchParams.set('project', id);
    if (state.canvasFocus) url.searchParams.set('focus', state.canvasFocus); else url.searchParams.delete('focus');
    url.searchParams.delete('view');
    history.replaceState(null, '', url);
    document.title = `${state.project.name} · Autoresearch`;
    const saved = isScopedCanvas() ? null : state.project.viewport;
    const restoreViewport = saved?.saved && Math.abs(number(saved.width, $('#canvas').clientWidth) - $('#canvas').clientWidth) < 150 && Math.abs(number(saved.height, $('#canvas').clientHeight) - $('#canvas').clientHeight) < 150;
    if (restoreViewport) state.viewport = { x: number(saved.x), y: number(saved.y), zoom: clamp(number(saved.zoom, 1), .04, 2) };
    else state.viewport = fittedViewport();
    renderAll({ forceDrawer: true });
    if (restoreViewport && graphIndex().folderPositions.size && !canvasItems().nodes.length && !canvasItems().groups.length) {
      const bounds = viewportBounds(0);
      const index = graphIndex();
      const moved = [...index.groups.values()].filter(group => index.folderPositions.has(group.id) || index.folderView.byMember.has(group.id));
      const closest = moved.reduce((nearest, group) => {
        const box = savedGroupBox(group);
        const distance = Math.hypot(bounds.x + bounds.width / 2 - box.x, bounds.y + bounds.height / 2 - box.y);
        return !nearest || nearest.distance > distance ? { id: group.id, distance } : nearest;
      }, null);
      if (closest) centerGroup(closest.id);
    }
  } catch (error) { toast(error.message, true); }
}
function isFresh(observedAt) {
  if (!observedAt) return false;
  const age = Date.now() - new Date(observedAt).getTime();
  return Number.isFinite(age) && age >= -30000 && age < FRESHNESS_MS;
}
function roleOf(node) { return node.role || (node.type === 'card' ? '' : node.type) || 'card'; }
function replayState(node) {
  if (node?.replay?.kind !== 'recorded' || !node.replay.frames?.length) return null;
  const key = `${state.project.id}:${node.id}`;
  const sourceCursor = number(node.replay.cursor), sourcePlaying = node.replay.playing !== false;
  const current = state.replays.get(key);
  if (!current || current.sourceCursor !== sourceCursor || current.sourcePlaying !== sourcePlaying) {
    state.replays.set(key, { cursor: sourceCursor, playing: sourcePlaying, started: Date.now(), sourceCursor, sourcePlaying });
  }
  const playback = state.replays.get(key);
  const cursor = (playback.cursor + (playback.playing ? Math.floor((Date.now() - playback.started) / 2600) : 0)) % node.replay.frames.length;
  return { ...playback, cursor, frame: node.replay.frames[cursor] };
}
function freshState(node) {
  if (!node) return 'recorded';
  const replay = replayState(node);
  const status = replay?.playing ? replay.frame.phase : node.status;
  if (status === 'running' && (replay?.playing || isFresh(node.observed_at))) return 'running';
  if (['failed', 'error'].includes(status)) return 'error';
  if (['repairing', 'recovering'].includes(status)) return 'repairing';
  return 'recorded';
}
function localMediaURL(value) {
  const url = safeURL(value);
  return url && new URL(url).origin === location.origin ? url : '';
}
function updateFreshness(updateEdges = true, changedCards = null) {
  if (!state.project || document.hidden || canvasBusy()) return;
  const observed = state.project.last_agent_update;
  setText($('#last-update'), observed ? `Agent ${ago(observed)}` : 'Local');
  $('#last-update').title = observed ? `Last agent update ${new Date(observed).toLocaleString()}` : 'Project stored on this Mac';
  renderResources();
  let repaintMap = false;
  for (const element of $('#nodes-layer').children) {
    if (changedCards && !changedCards.has(element.dataset.nodeId)) continue;
    const node = nodeById(element.dataset.nodeId);
    if (!node) continue;
    const live = freshState(node);
    if (element.dataset.liveState !== live) {
      element.dataset.liveState = live;
      repaintMap = true;
    }
    element.classList.toggle('observation-stale', !isFresh(node.observed_at));
    element.classList.toggle('is-responding', node.agent_activity?.state === 'responding' && isFresh(node.agent_activity.observed_at));
    const responding = element.querySelector('.responding-label');
    if (responding) {
      const hidden = !(node.agent_activity?.state === 'responding' && isFresh(node.agent_activity.observed_at));
      if (responding.hidden !== hidden) responding.hidden = hidden;
    }
    const observation = element.querySelector('.observation-age');
    if (observation) setText(observation, node.observed_at ? `Observed ${ago(node.observed_at)}${isFresh(node.observed_at) ? '' : ' · last known'}` : 'Status recorded');
    for (const badge of element.querySelectorAll('.status-badge:not(.hold_requested):not([data-recorded-replay])')) {
      badge.classList.toggle('fresh', isFresh(node.observed_at));
      badge.classList.toggle('recorded', !isFresh(node.observed_at));
      badge.title = node.observed_at ? `Observed ${ago(node.observed_at)}` : 'Recorded status';
    }
  }
  if (state.drawer === 'resources' && $('#resource-list')) {
    patchContents($('#resource-list'), filteredResources().map(resource => resourceDetails(resource)).join('') || '<p class="empty-message">No matching resources.</p>');
    const resources = relevantResources(state.showUnusedResources);
    const fresh = resources.filter(resource => resource.connection === 'connected' && isFresh(resource.observed_at));
    const available = fresh.reduce((sum, resource) => sum + (numeric(resource.gpu?.free) ? resource.gpu.free : 0), 0);
    setText($('#resource-summary'), `${resources.length} resources · ${fresh.length} recently connected · ${available} GPUs available`);
  }
  if (state.drawer === 'detail') {
    const node = nodeById(state.selected);
    if (node) for (const badge of $('#drawer').querySelectorAll('.detail-status .status-badge:not(.hold_requested)')) {
      badge.classList.toggle('fresh', isFresh(node.observed_at));
      badge.classList.toggle('recorded', !isFresh(node.observed_at));
      badge.title = node.observed_at ? `Observed ${ago(node.observed_at)}` : 'Recorded status';
    }
  }
  for (const panel of $('#drawer').querySelectorAll('.resource-detail[data-observed-at]')) {
    const fresh = isFresh(panel.dataset.observedAt);
    const observation = panel.querySelector('.resource-observation');
    if (observation) {
      observation.textContent = `Observed ${ago(panel.dataset.observedAt)}${fresh ? '' : ' · last known values'}`;
      observation.classList.toggle('stale-observation', !fresh);
    }
    const dot = panel.querySelector('.live-dot');
    if (dot) {
      dot.classList.toggle('stale', panel.dataset.connection === 'connected' && !fresh);
      dot.classList.toggle('offline', panel.dataset.connection !== 'connected');
    }
  }
  if (updateEdges && !state.layoutMotion) {
    if (refreshEdgeActivity() || repaintMap) queueMapPaint();
  }
  renderLocalUsage();
}
function renderAll(options = {}) {
  if (!state.project) return;
  const project = state.project;
  $('#project-label').textContent = project.name;
  $('#canvas-scope').hidden = !isScopedCanvas();
  document.body.classList.toggle('scoped-canvas', isScopedCanvas());
  $('#canvas').setAttribute('aria-label', isScopedCanvas()
    ? 'Focused research graph. Drag empty space to pan. Select a card to read details and comment.'
    : 'Research graph. Drag empty space to pan. Right-click or double-click to contribute. Drag from any card edge to connect.');
  $('#export-button').href = `/api/projects/${encodeURIComponent(project.id)}/export`;
  $('#workspace-description').textContent = project.description || '';
  $('#workspace-description').title = project.description || '';
  $('#demo-badge').hidden = !project.demo;
  $('#demo-controls').hidden = !project.demo;
  const questionCount = relevantQuestions().filter(question => !question.answer && question.status !== 'answered').length;
  $('#question-count').textContent = questionCount;
  $('#question-count').hidden = questionCount === 0;
  document.body.classList.toggle('reduced-motion', Boolean(project.settings?.reduce_motion));
  syncFavicon(questionCount);
  renderGraph(options.layout);
  updateFreshness(false);
  loadProjectTree();
  const focusedEditor = $('#drawer').contains(document.activeElement) && ['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName);
  if (state.drawer && (options.forceDrawer || (!state.dirty && !focusedEditor))) renderDrawer();
}
function syncFavicon(count) {
  const current = state.favicon;
  const animated = count > 0 && !motionReduced();
  if (current.count === count && current.animated === animated) return;
  clearInterval(current.timer);
  const logo = '/favicon.svg';
  const counter = count ? `${logo}?unread=${count}&theme=logo` : logo;
  const favicon = $('#workspace-favicon');
  favicon.setAttribute('href', counter);
  current.count = count;
  current.animated = animated;
  current.timer = animated ? setInterval(() => {
    favicon.setAttribute('href', favicon.getAttribute('href') === counter ? logo : counter);
  }, 1400) : null;
}
motionPreference.addEventListener('change', () => {
  if (motionReduced()) {
    stopLayoutMotion();
    cardReveal.cancel();
    state.cardPreparation = null;
    canvasFrames.cancel('prepare');
  }
  syncFavicon(state.favicon.count);
});
function acceptInbox(projectId, data) {
  if (state.project?.id !== projectId) return;
  const previous = state.inbox;
  state.inbox = { ...data, projectId };
  if (state.drawer === 'inbox' && (previous?.unread_count !== data.unread_count || previous?.items[0]?.id !== data.items[0]?.id)) renderDrawer();
}
async function refreshInbox() {
  const projectId = state.project?.id;
  if (!projectId || state.drawer !== 'inbox' || document.hidden || state.inboxLoading?.projectId === projectId) return;
  const requestId = ++state.inboxRequest;
  const loading = { projectId };
  state.inboxLoading = loading;
  try {
    const result = await request(`/api/projects/${encodeURIComponent(projectId)}/inbox`, { signal: AbortSignal.timeout(8000) });
    if (requestId === state.inboxRequest) acceptInbox(projectId, result);
  } catch { /* Keep the last inbox results while the dashboard reconnects. */ }
  finally { if (state.inboxLoading === loading) state.inboxLoading = null; }
}
async function markInboxRead(eventId) {
  const projectId = state.project.id;
  const result = await request(`/api/projects/${encodeURIComponent(projectId)}/inbox`, { method: 'POST', body: JSON.stringify({ ids: [eventId] }) });
  if (state.project?.id !== projectId) return;
  state.inboxRequest++;
  acceptInbox(projectId, result);
}
function inboxContent() {
  const inbox = state.inbox;
  return `<h2 class="drawer-title">Inbox</h2>
    ${!inbox ? '<p class="empty-message">Checking messages…</p>' : inbox.items.length ? inbox.items.map(item => {
      const card = item.node_id && nodeById(item.node_id);
      const context = card ? nodeLabel(card) : item.question_id ? 'Project question' : 'Agent message';
      return `<article class="inbox-item"><div class="inbox-meta"><strong>${escape(context)}</strong><time datetime="${escape(item.created_at)}">${escape(ago(item.created_at))}</time></div>
        <p>${escape(item.text)}</p><div class="inbox-actions">
        ${item.question_id || item.node_id ? `<button class="button" data-action="open-inbox-item" data-id="${item.id}">${item.question_id ? 'Open question' : 'View card'} ${icon('arrow-up-right')}</button>` : ''}
        <button class="text-tool" data-action="mark-inbox-read" data-id="${item.id}">${icon('check')}Mark read</button></div></article>`;
    }).join('') : '<p class="empty-message">You’re caught up.</p>'}`;
}
async function loadOpenQuestion(questionId) {
  const projectId = state.project.id;
  const result = await request(`/api/projects/${encodeURIComponent(projectId)}/questions/${encodeURIComponent(questionId)}`);
  if (state.project?.id === projectId) state.openQuestion = result.question;
  return result.question;
}
function statusBadge(status = 'planned', held = false, observedAt = null, recordedReplay = false) {
  const label = status.replaceAll('_', ' ');
  const fresh = !recordedReplay && isFresh(observedAt);
  const title = recordedReplay ? `Recorded replay${observedAt ? ` · recorded ${new Date(observedAt).toLocaleString()}` : ''}` : observedAt ? `Observed ${ago(observedAt)}` : 'Recorded status';
  return `<span class="status-badge ${escape(status)} ${fresh ? 'fresh' : 'recorded'}" ${recordedReplay ? 'data-recorded-replay' : ''} title="${escape(title)}" >
    <span class="status-dot"></span>${escape(label)}
  </span>${held ? '<span class="status-badge hold_requested">Hold requested</span>' : ''}`;
}
function receipt(event) {
  if (!event) return '';
  const stage = event.acted_at ? 'acted' : event.read_at ? 'read' : 'sent';
  const label = { sent: 'Sent', read: 'Read', acted: 'Acted on' }[stage];
  const glyph = { sent: 'check', read: 'checks', acted: 'circle-check' }[stage];
  const title = event.acted_at ? `Acted on ${ago(event.acted_at)}` : event.read_at ? `Read by agent ${ago(event.read_at)}` : 'Sent and saved in the dashboard';
  return `<span class="footer-receipt" data-stage="${stage}" title="${escape(title)}">${icon(glyph)}<span>${label}</span></span>`;
}
function receiptEventFor(entityId) {
  const events = (state.project.events || []).filter(event => {
    if (event.actor !== 'user') return false;
    if (event.entity_id === entityId || event.payload?.node_ids?.includes(entityId)) return true;
    return event.kind === 'layout.update' && (event.payload?.data?.nodes || []).some(node => node.id === entityId);
  }).sort((a, b) => number(b.id) - number(a.id));
  return events.find(event => !event.read_at) || events.find(event => !event.acted_at) || events[0];
}
function numeric(value) { return typeof value === 'number' && Number.isFinite(value); }
function cardMetrics(metrics = []) {
  const resourceReading = /^(?:gpu|cpu|ram|system memory|host memory)(?:[ _-]+(?:usage|utilization|load|used|memory|memory usage|memory utilization))?(?:\s*(?:%|\(%\)))?$/i;
  return metrics.filter(metric => !resourceReading.test(String(metric.label || metric.name || '').trim()));
}
function metricHTML(metric, index = 0) {
  return `<div class="metric" data-key="metric-${index}">
    <div class="metric-label">${escape(metric.label || metric.name)}</div>
    <div class="metric-value">${escape(metric.value)}<span class="metric-unit">${escape(metric.unit || '')}</span></div>
  </div>`;
}
function contentPage(items, nodeId, section, size) {
  const key = `${state.project.id}:${nodeId}:${section}`;
  const pages = Math.max(1, Math.ceil(items.length / size));
  const page = clamp(number(state.contentPages.get(key)), 0, pages - 1);
  return { key, page, pages, total: items.length, first: page * size, items: items.slice(page * size, (page + 1) * size) };
}
function pageControls(page, nodeId, section) {
  if (page.pages <= 1) return '';
  return `<div class="content-pager" data-part="pager-${escape(section)}"><button type="button" data-action="content-page" data-id="${escape(nodeId)}" data-section="${escape(section)}" data-page="${page.page - 1}" ${page.page === 0 ? 'disabled' : ''} aria-label="Previous page">${icon('chevron-left')}</button><span>${page.first + 1}–${page.first + page.items.length} of ${page.total}</span><button type="button" data-action="content-page" data-id="${escape(nodeId)}" data-section="${escape(section)}" data-page="${page.page + 1}" ${page.page + 1 >= page.pages ? 'disabled' : ''} aria-label="Next page">${icon('chevron-right')}</button></div>`;
}
function tableHTML(node, includeHidden = false) {
  const table = node.table;
  if (!table?.columns?.length || !table.rows?.length || (!includeHidden && !fieldVisible('table'))) return '';
  const columns = table.columns;
  if (!columns.length) return '';
  const section = includeHidden ? 'table-detail' : 'table';
  const page = contentPage(table.rows, node.id, section, includeHidden ? 25 : 10);
  return `<div class="table-section" data-part="table-section"><div class="run-table-scroll" data-part="table" tabindex="0" aria-label="${escape(titleText(node))} run table"><table class="run-table">
    <thead><tr>${columns.map(column => `<th>${escape(column.label || column.key)}</th>`).join('')}</tr></thead>
    <tbody>${page.items.map(row => `<tr>${columns.map(column => {
      const value = row[column.key];
      const display = value !== null && typeof value === 'object' ? JSON.stringify(value) : value;
      if (column.kind === 'link' && evidenceURL(value)) return `<td>${evidenceLink(node.id, value, display)}</td>`;
      if (column.kind === 'image' && localMediaURL(value)) return `<td><button class="table-image" data-action="preview-image" data-id="${escape(node.id)}" data-url="${escape(localMediaURL(value))}" data-name="${escape(column.label || column.key)}"><img src="${escape(localMediaURL(value))}" alt="${escape(column.label || column.key)}" loading="lazy"></button></td>`;
      if (column.kind === 'markdown') return `<td class="markdown-body">${nodeMarkdown(node, String(display ?? ''))}</td>`;
      return `<td>${escape(display)}</td>`;
    }).join('')}</tr>`).join('')}</tbody>
  </table></div>${pageControls(page, node.id, section)}</div>`;
}
function attachmentImage(attachment) {
  return localMediaURL(attachment.preview_url || (attachment.mime?.startsWith('image/') ? attachment.url : ''));
}
function primaryImage(node, includeHidden = false) {
  const attachment = (node.attachments || []).find(file => file.id === node.primary_attachment_id)
    || (node.attachments || []).find(file => attachmentImage(file));
  const url = localMediaURL(node.preview_url || node.image_url || attachmentImage(attachment || {}));
  if (!url || (!includeHidden && !fieldVisible('image'))) return '';
  return `<button class="card-image-button" data-part="image" data-action="preview-image" data-id="${escape(node.id)}" data-url="${escape(url)}" data-name="${escape(attachment?.name || titleText(node))}">
    <img class="attachment-preview" src="${escape(url)}" alt="${escape(attachment?.name || titleText(node))}" loading="lazy">
  </button>`;
}
function attachmentStack(node) {
  const files = node.attachments || [];
  if (!files.length || !fieldVisible('attachments')) return '';
  const shown = files.slice(-5);
  const center = (shown.length - 1) / 2;
  const spread = Math.min(64, (dimensions(node).width - 105) / Math.max(1, shown.length - 1));
  return `<div class="attachment-stack" data-part="attachments" aria-label="${files.length} attachments" style="--sheet-spread:${spread}px"> 
    ${shown.map((file, index) => {
      const preview = attachmentImage(file);
      return `<div class="attachment-sheet" data-key="${escape(file.id)}" style="--sheet:${index};--sheet-count:${shown.length};--sheet-offset:${index - center};--sheet-distance:${center ? Math.abs(index - center) / center : 0}">
        <button class="attachment-sheet-open" data-action="view-attachment" data-id="${escape(node.id)}" data-file="${escape(file.id)}" title="Open ${escape(file.name)}">
          ${preview ? `<img src="${escape(preview)}" alt="${escape(file.name)}" loading="lazy">` : icon(file.mime === 'application/pdf' ? 'reference' : 'file')}
          <span>${escape(file.name)}</span>
        </button>
        <button class="attachment-remove icon-button" data-action="remove-attachment" data-id="${escape(node.id)}" data-file="${escape(file.id)}" title="Remove ${escape(file.name)}" aria-label="Remove ${escape(file.name)}">${icon('x')}</button>
      </div>`;
    }).join('')}
    <button class="attachment-count" data-action="view-attachments" data-id="${escape(node.id)}" title="View all attachments">${icon('file')}${files.length}</button>
  </div>`;
}
function progressHTML(progress) {
  if (!progress || !number(progress.total)) return '';
  const current = number(progress.current), total = number(progress.total);
  return `<div class="progress-track" data-part="progress">
    <div class="progress-label"><span>${escape(progress.label || 'Progress')}</span><span>${current.toLocaleString()} / ${total.toLocaleString()}</span></div>
    <div class="progress-bar" title="${Math.round(current / total * 100)}%"><span style="width:${clamp(current / total * 100, 0, 100)}%"></span></div>
  </div>`;
}
function nodeFields(node, hiddenOnly = false, storageOnly = null) {
  const fields = [...(node.fields || [])];
  if (node.paths) {
    const paths = Array.isArray(node.paths) ? node.paths : Object.entries(node.paths).map(([label, value]) => ({ label, value }));
    for (const path of paths) fields.push(typeof path === 'string' ? { label: 'Path', value: path, kind: 'storage' } : { label: path.label || path.name || 'Path', value: path.value || path.path, kind: 'storage' });
  }
  const shown = fields.filter(field => {
    const populated = field.value !== undefined && field.value !== null && field.value !== '';
    const storage = field.kind === 'storage' || /^(?:\/|[A-Za-z]:[\\/]|~\/)/.test(String(field.value));
    const visible = fieldVisible(field.kind || (storage || /path|storage|location/i.test(field.label) ? 'storage' : ''));
    return populated && (storageOnly === null || storageOnly === storage) && (hiddenOnly ? !visible : visible) && !/^checks?$/i.test(field.kind || field.label || '');
  });
  const section = `fields-${hiddenOnly ? 'hidden' : storageOnly === true ? 'storage' : storageOnly === false ? 'general' : 'all'}`;
  const page = contentPage(shown, node.id, section, hiddenOnly ? 10 : 6);
  return page.items.map(field => {
    const value = String(field.value);
    const path = field.kind === 'storage' || /^(?:\/|[A-Za-z]:[\\/]|~\/)/.test(value);
    const link = /^(https?:\/\/|file:\/)/.test(value) && evidenceURL(value);
    return `<div class="node-field ${path ? 'path-field' : ''}">
      <span>${escape(field.label)}</span>
      ${path ? `<button class="path-reveal" data-action="show-path" data-id="${escape(node.id)}" data-value="${escape(value)}" data-label="${escape(field.label)}" title="${escape(value)}" aria-label="Reveal ${escape(field.label)}"><span class="path-track"><span>${escape(value)}</span><span aria-hidden="true">${escape(value)}</span></span></button>` : link ? evidenceLink(node.id, value, value) : `<strong title="${escape(value)}">${escape(value)}</strong>`}
      ${path ? `<button class="icon-button" data-action="copy-path" data-value="${escape(value)}" title="Copy path" aria-label="Copy ${escape(field.label)}">${icon('copy')}</button>` : ''}
    </div>`;
  }).join('') + pageControls(page, node.id, section);
}
function pathMeasurement(button) {
  const text = button.querySelector('.path-track > span');
  const available = button.clientWidth;
  if (!text || !available) return 0;
  return text.offsetWidth > available - 6 ? text.offsetWidth + 24 : 0;
}
const pendingPathMeasurements = new Set();
let pathFrame = null;
function queuePathMeasurement(button) {
  pendingPathMeasurements.add(button);
  if (pathFrame !== null) return;
  pathFrame = requestAnimationFrame(() => {
    pathFrame = null;
    const measurements = [...pendingPathMeasurements].filter(item => item.isConnected).map(item => [item, pathMeasurement(item)]);
    pendingPathMeasurements.clear();
    for (const [item, distance] of measurements) {
      item.toggleAttribute('data-roll', Boolean(distance));
      if (!distance || item.style.getPropertyValue('--path-travel') === `${distance}px`) continue;
      item.style.setProperty('--path-travel', `${distance}px`);
      item.style.setProperty('--path-duration', `${2 + distance / 44}s`);
    }
  });
}
const pathObserver = new ResizeObserver(entries => entries.forEach(entry => queuePathMeasurement(entry.target)));
const observedPaths = new Map();
function measurePaths(root) {
  for (const button of observedPaths.keys()) {
    if (!button.isConnected) { pathObserver.unobserve(button); observedPaths.delete(button); }
  }
  for (const button of root.querySelectorAll('.path-reveal')) {
    if (!observedPaths.has(button)) pathObserver.observe(button);
    if (observedPaths.get(button) === button.dataset.value) continue;
    observedPaths.set(button, button.dataset.value);
    queuePathMeasurement(button);
  }
}
function nodeLinks(node, includeHidden = false) {
  if (!includeHidden && !fieldVisible('links')) return '';
  const links = [...(node.links || [])];
  if (node.url) links.unshift({ label: 'Source', url: node.url });
  return links.map(link => {
    const url = evidenceURL(link.url);
    if (!url) return '';
    const section = new URLSearchParams(url.hash.slice(1));
    const storage = url.origin === location.origin && url.pathname === '/briefing.html'
      && url.searchParams.get('project') === state.project.id && section.get('section') === 'files';
    if (storage) {
      const mode = section.get('directory') === '1' ? 'directory' : 'recorded';
      return `<button class="content-link" data-action="browse-storage" data-mode="${mode}" data-host="${escape(section.get('host'))}">${icon('folder')}${escape(link.label)}${icon('chevron-right')}</button>`;
    }
    return evidenceLink(node.id, link.url, link.label, 'content-link');
  }).join('');
}
function questionChoices(question) {
  const pending = state.pendingForms.has(`${state.project.id}:question:${question.id}`);
  const options = (question.options || []).map(option => typeof option === 'object' ? option.label : option).filter(Boolean);
  if (!options.length) options.push('Yes', 'No');
  if (!options.some(label => /^(not sure|unsure)$/i.test(label))) options.push('Not sure');
  return options.map(label => {
    return `<button type="button" data-action="answer-question" data-id="${escape(question.id)}" data-answer="${escape(label)}" data-revision="${number(question.revision, 1)}" ${pending ? 'disabled' : ''}>${escape(label)}</button>`;
  }).join('');
}
function nodeQuestionPrompt(node) {
  const questions = graphIndex().pendingByCard.get(node.id);
  if (!questions?.length) return '';
  const question = questions[0];
  return `<section class="card-question" data-part="question" aria-label="Open question">
    <p>${escape(question.prompt)}</p>
    <div class="question-options">${questionChoices(question)}
      <button class="question-reply" type="button" data-action="node-questions" data-id="${escape(node.id)}">${questions.length > 1 ? `View ${questions.length} questions` : 'Reply'} ${icon('arrow-up-right')}</button>
    </div>
  </section>`;
}
function cardFeedback(node) {
  const rating = node.rating;
  const summary = rating ? (rating.value === 'like' ? 'Liked this edition' : 'Requested an improvement') : 'Rate this edition';
  return `<div class="card-feedback" data-part="feedback" aria-label="${summary}" role="group">
    ${rating ? receipt(graphIndex().events.get(rating.event_id) || rating) : ''}
    ${[['like', 'thumb-up', 'Like'], ['dislike', 'thumb-down', 'Dislike']].map(([value, glyph, label]) =>
      `<button type="button" class="rating-button" data-action="rate-node" data-id="${escape(node.id)}" data-value="${value}" data-revision="${number(node.revision, 1)}" aria-label="${label} ${escape(titleText(node))}" aria-pressed="${rating?.value === value}" title="${rating ? escape(summary) : `${label} this edition`}" ${rating ? 'disabled' : ''}>${icon(glyph)}</button>`).join('')}
  </div>`;
}
function cardConversation(node) {
  if (!fieldVisible('discussion')) return `<div class="node-conversation" data-part="conversation">${cardFeedback(node)}</div>`;
  const comments = [...(node.comments || [])].sort((a, b) => new Date(a.created_at || 0) - new Date(b.created_at || 0)).slice(-2);
  const storedDraft = state.quickDrafts.get(`${state.project.id}:${node.id}`);
  const draft = typeof storedDraft === 'string' ? { text: storedDraft, questionId: null } : storedDraft;
  const question = draft?.questionId ? state.project.questions.find(item => item.id === draft.questionId) : null;
  const responding = node.agent_activity?.state === 'responding' && isFresh(node.agent_activity.observed_at);
  return `<div class="node-conversation" data-part="conversation">
    <div class="conversation-previews">${comments.map(comment => {
      const author = (comment.author || comment.actor) === 'agent' ? 'agent' : 'user';
      const event = graphIndex().events.get(comment.event_id) || comment;
      return `<button class="conversation-preview ${author}" data-key="${escape(comment.id || comment.created_at)}" data-action="focus-node" data-id="${escape(node.id)}" ${author === 'agent' && comment.event_id && !comment.question_id && !event.read_at ? `data-inbox-event="${number(comment.event_id)}"` : ''} title="${escape(comment.body)}"><span class="sr-only">${author === 'user' ? 'Your' : 'Agent'} message </span><span class="preview-text">${escape(comment.body)}</span>${author === 'user' ? receipt(event) : ''}</button>`;
    }).join('')}</div>
    <div class="responding-label" data-part="responding" ${responding ? '' : 'hidden'}><span class="responding-dots"><i></i><i></i><i></i></span>Responding</div>
    <form class="node-reply" data-part="reply" data-form="quick-comment" data-id="${escape(node.id)}" data-project="${escape(state.project.id)}" ${question ? `data-question-id="${escape(question.id)}" data-question-revision="${number(draft?.questionRevision, number(question.revision, 1))}"` : ''}>
      <input name="body" aria-label="Comment on ${escape(titleText(node))}" placeholder="${question ? 'Your answer…' : 'Comment…'}" value="${escape(draft?.text || '')}" maxlength="4000" autocomplete="off" required>
      <button type="submit" class="icon-button" ${state.pendingForms.has(`${state.project.id}:${question ? `question:${question.id}` : `comment:${node.id}`}`) ? 'disabled' : ''} title="Send" aria-label="Send comment">${icon('arrow-up-right')}</button>
      ${cardFeedback(node)}
    </form>
  </div>`;
}
function groupCard(group) {
  const count = graphIndex().counts.get(group.id) || 0;
  const boxStyle = worldBoxStyle(groupBox(group));
  if (group.seriesChildren) {
    const id = escape(group.id), title = escape(group.title);
    return `<div class="graph-group collapsed folder-series" data-group-id="${id}" title="${title}" data-color="${escape(group.color || 'sage')}"
      style="${boxStyle}">
      <button class="series-open" data-action="peek-series" data-id="${id}" aria-label="Browse ${title}">
        <span class="series-title">${icon('layers')}<strong>${title}</strong>${icon('chevron-right')}</span>
        <span class="series-count">${group.seriesChildren.length} folders · ${group.cardCount} cards</span>
      </button>
    </div>`;
  }
  const connections = graphIndex().byFolder.get(group.id);
  const incoming = connections?.inputs.size || 0, outgoing = connections?.outputs.size || 0;
  const actionLabel = group.collapsed ? 'Expand' : 'Collapse';
  const id = escape(group.id), title = escape(group.title);
  const titleMarkup = `${icon('folder')}<span class="group-title" title="${title}">${title}</span>`;
  const browse = `data-action="peek-group" data-id="${id}" aria-label="Browse ${title}"`;
  const controls = `<div class="group-controls">
    ${group.collapsed ? '' : `<button class="icon-button" ${browse} title="Browse cards in this folder">${icon('maximize')}</button>`}
    <button class="icon-button" data-action="edit-group" data-id="${id}" title="Edit group" aria-label="Edit ${title}">${icon('edit')}</button>
    <button class="icon-button" data-action="toggle-group" data-id="${id}" title="${actionLabel} group" aria-label="${actionLabel} ${title}">
      ${icon(group.collapsed ? 'chevron-right' : 'chevron-down')}
    </button>
  </div>`;
  const summary = `${count} ${count === 1 ? 'card' : 'cards'}${incoming || outgoing ? ` · ${incoming} in / ${outgoing} out` : ''}`;
  return `<div class="graph-group ${group.collapsed ? 'collapsed' : ''}" data-group-id="${id}" title="${title}" data-color="${escape(group.color || 'sage')}"
      style="${boxStyle}">
    ${group.collapsed ? `<div class="group-header"><button class="group-open" ${browse}>${titleMarkup}</button></div>
      <div class="group-footer"><span>${summary}</span>${controls}</div>` : `<div class="group-header">${titleMarkup}${controls}</div>
      ${['n', 'e', 's', 'w', 'ne', 'nw', 'se', 'sw'].map(side => `<div class="group-resize group-resize-${side}" data-resize="${side}" data-key="resize-${side}" role="separator" aria-label="Resize ${title} from ${side}"></div>`).join('')}`}
  </div>`;
}
function primaryPresentation(node, metrics = node.metrics || []) {
  if (node.presentation) return node.presentation;
  if (metrics.length) return 'metrics';
  if (node.table?.rows?.length) return 'table';
  if (node.preview_url || node.image_url) return 'image';
  return 'summary';
}
function nodeCard(node, mode = cardPresentation({ overview: state.canvasOverview })) {
  const size = nodeBox(node);
  const isTree = graphIndex().tree.primary?.id === node.id;
  const replay = replayState(node);
  const displayStatus = replay?.playing ? replay.frame.phase : node.status;
  const role = roleOf(node);
  const roleClass = /^[a-z][a-z0-9-]*$/.test(role) ? role : 'card';
  const root = !graphIndex().incoming.has(node.id);
  const palette = ['#b38a6c', '#8a9a80', '#8398a4', '#ae9a62', '#a28b9b'];
  const hash = [...node.id].reduce((sum, character) => (Math.imul(sum, 31) + character.charCodeAt(0)) >>> 0, 0);
  const classes = ['node', `role-${roleClass}`, root && 'root-card', mode === 'overview' && 'node-overview', node.paused && 'is-paused', node.agent_activity?.state === 'responding' && isFresh(node.agent_activity.observed_at) && 'is-responding', `size-${node.size || 'medium'}`, state.selection.has(node.id) && 'selected'].filter(Boolean).map(escape).join(' ');
  const shell = (controls, content, extras = '', presentation = '') => `<article class="${classes}" data-node-id="${escape(node.id)}" data-live-state="${freshState(node)}"${presentation ? ` data-presentation="${escape(presentation)}"` : ''} tabindex="0"
      aria-label="${escape(nodeLabel(node))}" style="--root-accent:${palette[hash % palette.length]};--card-height:${size.height}px;${worldBoxStyle(size)}">
    <div class="node-header" data-part="header">
      <span class="node-number" data-part="number">#${escape(node.number || '—')}</span>
      <h2 class="node-title" data-part="title">${escape(titleText(node))}</h2>
      <div class="node-controls" data-part="controls">${controls}</div>
    </div>
    <div class="card-content" data-part="content">${content}</div>
    ${extras}
  </article>`;
  if (mode === 'overview') {
    const summary = isTree ? 'Top-level files and folders' : node.change_summary;
    const questions = graphIndex().pendingByCard.get(node.id)?.length || 0;
    const status = displayStatus && fieldVisible('status') ? `<span class="overview-status" ${replay?.playing ? 'title="Recorded replay"' : ''}>${escape(displayStatus.replaceAll('_', ' '))}</span>` : '';
    const prompt = questions ? `<button class="overview-question" data-action="node-questions" data-id="${escape(node.id)}" aria-label="${questions} open ${questions === 1 ? 'question' : 'questions'} on ${escape(titleText(node))}">?</button>` : '';
    const content = `<div class="overview-content">
      ${status || prompt ? `<div class="overview-meta">${status}${prompt}</div>` : ''}
      ${summary && fieldVisible('summary') ? `<p class="overview-summary" data-part="overview-summary">${escape(summary)}</p>` : ''}
    </div>`;
    return shell('', content);
  }
  const metrics = cardMetrics(replay?.frame.metrics || node.metrics || []);
  const fields = nodeFields(node, false, false);
  const storage = nodeFields(node, false, true);
  const resource = resourceById(node.host_id);
  const execution = fieldVisible('execution') && resource && !(resourceIdentifier(resource) === 'This computer' && /this (mac|computer)/i.test(storage));
  const presentation = primaryPresentation(node, metrics);
  const summary = node.change_summary || node.body?.split('\n\n')[0];
  const mainContent = {
    metrics: fieldVisible('metrics') && metrics.length ? `<div class="metrics" data-part="metrics">${metrics.map(metricHTML).join('')}</div>` : '',
    table: tableHTML(node),
    image: primaryImage(node),
    summary: fieldVisible('summary') && summary ? `<div class="node-body markdown-body" data-part="summary">${nodeMarkdown(node, summary)}</div>` : '',
  };
  const secondary = Object.entries(mainContent).filter(([kind]) => kind !== presentation && kind !== 'summary').map(([, content]) => content).join('');
  const showStatus = fieldVisible('status') && displayStatus && (!['planned', 'complete', 'completed'].includes(displayStatus) || role === 'experiment' || metrics.length);
  const controls = `
        <button class="card-control size-control" data-action="cycle-size" data-id="${escape(node.id)}" data-size="${escape(node.size || 'medium')}" title="Cycle size · currently ${escape(node.size || 'medium')}" aria-label="Cycle size, currently ${escape(node.size || 'medium')}"><span class="size-glyph" data-key="size-${escape(node.size || 'medium')}" aria-hidden="true">${({ compact: 'S', medium: 'M', large: 'L' })[node.size || 'medium'] || 'M'}</span></button>
        <button class="card-control ${node.paused ? 'active' : ''}" data-action="toggle-pause" data-id="${escape(node.id)}" role="switch" aria-checked="${Boolean(node.paused)}" title="${node.paused ? 'Resume use in future experiments' : 'Pause use in future experiments'}" aria-label="${node.paused ? 'Resume use in future experiments' : 'Pause use in future experiments'}">${icon(node.paused ? 'play' : 'pause')}</button>
        <button class="card-control archive-control" data-action="archive-node" data-id="${escape(node.id)}" title="Archive card" aria-label="Archive ${escape(titleText(node))}">${icon('trash')}</button>`;
  const content = `
    <div class="node-main" data-part="main"${isTree ? ' tabindex="0" aria-label="Scroll the project tree"' : ''}>
      ${nodeQuestionPrompt(node)}
      ${isTree ? projectTreeHTML() : `
      ${canvasPreview(node)}
      <div class="card-timestamp" data-part="timestamps" title="${escape(nodeTimestamps(node).map(([label, value]) => `${label} ${value ? new Date(value).toLocaleString() : 'not recorded'}`).join('\n'))}">${node.updated_at ? `Updated ${escape(ago(node.updated_at))}` : node.created_at ? `Created ${escape(ago(node.created_at))}` : ''}</div>
      ${showStatus || node.paused ? `<div class="card-status" data-part="status">${showStatus ? statusBadge(displayStatus, node.hold_requested, replay?.playing ? replay.frame.recorded_at : node.observed_at, Boolean(replay?.playing)) : ''}${node.paused ? '<span class="status-badge planning-paused" title="Excluded from future experiment inputs">Paused for planning</span>' : ''}${showStatus && !replay?.playing && ['running', 'repairing', 'recovering', 'failed', 'error'].includes(displayStatus) ? `<span class="observation-age">${escape(node.observed_at ? `Observed ${ago(node.observed_at)}${isFresh(node.observed_at) ? '' : ' · last known'}` : 'Status recorded')}</span>` : ''}</div>` : ''}
      ${replay ? `<div class="replay-strip" data-part="replay" title="Recorded measurements played back locally"><span>Recorded replay · ${replay.cursor + 1}/${node.replay.frames.length}</span><button class="icon-button" data-action="toggle-replay" data-id="${escape(node.id)}" title="${replay.playing ? 'Pause recorded replay' : 'Play recorded replay'}" aria-label="${replay.playing ? 'Pause recorded replay' : 'Play recorded replay'}">${icon(replay.playing ? 'pause' : 'play')}</button></div>` : ''}
      ${presentation !== 'summary' && fieldVisible('summary') && summary ? `<div class="change-summary" data-part="summary" title="${escape(summary)}">${escape(summary)}</div>` : ''}
      ${mainContent[presentation] || ''}
      ${fieldVisible('progress') ? progressHTML(replay?.frame.progress || node.progress) : ''}
      ${replay ? `<div class="replay-caption" data-part="replay-caption">${escape(replay.frame.run_id || replay.frame.phase || '')}${replay.frame.recorded_at ? ` · ${escape(new Date(replay.frame.recorded_at).toLocaleString())}` : ''}</div>` : ''}
      ${secondary}
      ${fields ? `<div class="node-fields" data-part="fields">${fields}</div>` : ''}
      ${nodeLinks(node)}
      ${storage || execution ? `<div class="card-storage" data-part="storage">${storage}${execution ? `<div class="card-execution">${icon('server')}<span>${escape(resourceIdentifier(resource))}</span></div>` : ''}</div>` : ''}
      `}
    </div>
    ${cardConversation(node)}`;
  const extras = `
    ${attachmentStack(node)}
    ${['top', 'right', 'bottom', 'left'].map(side => `<button class="node-port port-${side}" data-key="port-${side}" data-action="connect" data-id="${escape(node.id)}" data-side="${side}" data-offset="0.5" aria-label="Connect from ${side} of ${escape(titleText(node))}"></button>`).join('')}
    <span class="node-port perimeter-port" data-key="perimeter" aria-hidden="true" hidden></span>
    <div class="node-resize" data-part="resize" title="Drag to resize" role="separator" aria-label="Resize card"></div>`;
  return shell(controls, content, extras, presentation);
}
function elementKey(element) {
  return element.nodeType === 1 ? element.getAttribute('data-part') || element.getAttribute('data-key') || null : null;
}
function sameNodeKind(first, second) {
  return first.nodeType === second.nodeType && first.nodeName === second.nodeName;
}
function alignFlowPhase(flow) {
  if (flow && !flow.hasAttribute('hidden')) flow.style.setProperty('--flow-phase', `${-(performance.now() % 1800)}ms`);
}
function reconcileDOM(current, incoming) {
  if (current.nodeType !== 1) {
    if (current.nodeValue !== incoming.nodeValue) current.nodeValue = incoming.nodeValue;
    return;
  }
  // The pointer-owned perimeter handle keeps its live position during updates.
  if (current.classList.contains('perimeter-port')) return;
  const flow = current.classList.contains('connection-flow');
  const flowStarts = flow && current.hasAttribute('hidden') && !incoming.hasAttribute('hidden');
  for (const attribute of [...current.attributes]) {
    if (flow && attribute.name === 'style') continue;
    if (current.classList.contains('attachment-stack') && attribute.name === 'data-revealed') continue;
    if (current.classList.contains('path-reveal') && ['style', 'data-roll'].includes(attribute.name)) continue;
    if (!incoming.hasAttribute(attribute.name)) current.removeAttribute(attribute.name);
  }
  for (const attribute of [...incoming.attributes]) {
    if (current.getAttribute(attribute.name) !== attribute.value) current.setAttribute(attribute.name, attribute.value);
  }
  if (flowStarts) alignFlowPhase(current);
  // Typed input values are properties, and their attributes can lag behind.
  if (current.nodeName === 'INPUT' && current.value !== incoming.value) current.value = incoming.value;
  const previous = [...current.childNodes];
  const available = new Set(previous);
  const keyed = new Map(previous.filter(element => elementKey(element)).map(element => [elementKey(element), element]));
  for (const [index, child] of [...incoming.childNodes].entries()) {
    const key = elementKey(child);
    let existing = key ? keyed.get(key) : previous[index];
    if (!existing || !available.has(existing) || elementKey(existing) !== key || !sameNodeKind(existing, child)) {
      existing = key ? null : previous.find(element => available.has(element) && !elementKey(element) && sameNodeKind(element, child));
    }
    if (existing) {
      available.delete(existing);
      reconcileDOM(existing, child);
    } else existing = child;
    if (current.childNodes[index] !== existing) current.insertBefore(existing, current.childNodes[index] || null);
  }
  for (const element of available) element.remove();
}
function parseLayerItem(layer, markup) {
  const template = layer.namespaceURI === 'http://www.w3.org/2000/svg'
    ? document.createElementNS('http://www.w3.org/2000/svg', 'svg') : document.createElement('template');
  template.innerHTML = markup;
  return template.content ? template.content.firstElementChild : template.firstElementChild;
}
function patchLayerItem(layer, element, markup, prepared = null) {
  const replacement = prepared?.markup === markup ? prepared.element : parseLayerItem(layer, markup);
  if (element && sameNodeKind(element, replacement)) reconcileDOM(element, replacement);
  else { if (element) element.replaceWith(replacement); element = replacement; }
  state.domMarkup.set(element, markup);
  return element;
}
function patchLayer(layer, items, attribute, render, { onInsert, keepMounted = false, prepared } = {}) {
  const wanted = new Set(items.map(item => item.id));
  const existing = new Map();
  for (const element of [...layer.children]) {
    const id = element.dataset[attribute];
    if (wanted.has(id)) existing.set(id, element);
    else element.remove();
  }
  for (const [index, item] of items.entries()) {
    let element = existing.get(item.id);
    const previous = state.domMarkup.get(element);
    const markup = keepMounted && previous !== undefined ? previous : render(item);
    if (!element || previous !== markup) element = patchLayerItem(layer, element, markup, prepared?.get(item.id));
    if (layer.children[index] !== element) {
      const before = layer.children[index] || null;
      if (element.parentNode === layer && layer.moveBefore) layer.moveBefore(element, before);
      else {
        layer.insertBefore(element, before);
        onInsert?.(element);
      }
    }
  }
}
function patchContents(element, markup) {
  if (state.domMarkup.get(element) === markup) return;
  const incoming = element.cloneNode(false);
  incoming.innerHTML = markup;
  reconcileDOM(element, incoming);
  state.domMarkup.set(element, markup);
}
function setText(element, value) {
  if (element.textContent !== value) element.textContent = value;
}
function refreshCanvasContent(index, previous, changes) {
  const project = state.project;
  index.project = project;
  if (changes.size) {
    for (const [id, node] of changes) index.nodes.set(id, node);
    index.active = index.active.map(node => changes.get(node.id) || node);
    index.visible = index.visible.map(node => changes.get(node.id) || node);
  }
  const dirty = new Set(changes.keys());
  const eventsChanged = previous.events !== project.events;
  if (eventsChanged) {
    const events = new Map(project.events.map(event => [event.id, event]));
    for (const event of [...previous.events, ...project.events]) {
      if ((event.actor === 'user' || event.kind === 'comment.add') && index.events.get(event.id) !== events.get(event.id)) {
        dirty.add(event.entity_id);
        for (const id of event.payload?.node_ids || []) dirty.add(id);
      }
    }
    index.events = events;
    index.answerEvents.clear();
    for (const event of project.events) {
      if (event.kind === 'question.answer' && event.actor === 'user' && !index.answerEvents.has(event.entity_id)) index.answerEvents.set(event.entity_id, event);
    }
  }
  const layer = $('#nodes-layer');
  let patched = false;
  for (const element of layer.children) {
    const id = element.dataset.nodeId;
    if (!dirty.has(id)) continue;
    const markup = nodeCard(index.nodes.get(id));
    if (state.domMarkup.get(element) === markup) continue;
    const scrollers = [...element.querySelectorAll('.node-main,.run-table-scroll,.card-storage')]
      .map(item => [item, item.scrollLeft, item.scrollTop]);
    patchLayerItem(layer, element, markup);
    for (const [item, left, top] of scrollers) if (item.isConnected) { item.scrollLeft = left; item.scrollTop = top; }
    patched = true;
  }
  if (patched) { measurePaths(layer); queueMapPaint(); }
  updateFreshness(true, dirty);
  loadProjectTree();
  const drawer = $('#drawer');
  const focusedEditor = drawer.contains(document.activeElement) && ['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName);
  if (!state.dirty && !focusedEditor && (
    (state.drawer === 'detail' && dirty.has(state.selected)) ||
    (state.drawer === 'activity' && eventsChanged) ||
    (state.drawer === 'questions' && dirty.size) || (state.drawer === 'resources' && changes.size))) renderDrawer();
}
function stopLayoutMotion() {
  state.layoutMotion?.();
}
function captureCanvasLayout() {
  stopLayoutMotion();
  return motionReduced() ? null : captureLayout($('#world'));
}
function visibleCardContent(layer, nodes, viewport) {
  const visible = new Set(nodes.filter(node => intersects(nodeBox(node), viewport)).map(node => node.id));
  const contents = [];
  for (const element of layer.children) {
    if (!visible.has(element.dataset.nodeId)) continue;
    const content = element.querySelector('[data-part="content"]');
    if (content) contents.push(content);
    if (contents.length === CARD_REVEAL_LIMIT) break;
  }
  return contents;
}
function renderGraph(layout = null, viewport = viewportBounds(0), navigating = false) {
  if (state.drag?.groupElement) return;
  stopLayoutMotion();
  const wasOverview = state.canvasOverview;
  const presentation = currentCanvasPresentation();
  const mode = cardPresentation(presentation);
  const modeChanged = mode !== cardPresentation({ overview: wasOverview });
  if (layout || motionReduced()) cardReveal.cancel();
  state.canvasOverview = presentation.overview;
  state.canvasMap = presentation.map;
  const keepMounted = navigating && !modeChanged;
  state.canvasCoverage = navigationCoverage(viewport, keepMounted);
  state.canvasCoverageZoom = state.viewport.zoom;
  const { x, y } = state.canvasCoverage;
  const origin = { x: Math.floor(x), y: Math.floor(y) };
  if (origin.x !== state.canvasLayerOrigin.x || origin.y !== state.canvasLayerOrigin.y) {
    state.canvasLayerOrigin = origin;
    for (const layer of [$('#nodes-layer'), $('#groups-layer')]) {
      layer.style.setProperty('--layer-origin-x', `${origin.x}px`);
      layer.style.setProperty('--layer-origin-y', `${origin.y}px`);
    }
  }
  const focusedReply = !keepMounted && document.activeElement?.matches('.node-reply input') ? document.activeElement.closest('.node-reply') : null;
  const focusedId = focusedReply?.dataset.id;
  const caret = focusedId ? [document.activeElement.selectionStart, document.activeElement.selectionEnd] : null;
  const cardScroll = wasOverview ? state.overviewScroll : keepMounted ? null : new Map([...$('#nodes-layer').querySelectorAll('.node')].flatMap(element => {
    const main = element.querySelector('.node-main');
    if (!main) return [];
    const table = element.querySelector('.run-table-scroll');
    const storage = element.querySelector('.card-storage');
    return [[element.dataset.nodeId, { main: main.scrollTop, tableTop: table?.scrollTop || 0, tableLeft: table?.scrollLeft || 0, storage: storage?.scrollTop || 0 }]];
  }));
  state.overviewScroll = state.canvasOverview ? cardScroll : null;
  const { nodes, groups } = canvasItems();
  const layer = $('#nodes-layer');
  const reveal = modeChanged && layer.children.length && !layout && !motionReduced() && !canvasBusy();
  const preparation = state.cardPreparation;
  const prepared = modeChanged && preparation?.mode === mode && preparation.generation === state.selectionGeneration ? preparation.cards : null;
  if (modeChanged) state.cardPreparation = null;
  patchLayer($('#groups-layer'), groups, 'groupId', groupCard, { keepMounted });
  patchLayer(layer, nodes, 'nodeId', nodeCard, { keepMounted, prepared });
  if (state.hoverPort && !state.hoverPort.isConnected) clearPerimeterHover();
  measurePaths($('#nodes-layer'));
  $('#canvas-empty').hidden = activeNodes().length !== 0;
  if (focusedId) {
    const input = document.querySelector(`.node-reply[data-id="${CSS.escape(focusedId)}"] input`);
    if (input) { input.focus({ preventScroll: true }); if (caret) input.setSelectionRange(...caret); }
  }
  for (const element of keepMounted || state.canvasOverview || !cardScroll ? [] : $('#nodes-layer').children) {
    restoreCardScroll(element, cardScroll.get(element.dataset.nodeId));
  }
  const animate = layout && !state.canvasMap && !motionReduced() && !state.drag && !state.viewportIdle;
  const visibleEdges = edgeViewport(viewport);
  const routes = renderEdges(state.canvasCoverage, animate, visibleEdges, navigating && state.viewportIdle !== null);
  updateGrid();
  paintViewport(viewport, visibleEdges);
  if (reveal) cardReveal.start(visibleCardContent(layer, nodes, viewport));
  else if (modeChanged) cardReveal.cancel();
  $('#canvas').classList.toggle('connecting', Boolean(state.connecting));
  $('#canvas').classList.toggle('reconnecting', Boolean(state.reconnecting));
  $('#connection-banner').hidden = !state.connecting;
  setText($('#connection-instruction'), state.reconnecting ? `Move the ${state.reconnecting.endpoint} to a card, or drop on empty canvas to disconnect` : 'Choose a target card or drag to its edge');
  $('#connection-preview').toggleAttribute('hidden', !state.connecting);
  if (animate) state.layoutMotion = animateLayout({
    world: $('#world'), previous: layout, opening: layout.opening, routes,
    folderEndpoints: graphIndex().connections.folderEndpoints, zoom: state.viewport.zoom, frames: canvasFrames,
    onFinish: () => {
      state.layoutMotion = null;
      if (state.deferredProject || state.projectTree?.pendingPaint || state.localUsagePendingPaint) {
        canvasFrames.schedule('project', () => settleCanvasChanges());
      }
    },
  });
}
function connectionBox(nodeId) {
  const node = nodeById(nodeId);
  if (!node || node.archived || node.deleted) return null;
  const group = graphIndex().groups.get(node.group_id);
  if (group?.collapsed) return groupBox(group);
  return nodeBox(node);
}
function previewConnection(point) {
  if (!state.connecting) return;
  const box = connectionBox(state.connecting);
  if (!box) return;
  const anchor = anchorPoint(box, state.connectionAnchor || nearestAnchor(box, point));
  const distance = Math.max(40, Math.hypot(point.x - anchor.x, point.y - anchor.y) * .4);
  const vector = { top: [0, -1], right: [1, 0], bottom: [0, 1], left: [-1, 0] }[anchor.side];
  const path = `M${anchor.x},${anchor.y} C${anchor.x + vector[0] * distance},${anchor.y + vector[1] * distance} ${point.x},${point.y} ${point.x},${point.y}`;
  $('#connection-preview').removeAttribute('hidden');
  $('#connection-preview').setAttribute('d', path);
}
function bundleEndpointLabel(endpoint) {
  return endpoint.folder ? endpoint.folder.title : nodeLabel(endpoint.card);
}
function showConnectionBundle(id) {
  const bundle = graphIndex().connections.bundles.get(id);
  if (!bundle) return;
  const page = contentPage(bundle.links, id, 'bundle', 12);
  const card = node => `<button class="button" data-action="folder-neighbor" data-id="${escape(node.id)}">${escape(nodeLabel(node))}</button>`;
  const rows = page.items.map(link => {
    const source = nodeById(link.source), target = nodeById(link.target);
    return `<div class="bundle-record"><span>${escape(link.label || link.relation || 'Connection')}</span>
      <div>${card(source)}${icon('arrow-right')}${card(target)}</div></div>`;
  }).join('');
  modal(`${bundleEndpointLabel(bundle.from)} → ${bundleEndpointLabel(bundle.to)}`,
    `<p class="field-help">${page.total} ${page.total === 1 ? 'connection' : 'connections'}</p>
    <div class="bundle-records">${rows}</div>${pageControls(page, id, 'bundle')}`);
  $('#modal').dataset.edgeBundle = id;
}
function edgeViewport(bounds = viewportBounds(0)) {
  const covered = state.drawer ? $('#drawer').offsetWidth / state.viewport.zoom : 0;
  return { ...bounds, width: Math.max(0, bounds.width - covered) };
}
function paintEdgeVisibility(viewport) {
  state.edgeView = viewport;
  for (const record of state.mountedEdges) {
    const continued = !intersects(record.source, viewport) || !intersects(record.target, viewport);
    if (continued === record.continued) continue;
    record.continued = continued;
    record.line.classList.toggle('edge-continuation', continued);
    record.arrow?.classList.toggle('edge-continuation', continued);
  }
}
function pointInBounds(point, bounds) {
  return point.x >= bounds.x && point.x <= bounds.x + bounds.width && point.y >= bounds.y && point.y <= bounds.y + bounds.height;
}
function edgeActivity(edge) {
  const isResponding = node => node?.agent_activity?.state === 'responding' && isFresh(node.agent_activity.observed_at);
  const isWorking = node => ['running', 'repairing'].includes(freshState(node)) || isResponding(node);
  const targetNode = edge.links?.map(link => nodeById(link.target)).find(isWorking)
    || nodeById(edge.links?.[0].target || edge.target);
  const activity = freshState(targetNode);
  const responding = isResponding(targetNode);
  const active = ['running', 'repairing'].includes(activity) || responding;
  const flowClass = activity === 'repairing' ? 'repairing' : responding ? 'responding' : '';
  const observed = responding ? targetNode.agent_activity.observed_at : targetNode?.observed_at;
  const observation = !active ? '' : replayState(targetNode)?.playing ? 'Recorded replay'
    : observed ? `${responding ? 'Agent response' : 'Observed'} ${new Date(observed).toLocaleString()}` : '';
  return { active, flowClass, observation };
}
function refreshEdgeActivity() {
  let changed = false;
  for (const record of state.mountedEdges) {
    const { active, flowClass, observation } = edgeActivity(record.edge);
    if (active === record.active && flowClass === record.flowClass && observation === record.observation) continue;
    changed = true;
    const { line, arrow, stroke, flow, hit } = record;
    line.dataset.active = active;
    for (const element of [stroke, arrow, flow]) {
      if (!element) continue;
      element.classList.toggle('repairing', flowClass === 'repairing');
      element.classList.toggle('responding', flowClass === 'responding');
      if (element !== flow) element.classList.toggle('active', active);
    }
    flow?.toggleAttribute('hidden', !active);
    if (active && !record.active) alignFlowPhase(flow);
    hit.dataset.observation = observation;
    Object.assign(record, { active, flowClass, observation });
    state.domMarkup.delete(line);
    if (arrow) state.domMarkup.delete(arrow);
  }
  return changed;
}
function paintDraggedEdges(drag) {
  if (!drag.edgeIds) {
    const index = graphIndex();
    drag.edgeIds = new Set([drag.id, ...(drag.items || []).map(item => item.id)]);
    for (const id of [...drag.edgeIds]) {
      const endpoint = index.connections.folderEndpoints.get(id);
      if (endpoint) drag.edgeIds.add(endpoint);
    }
    drag.incidentEdges = state.mountedEdges.filter(edge => drag.edgeIds.has(edge.source.id) || drag.edgeIds.has(edge.target.id));
  }
  const boxes = new Map();
  const movingBox = original => {
    if (!drag.edgeIds.has(original.id)) return original;
    if (boxes.has(original.id)) return boxes.get(original.id);
    const group = graphIndex().groups.get(drag.id);
    const box = group && graphIndex().connections.folderEndpoints.get(group.id) === original.id
      ? groupBox(group) : connectionBox(original.id) || original;
    boxes.set(original.id, box);
    return box;
  };
  const length = clamp(6 / state.viewport.zoom, 6, 20);
  for (const record of drag.incidentEdges) {
    const { line, arrow, route, edge, source, target, stroke, flow, hit, label } = record;
    const anchors = state.edgeAnchors.get(edge.id);
    const start = anchorPoint(movingBox(source), anchors.source_anchor);
    const end = anchorPoint(movingBox(target), anchors.target_anchor);
    const path = moveConnectionEndpoints(route, start, end);
    for (const element of [stroke, flow, hit]) element?.setAttribute('d', path);
    if (arrow) arrow.setAttribute('d', connectionArrow(end, length));
    if (record.mapArrow) record.mapArrow = connectionArrow(end, length);
    if (label) label.style.visibility = 'hidden';
    state.domMarkup.delete(line);
    if (arrow) state.domMarkup.delete(arrow);
  }
}
function renderEdges(coverage = viewportBounds(0), collectRoutes = false, viewport = edgeViewport(), navigating = false) {
  if (!state.project) return;
  const index = graphIndex();
  const collapsedGroups = index.canvasFolders.filter(group => group.collapsed);
  const boxesByNode = new Map(visibleNodes().map(node => [node.id, connectionBox(node.id)]));
  for (const group of collapsedGroups) {
    const endpoint = index.connections.folderEndpoints.get(group.id);
    if (endpoint) boxesByNode.set(endpoint, { ...groupBox(group), id: endpoint });
  }
  const boxes = [...boxesByNode.values()].filter(Boolean)
    .concat(collapsedGroups.filter(group => !index.connections.folderEndpoints.has(group.id)).map(groupBox));
  const edges = index.connections.edges;
  const overview = state.canvasOverview;
  const quickRoutes = boxes.length > 100 || edges.length > 250;
  const arrowLength = navigating && state.edgeArrowLength ? state.edgeArrowLength : clamp(6 / state.viewport.zoom, 6, 20);
  const mounted = navigating ? new Map(state.mountedEdges.map(record => [record.edge.id, record.continued])) : null;
  const boxGeometry = box => [box.id, box.x, box.y, box.width, box.height].join(',');
  const geometry = boxes.map(boxGeometry).join(';');
  if (state.routeIndex !== index) {
    state.routeIndex = index;
    state.routeTopology = JSON.stringify(edges.map(edge => [edge.id, edge.source, edge.target, edge.source_anchor, edge.target_anchor]));
  }
  const routeKey = `${state.project.id}:${quickRoutes}:${geometry}:${state.routeTopology}`;
  if (state.routeGeometry !== routeKey) {
    state.routeGeometry = routeKey;
    state.routeCache.clear();
    state.edgeAnchors = spreadConnectionAnchors(edges, boxesByNode);
  }
  const occupied = [];
  // Rounded corners can reach into the view while their orthogonal segments are just outside.
  const routeView = { x: coverage.x - 13, y: coverage.y - 13, width: coverage.width + 26, height: coverage.height + 26 };
  const rendered = [];
  const arrows = [];
  const controls = new Map();
  const routes = [];
  for (const edge of edges) {
    const source = boxesByNode.get(edge.source), target = boxesByNode.get(edge.target);
    if (!source || !target || source.id === target.id) continue;
    const bundled = Boolean(edge.links);
    const routedEdge = { ...edge, ...state.edgeAnchors.get(edge.id) };
    let route = state.routeCache.get(edge.id);
    if (!route) {
      route = routeConnection(source, target, boxes, routedEdge, occupied, quickRoutes);
      state.routeCache.set(edge.id, route);
    }
    if (!quickRoutes) occupied.push(...route.segments);
    if (!pointInBounds(route.start, coverage) && !pointInBounds(route.end, coverage) && !route.segments.some(([start, end]) => intersects({
      x: Math.min(start.x, end.x), y: Math.min(start.y, end.y),
      width: Math.abs(end.x - start.x), height: Math.abs(end.y - start.y),
    }, routeView))) continue;
    const continued = mounted?.get(edge.id) ?? !(intersects(source, viewport) && intersects(target, viewport));
    const continuation = continued ? 'edge-continuation' : '';
    if (collectRoutes) routes.push({ id: edge.id, route, source, target });
    const { active, flowClass, observation } = edgeActivity(edge);
    const label = bundled ? `${edge.links.length} ${edge.links.length === 1 ? 'connection' : 'connections'}` : edge.label || edge.relation || '';
    const relationMeaning = { input: 'The destination uses this input.', ancestry: 'The destination was derived from the source.', guidance: 'The source informs a decision at the destination.', evidence: 'The source provides evidence for the destination.' };
    const describe = link => link.label?.trim() && link.label.trim().toLowerCase() !== 'informs' ? link.label.trim() : relationMeaning[link.relation] || 'Recorded relationship';
    const descriptions = bundled ? [...new Set(edge.links.map(describe))] : [describe(edge)];
    const meaning = descriptions.slice(0, 2).join(' · ') + (descriptions.length > 2 ? ` · +${descriptions.length - 2} more` : '');
    const sourceTitle = bundled ? bundleEndpointLabel(edge.from) : nodeLabel(nodeById(edge.source));
    const targetTitle = bundled ? bundleEndpointLabel(edge.to) : nodeLabel(nodeById(edge.target));
    const selected = state.selectedEdge === edge.id;
    const reconnecting = state.reconnecting?.edgeId === edge.id;
    const arrowPath = pointInBounds(route.end, coverage) ? connectionArrow(route.end, arrowLength) : null;
    const mapArrow = state.canvasMap ? arrowPath : null;
    rendered.push({ id: edge.id, edge, route, source, target, active, flowClass, observation, mapArrow, markup: `<g data-edge-id="${escape(edge.id)}" data-active="${active}" class="${bundled ? 'edge-bundle' : ''} ${continuation} ${selected ? 'edge-selected' : ''} ${state.hoveredEdge === edge.id ? 'edge-hovered' : ''} ${reconnecting ? 'edge-reconnecting' : ''}">
      <path class="connection-hit" data-part="hit" d="${route.path}" data-action="${bundled ? 'edge-bundle' : 'edge-menu'}" data-id="${escape(edge.id)}" data-source-title="${escape(sourceTitle)}" data-target-title="${escape(targetTitle)}" data-meaning="${escape(meaning)}" data-observation="${escape(active ? observation : '')}" role="button" tabindex="0" aria-label="${escape(sourceTitle)} to ${escape(targetTitle)}. ${escape(meaning)}"/>
      ${state.canvasMap ? '' : `<path class="connection ${active ? 'active' : ''} ${flowClass} ${edge.proposed ? 'proposed' : ''}" data-part="line" d="${route.path}"/>
      <path class="connection-flow ${flowClass}" data-part="flow" d="${route.path}" ${active ? '' : 'hidden'}/>
      <text class="edge-label" data-part="label" x="${route.label.x}" y="${route.label.y - 7}">${(overview || label === 'informs') && !selected ? '' : escape(label)}</text>`}
    </g>` });
    if (arrowPath && !state.canvasMap) arrows.push({ id: edge.id, markup: `<path class="connection-arrow ${bundled ? 'bundle-arrow' : ''} ${continuation} ${active ? 'active' : ''} ${flowClass} ${selected ? 'selected' : ''}" data-edge-id="${escape(edge.id)}" d="${arrowPath}"/>` });
    if (!bundled) controls.set(edge.id, { id: edge.id, route, label, reconnecting });
  }
  state.edgeArrowLength = arrowLength;
  state.edgeView = viewport;
  state.edgeControls = controls;
  const linesLayer = $('#edges'), arrowsLayer = $('#edge-arrows');
  patchLayer(linesLayer, rendered, 'edgeId', item => item.markup, { onInsert: element => alignFlowPhase(element.querySelector('.connection-flow')) });
  patchLayer(arrowsLayer, arrows, 'edgeId', item => item.markup);
  const arrowsById = new Map(Array.from(arrowsLayer.children, arrow => [arrow.dataset.edgeId, arrow]));
  state.mountedEdges = rendered.map(({ id, markup, ...record }, index) => {
    const line = linesLayer.children[index];
    return { ...record, line, arrow: arrowsById.get(id), continued: line.classList.contains('edge-continuation'),
      stroke: line.querySelector('.connection'), flow: line.querySelector('.connection-flow'),
      hit: line.querySelector('.connection-hit'), label: line.querySelector('.edge-label') };
  });
  renderEdgeControls();
  queueMapPaint();
  return routes;
}
function renderEdgeControls() {
  const focused = document.activeElement?.closest('.edge-endpoint')?.dataset.id;
  const viewport = state.edgeView;
  const visible = isScopedCanvas() ? [] : [...new Set([state.selectedEdge, state.hoveredEdge, state.reconnecting?.edgeId, focused])]
    .map(id => state.edgeControls.get(id)).filter(control => control && viewport &&
      (pointInBounds(control.route.start, viewport) || pointInBounds(control.route.end, viewport)));
  patchLayer($('#edge-controls'), visible, 'edgeId', ({ id, route, label, reconnecting }) => {
    const handle = (endpoint, point) => `<circle class="edge-endpoint" data-part="${endpoint}-endpoint" data-action="reconnect-edge" data-id="${escape(id)}" data-endpoint="${endpoint}" cx="${point.x}" cy="${point.y}" r="7" tabindex="0" role="button" aria-label="Reconnect ${endpoint} of ${escape(label || 'connection')}"><title>Drag to reconnect ${endpoint}</title></circle>`;
    return `<g data-edge-id="${escape(id)}" class="edge-selected ${reconnecting ? 'edge-reconnecting' : ''}">${pointInBounds(route.start, viewport) ? handle('source', route.start) : ''}${pointInBounds(route.end, viewport) ? handle('target', route.end) : ''}</g>`;
  });
}
function currentCanvasPresentation() {
  return canvasPresentation(state.viewport.zoom, state.canvasOverview, state.canvasMap, state.viewportIdle !== null, supportsCanvasMap);
}
function prepareCardsForZoom(viewport) {
  if (motionReduced()) return;
  const { zoom } = state.viewport;
  const mode = cardPresentation(canvasPresentation(zoom, state.canvasOverview, state.canvasMap, false, supportsCanvasMap));
  if (mode === cardPresentation(currentCanvasPresentation())) {
    canvasFrames.cancel('prepare');
    return;
  }
  let preparation = state.cardPreparation;
  if (!preparation || preparation.project !== state.project || preparation.mode !== mode) {
    const candidates = canvasItems(viewport).nodes.slice(0, CARD_REVEAL_LIMIT);
    preparation = { project: state.project, generation: state.selectionGeneration, mode, candidates, cursor: 0, cards: new Map() };
    state.cardPreparation = preparation;
  }
  const prepare = () => {
    if (state.cardPreparation !== preparation || state.project !== preparation.project || state.viewportIdle === null) return;
    const deadline = performance.now() + 3;
    for (let count = 0; count < 4 && preparation.cursor < preparation.candidates.length; count++) {
      const node = preparation.candidates[preparation.cursor++];
      const markup = nodeCard(node, mode);
      preparation.cards.set(node.id, { markup, element: parseLayerItem($('#nodes-layer'), markup) });
      if (performance.now() >= deadline) break;
    }
    if (preparation.cursor < preparation.candidates.length) canvasFrames.schedule('prepare', prepare);
  };
  if (preparation.cursor < preparation.candidates.length) canvasFrames.schedule('prepare', prepare);
}
function paintMap() {
  if (!state.canvasMap) return;
  const canvas = $('#canvas');
  const foreground = state.drag?.groupElement;
  const groups = $('#groups-layer').children;
  paintCanvasMap({ surface: $('#map-layer'), camera: state.viewport, width: canvas.clientWidth, height: canvas.clientHeight,
    groups: foreground ? [...groups, foreground] : groups, edges: state.mountedEdges,
    selectedEdge: state.selectedEdge, hoveredEdge: state.hoveredEdge });
}
function queueMapPaint() {
  if (state.canvasMap) canvasFrames.schedule('map', paintMap);
  else canvasFrames.cancel('map');
}
function paintViewport(viewport, visibleEdges = edgeViewport(viewport)) {
  const { zoom } = state.viewport;
  const canvas = $('#canvas');
  const transform = cameraTransform(state.viewport, state.canvasLayerOrigin);
  if (transform !== state.cameraTransform) {
    $('#nodes-layer').style.transform = transform;
    $('#groups-layer').style.transform = transform;
    state.cameraTransform = transform;
  }
  const viewBox = `${viewport.x} ${viewport.y} ${viewport.width || 1} ${viewport.height || 1}`;
  if (viewBox !== state.cameraViewBox) {
    $('#edges-layer').setAttribute('viewBox', viewBox);
    $('#edge-controls-layer').setAttribute('viewBox', viewBox);
    state.cameraViewBox = viewBox;
  }
  canvas.classList.toggle('canvas-overview', state.canvasOverview);
  canvas.classList.toggle('canvas-map', state.canvasMap);
  canvas.classList.toggle('canvas-navigating', Boolean(state.viewportIdle));
  const { x, y, pitch } = state.grid;
  const grid = $('#canvas-grid');
  const offset = value => (value > 0 ? value - pitch : value);
  if (state.gridPitch !== pitch) {
    grid.style.backgroundSize = `${pitch}px ${pitch}px`;
    state.gridPitch = pitch;
  }
  const gridTransform = `translate3d(${offset(x)}px, ${offset(y)}px, 0)`;
  if (gridTransform !== state.gridTransform) {
    grid.style.transform = gridTransform;
    state.gridTransform = gridTransform;
  }
  setText($('#zoom-label'), `${Math.round(zoom * 100)}%`);
  if (state.viewportIdle === null) paintEdgeVisibility(visibleEdges);
  const map = $('#map-layer');
  if (state.canvasMap && map.hidden) {
    canvasFrames.cancel('map');
    paintMap();
  } else queueMapPaint();
  map.hidden = !state.canvasMap;
}
function coverageContainsViewport(viewport) {
  const mounted = state.canvasCoverage;
  if (!mounted) return false;
  const visible = expandBounds(viewport, 72 / state.viewport.zoom);
  return visible.x >= mounted.x && visible.y >= mounted.y
    && visible.x + visible.width <= mounted.x + mounted.width
    && visible.y + visible.height <= mounted.y + mounted.height;
}
function navigationCoverage(viewport, keepMounted) {
  const padding = 400 / state.viewport.zoom;
  const bounds = expandBounds(viewport, padding);
  const previous = state.canvasCoverage;
  if (!keepMounted || !previous || state.canvasCoverageZoom !== state.viewport.zoom) return bounds;
  // Keep both ends of a short back-and-forth pan mounted, with a fixed overscan limit.
  const x = Math.min(bounds.x, previous.x), y = Math.min(bounds.y, previous.y);
  const width = Math.max(bounds.x + bounds.width, previous.x + previous.width) - x;
  const height = Math.max(bounds.y + bounds.height, previous.y + previous.height) - y;
  if (width <= bounds.width + 2 * padding && height <= bounds.height + 2 * padding) return { x, y, width, height };
  return bounds;
}
function updateGrid(zoomOrigin) {
  const { x, y, zoom } = state.viewport;
  const grid = state.grid;
  const pitch = clamp(22 * zoom ** .2, 17, 27);
  grid.x = (zoomOrigin ? zoomOrigin.x + (grid.x - zoomOrigin.x) * pitch / grid.pitch : grid.x + x - grid.viewX) % pitch;
  grid.y = (zoomOrigin ? zoomOrigin.y + (grid.y - zoomOrigin.y) * pitch / grid.pitch : grid.y + y - grid.viewY) % pitch;
  Object.assign(grid, { viewX: x, viewY: y, pitch });
}
const VIEWPORT_IDLE_MS = 130;
function clearCameraGesture() {
  clearTimeout(state.viewportIdle);
  state.viewportIdle = null;
  canvasFrames.cancel('camera');
  canvasFrames.cancel('settle');
  canvasFrames.cancel('prepare');
}
function paintCameraFrame() {
  state.cameraBounds = null;
  const viewport = viewportBounds(0);
  const presentation = currentCanvasPresentation();
  if (state.project && (!state.drag || state.drag.type === 'pan') &&
      (state.canvasOverview !== presentation.overview || state.canvasMap !== presentation.map || !coverageContainsViewport(viewport))) renderGraph(null, viewport, true);
  else {
    updateGrid();
    paintViewport(viewport);
  }
  state.viewportPaintedAt = performance.now();
  if (state.project && state.viewportIdle !== null && !state.drag) prepareCardsForZoom(viewport);
}
function settleViewport() {
  canvasFrames.schedule('settle', finishViewport);
}
function finishViewport() {
  if (state.viewportIdle === null) return;
  const remaining = VIEWPORT_IDLE_MS - (performance.now() - Math.max(state.viewportChangedAt, state.viewportPaintedAt));
  if (remaining > 0) {
    state.viewportIdle = setTimeout(settleViewport, remaining);
    return;
  }
  state.viewportIdle = null;
  if (settleCanvasChanges() !== 'scene') paintCameraFrame();
  state.cardPreparation = null;
  canvasFrames.cancel('prepare');
  if (state.saveCamera) {
    state.saveCamera = false;
    saveViewport();
  }
  if (state.project && !state.drag && !state.layoutSave) {
    const length = clamp(6 / state.viewport.zoom, 6, 20);
    if (state.edgeArrowLength !== length) {
      state.edgeArrowLength = length;
      for (const record of state.mountedEdges) {
        if (!record.arrow && !record.mapArrow) continue;
        const path = connectionArrow(record.route.end, length);
        if (record.mapArrow) record.mapArrow = path;
        if (record.arrow) {
          record.arrow.setAttribute('d', path);
          state.domMarkup.delete(record.arrow);
        }
      }
      queueMapPaint();
    }
    renderEdgeControls();
  }
}
function applyViewport(zoomOrigin = null, persist = false, { immediate = false } = {}) {
  stopLayoutMotion();
  if (zoomOrigin) updateGrid(zoomOrigin);
  state.viewportChangedAt = performance.now();
  state.saveCamera ||= persist;
  if (immediate) {
    clearCameraGesture();
    if (settleCanvasChanges() !== 'scene') paintCameraFrame();
    if (state.saveCamera) { state.saveCamera = false; saveViewport(); }
    return;
  }
  if (state.viewportIdle === null) {
    clearCanvasHover();
    state.viewportIdle = setTimeout(settleViewport, VIEWPORT_IDLE_MS);
  }
  canvasFrames.schedule('camera', paintCameraFrame);
}
function saveViewport() {
  clearTimeout(viewportTimer);
  if (isScopedCanvas()) return;
  const projectId = state.project?.id;
  viewportTimer = setTimeout(() => {
    if (!projectId || state.project?.id !== projectId) return;
    if (state.viewportIdle !== null || state.drag?.type === 'pan') {
      state.saveCamera = true;
      return;
    }
    const viewport = { ...state.viewport, saved: true, width: $('#canvas').clientWidth, height: $('#canvas').clientHeight };
    dispatch('project.update', { viewport }, { receipt: true }).catch(() => {});
  }, 600);
}
function graphBounds(nodes = visibleNodes(), includeGroups = true) {
  const boxes = nodes.map(nodeBox);
  if (includeGroups) for (const group of graphIndex().canvasFolders) boxes.push(groupBox(group));
  if (!boxes.length) return null;
  const x = Math.min(...boxes.map(box => box.x)), y = Math.min(...boxes.map(box => box.y));
  return { x, y, width: Math.max(...boxes.map(box => box.x + box.width)) - x, height: Math.max(...boxes.map(box => box.y + box.height)) - y };
}
function fittedViewport(nodes = null) {
  const bounds = graphBounds(nodes || visibleNodes(), !nodes);
  if (!bounds) return { x: 100, y: 190, zoom: 1 };
  const availableWidth = $('#canvas').clientWidth - (state.drawer ? $('#drawer').offsetWidth : 0);
  const availableHeight = $('#canvas').clientHeight;
  const paddingTop = 35, paddingBottom = 35, paddingSide = 35;
  const zoom = clamp(Math.min((availableWidth - paddingSide * 2) / bounds.width, (availableHeight - paddingTop - paddingBottom) / bounds.height), .04, 1.05);
  return { zoom, x: paddingSide + (availableWidth - paddingSide * 2 - bounds.width * zoom) / 2 - bounds.x * zoom, y: paddingTop + (availableHeight - paddingTop - paddingBottom - bounds.height * zoom) / 2 - bounds.y * zoom };
}
function fitGraph(save = true, nodes = null) {
  if (!state.project) return;
  state.viewport = fittedViewport(nodes);
  applyViewport(null, false, { immediate: true });
  if (save) saveViewport();
}
function screenToWorld(clientX, clientY, rect = $('#canvas').getBoundingClientRect()) {
  return { x: (clientX - rect.left - state.viewport.x) / state.viewport.zoom, y: (clientY - rect.top - state.viewport.y) / state.viewport.zoom };
}
function centerPoint() {
  const rect = $('#canvas').getBoundingClientRect();
  return screenToWorld(rect.left + (rect.width - (state.drawer ? $('#drawer').offsetWidth : 0)) / 2, rect.top + rect.height / 2, rect);
}
function openCardPosition(preferred, width, height) {
  const rectangles = visibleNodes().map(nodeBox);
  const directions = [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [-1, 1], [1, -1], [-1, -1]];
  const candidates = [preferred];
  for (let distance = 1; distance <= 4; distance++) {
    for (const [horizontal, vertical] of directions) {
      candidates.push({
        x: preferred.x + horizontal * distance * (width + 32),
        y: preferred.y + vertical * distance * (height + 32),
      });
    }
  }
  const available = candidates.find(point => rectangles.every(rect =>
    point.x + width + 20 <= rect.x || point.x >= rect.x + rect.width + 20 ||
    point.y + height + 20 <= rect.y || point.y >= rect.y + rect.height + 20));
  return available || { x: Math.max(...rectangles.map(rect => rect.x + rect.width)) + 32, y: preferred.y };
}
function setZoom(zoom, clientX, clientY) {
  zoom = clamp(zoom, .04, 2);
  if (zoom === state.viewport.zoom) return;
  if (state.grid.viewX !== state.viewport.x || state.grid.viewY !== state.viewport.y) updateGrid();
  const rect = state.cameraBounds ??= $('#canvas').getBoundingClientRect();
  const x = clientX ?? rect.left + rect.width / 2, y = clientY ?? rect.top + rect.height / 2;
  const anchor = screenToWorld(x, y, rect);
  state.viewport.zoom = zoom;
  state.viewport.x = x - rect.left - anchor.x * state.viewport.zoom;
  state.viewport.y = y - rect.top - anchor.y * state.viewport.zoom;
  applyViewport({ x: x - rect.left, y: y - rect.top }, true);
}
function focusNode(id, open = true) {
  id = graphIndex().tree.aliases.get(id) || id;
  const node = nodeById(id);
  if (!node) { if (isScopedCanvas()) selectProject(state.project.id, id); return; }
  const group = state.project.groups?.find(item => item.id === node.group_id && item.collapsed);
  if (group || !graphIndex().canvasNodeIds.has(id)) { showNodePeek(id); return; }
  if (open) selectNode(id, false, false);
  else visitNode(id);
  const size = nodeBox(node), width = $('#canvas').clientWidth - (state.drawer ? $('#drawer').offsetWidth : 0), height = $('#canvas').clientHeight;
  state.viewport.zoom = Math.max(.85, Math.min(state.viewport.zoom, 1.2));
  state.viewport.x = width / 2 - (size.x + size.width / 2) * state.viewport.zoom;
  state.viewport.y = (height + 95) / 2 - (size.y + size.height / 2) * state.viewport.zoom;
  applyViewport(); saveViewport();
}

function submissionKey(form) {
  const projectId = form.dataset.project || state.project?.id || 'new-project';
  if (form.dataset.questionId) return `${projectId}:question:${form.dataset.questionId}`;
  if (['comment', 'quick-comment'].includes(form.dataset.form)) return `${projectId}:comment:${form.dataset.id}`;
  return `${projectId}:${form.dataset.form}:${form.dataset.instance || form.dataset.id || ''}`;
}
function releaseSubmission(key) {
  state.pendingForms.delete(key);
  for (const form of document.querySelectorAll('[data-form]')) {
    if (submissionKey(form) === key) for (const button of form.querySelectorAll('[type=submit]')) button.disabled = false;
  }
}
function draftKey(form) {
  return `${form.dataset.project || state.project?.id}:${form.dataset.form}:${form.dataset.id || ''}`;
}
function formSnapshot(form) {
  const snapshot = { values: [...new FormData(form).entries()], revision: form.dataset.revision };
  return snapshot;
}
function captureDrawerDraft() {
  for (const form of $('#drawer').querySelectorAll('form[data-form]')) {
    if (form.dataset.dirty !== 'true') continue;
    state.drafts.set(draftKey(form), formSnapshot(form));
  }
}
function restoreDrawerDrafts() {
  state.dirty = false;
  for (const form of $('#drawer').querySelectorAll('form[data-form]')) {
    const draft = state.drafts.get(draftKey(form));
    if (!draft) continue;
    for (const [name, value] of draft.values) if (form.elements.namedItem(name)) form.elements.namedItem(name).value = value;
    if (draft.revision) form.dataset.revision = draft.revision;
    form.dataset.dirty = 'true';
    state.dirty = true;
  }
}
function clearSavedDraft(form, savedSnapshot, savedRevision) {
  // Keep typing made after a request began as a new unsaved draft.
  const current = formSnapshot(form);
  const changedDuringSave = JSON.stringify(current.values) !== JSON.stringify(savedSnapshot.values) || JSON.stringify(current.fields) !== JSON.stringify(savedSnapshot.fields);
  if (changedDuringSave) {
    if (savedRevision !== undefined) current.revision = String(savedRevision);
    form.dataset.dirty = 'true';
    state.drafts.set(draftKey(form), current);
  } else {
    state.drafts.delete(draftKey(form));
    delete form.dataset.dirty;
  }
}
function selectNode(id, multi = false, toggle = true) {
  if (state.connecting) {
    if (state.connecting !== id) chooseConnectionTarget(id);
    return;
  }
  if (state.selected === id && state.drawer === 'detail' && !multi) {
    if (toggle) closeDrawer();
    return;
  }
  captureDrawerDraft();
  if (multi) {
    if (state.selection.has(id)) state.selection.delete(id); else state.selection.add(id);
  } else state.selection = new Set([id]);
  state.selected = id;
  visitNode(id);
  state.dirty = false;
  state.drawer = 'detail';
  renderGraph(); renderDrawer();
}
function openDrawer(type) {
  if (!state.project) return;
  captureDrawerDraft();
  state.drawer = type;
  state.dirty = false;
  closePopover();
  renderDrawer();
  if (type === 'inbox') refreshInbox();
}
function closeDrawer(immediate = false) {
  captureDrawerDraft();
  state.drawer = null;
  state.dirty = false;
  clearTimeout(state.drawerCloseTimer);
  const drawer = $('#drawer');
  const finish = () => {
    if (state.drawer) return;
    drawer.hidden = true;
    drawer.classList.remove('is-closing', 'is-reopening');
    document.body.classList.remove('has-drawer');
  };
  if (immediate || drawer.hidden || state.project?.settings?.reduce_motion || matchMedia('(prefers-reduced-motion: reduce)').matches) finish();
  else {
    drawer.classList.add('is-closing');
    state.drawerCloseTimer = setTimeout(finish, 240);
  }
}
function drawerShell(content) {
  return `<div class="drawer-top"><div class="drawer-tabs">${state.selected ? `<button class="drawer-tab ${state.drawer === 'detail' ? 'active' : ''}" data-action="drawer-tab" data-tab="detail">Details</button>` : ''}<button class="drawer-tab ${state.drawer === 'inbox' ? 'active' : ''}" data-action="drawer-tab" data-tab="inbox">Inbox</button><button class="drawer-tab ${state.drawer === 'questions' ? 'active' : ''}" data-action="drawer-tab" data-tab="questions">Questions</button><button class="drawer-tab ${state.drawer === 'activity' ? 'active' : ''}" data-action="drawer-tab" data-tab="activity">Activity</button></div><button class="icon-button" data-action="close-drawer" aria-label="Close details">${icon('x')}</button></div><div class="drawer-content">${content}</div>`;
}
function renderDrawer() {
  if (!state.drawer) return;
  const drawer = $('#drawer');
  clearTimeout(state.drawerCloseTimer);
  if (drawer.classList.contains('is-closing')) drawer.classList.add('is-reopening');
  drawer.classList.remove('is-closing');
  const context = `${state.project.id}:${state.drawer}:${state.selected}`;
  const scrollTop = drawer.dataset.context === context ? drawer.querySelector('.drawer-content')?.scrollTop || 0 : 0;
  drawer.hidden = false;
  document.body.classList.add('has-drawer');
  let content = '';
  if (state.drawer === 'detail') content = detailContent();
  if (state.drawer === 'inbox') content = inboxContent();
  if (state.drawer === 'questions') content = questionsContent();
  if (state.drawer === 'activity') content = activityContent();
  if (state.drawer === 'resources') content = resourcesContent();
  const markup = drawerShell(content);
  if (drawer.dataset.context === context) patchContents(drawer, markup);
  else {
    drawer.innerHTML = markup;
    state.domMarkup.set(drawer, markup);
  }
  drawer.dataset.context = context;
  for (const form of drawer.querySelectorAll('form[data-form]')) {
    form.dataset.project = state.project.id;
    if (state.pendingForms.has(submissionKey(form))) for (const button of form.querySelectorAll('[type=submit]')) button.disabled = true;
  }
  restoreDrawerDrafts();
  drawer.querySelector('.drawer-content').scrollTop = scrollTop;
  measurePaths(drawer);
}
function nodeAttachments(node) {
  if (!node.attachments?.length) return '';
  return `<section class="drawer-section"><h3 class="section-label">${icon('file')}Files</h3>
    ${node.attachments.map(file => `<button class="detail-file" data-action="view-attachment" data-id="${escape(node.id)}" data-file="${escape(file.id)}">${icon(file.mime?.startsWith('image/') ? 'image' : 'file')}<span>${escape(file.name)}<small>${bytes(file.size)}</small></span>${icon('external')}</button>`).join('')}
  </section>`;
}
function nodeDiscussion(node) {
  const page = contentPage([...(node.comments || [])].reverse(), node.id, 'discussion', 12);
  const comments = page.items.map(comment => {
    const author = comment.author || comment.actor || 'user';
    const event = graphIndex().events.get(comment.event_id) || comment;
    return `
      <div class="comment ${author === 'agent' ? 'agent' : ''}">
        <div class="comment-meta">
          <span class="comment-author">${author === 'agent' ? 'Agent' : 'You'}</span>
          <span>${escape(ago(comment.created_at))}</span>
          <span class="comment-receipt">${author === 'user' ? receipt(event) : ''}</span>
        </div>
        <div class="comment-body">${escape(comment.body || comment.text)}</div>
      </div>`;
  }).join('');
  return `
    <section class="drawer-section">
      <h3 class="section-label">${icon('message')}Discussion
        <span style="margin-left:auto">${receipt(receiptEventFor(node.id))}</span>
      </h3>
      ${comments || '<p class="empty-message">Add your thoughts, a correction, or a question for the agent.</p>'}
      ${pageControls(page, node.id, 'discussion')}
      <form class="comment-compose" data-form="comment" data-id="${escape(node.id)}">
        <textarea name="body" placeholder="Leave a thought for the agent…" aria-label="Comment" maxlength="4000" required></textarea>
        <button type="submit" class="button primary">${icon('arrow-up-right')}Add comment</button>
      </form>
    </section>`;
}
function detailContent() {
  const node = nodeById(state.selected);
  if (!node || node.archived || node.deleted) return '<p class="empty-message">Select a card to see its details.</p>';
  const resource = resourceById(node.host_id);
  if (graphIndex().tree.primary?.id === node.id) {
    return `<h2 class="drawer-title">Project tree</h2>${projectTreeHTML()}${timestampDetails(node)}${nodeQuestionPrompt(node)}${nodeDiscussion(node)}`;
  }
  const summary = node.change_summary || node.body?.split('\n\n')[0] || '';
  let narrative = node.body || '';
  const visibleSummary = fieldVisible('summary') && (node.change_summary || primaryPresentation(node) === 'summary');
  if (visibleSummary && narrative.trim() === summary.trim()) narrative = '';
  else if (visibleSummary && narrative.startsWith(summary + '\n\n')) narrative = narrative.slice(summary.length).trim();
  const hiddenSummary = !fieldVisible('summary') && node.change_summary && !narrative.includes(node.change_summary);
  const hiddenFields = nodeFields(node, true);
  const hiddenMetrics = !fieldVisible('metrics') && node.metrics?.length;
  return `<h2 class="drawer-title">${escape(titleText(node))}</h2>
    ${canvasPreview(node)}
    ${timestampDetails(node)}
    ${node.observed_at ? `<p class="detail-observation">Observed ${escape(new Date(node.observed_at).toLocaleString())}</p>` : ''}
    ${!fieldVisible('status') && node.status ? `<div class="detail-status">${statusBadge(node.status, node.hold_requested, node.observed_at)}</div>` : ''}
    ${hiddenSummary ? `<p class="detail-change">${escape(node.change_summary)}</p>` : ''}
    ${narrative ? `<section class="detail-narrative markdown-body">${nodeMarkdown(node, narrative)}</section>` : ''}
    ${hiddenMetrics ? `<section class="drawer-section"><h3 class="section-label">Metrics</h3><div class="metrics">${node.metrics.map(metricHTML).join('')}</div></section>` : ''}
    ${!fieldVisible('progress') ? progressHTML(node.progress) : ''}
    ${!fieldVisible('table') && node.table?.rows?.length ? `<section class="drawer-section"><h3 class="section-label">Runs</h3>${tableHTML(node, true)}</section>` : ''}
    ${!fieldVisible('image') ? primaryImage(node, true) : ''}
    ${hiddenFields ? `<section class="drawer-section"><div class="node-fields">${hiddenFields}</div></section>` : ''}
    ${!fieldVisible('links') ? nodeLinks(node, true) : ''}
    ${resource && !fieldVisible('execution') ? `<div class="detail-execution"><span>Execution</span><strong>${escape(resourceIdentifier(resource))}</strong></div>` : ''}
    ${nodeAttachments(node)}
    ${nodeQuestionPrompt(node)}
    ${nodeDiscussion(node)}`;
}
function questionCard(question) {
  const node = question.node_id && nodeById(question.node_id);
  const key = `${state.project.id}:question:${question.id}`;
  const draft = state.drafts.get(key);
  const conflicting = state.conflicts.has(`${state.project.id}:${question.id}`);
  if (draft && conflicting) draft.revision = String(number(question.revision, 1));
  const answerForm = `
    <form class="question-answer" data-form="question" data-id="${escape(question.id)}" data-revision="${number(question.revision, 1)}">
      <input name="answer" placeholder="Your response…" aria-label="Answer this question" maxlength="4000" required>
      <button class="icon-button" type="submit" aria-label="${question.answer ? 'Update answer' : 'Send answer'}">${icon('arrow-up-right')}</button>
    </form>`;
  return `<article class="question-card" data-question-id="${escape(question.id)}">
    ${question.topic ? `<div class="question-topic">${escape(question.topic)}</div>` : ''}
    ${question.node_id ? `<button class="question-node" data-action="focus-node" data-id="${escape(question.node_id)}">${icon('arrow-up-right')}${escape(node?.title || question.node_title || 'Open card')}</button>` : ''}
    <h3>${escape(question.prompt)}</h3>
    ${(question.examples || []).map(example => `<div class="question-example">${typeof example === 'string' ? escape(example) : `<strong>${escape(example.label || '')}</strong><br>${escape(example.text || example.body || '')}`}</div>`).join('')}
    ${question.answer ? `<div class="question-response"><span>${escape(question.answer)}</span>${question.answer_receipt?.author === 'agent' ? '' : receipt(graphIndex().events.get(question.answer_receipt?.event_id) || question.answer_receipt || graphIndex().answerEvents.get(question.id) || {})}</div>
      ${draft ? `<p class="field-help">Your unsent answer is kept below. Sending it will update the saved answer.</p>${answerForm}` : ''}` : `
      <div class="question-options">${questionChoices(question)}</div>${answerForm}`}
  </article>`;
}
function clearQuestionDrafts(questionId, answer, projectId = state.project.id) {
  state.conflicts.delete(`${projectId}:${questionId}`);
  for (const [key, draft] of state.quickDrafts) {
    if (key.startsWith(`${projectId}:`) && draft.questionId === questionId && draft.text.trim() === answer.trim()) state.quickDrafts.delete(key);
  }
}
function questionsContent() {
  const node = state.questionNodeId && nodeById(state.questionNodeId);
  const questions = relevantQuestions().filter(question => !node || question.node_id === node.id);
  const pending = questions.filter(question => !question.answer && question.status !== 'answered');
  const answered = questions.filter(question => !pending.includes(question)).reverse();
  const requested = state.openQuestion && (questions.find(question => question.id === state.openQuestion.id) || state.openQuestion);
  const items = requested ? [requested, ...[...pending, ...answered].filter(question => question.id !== requested.id)] : [...pending, ...answered];
  const scope = node?.id || state.project.id;
  const page = contentPage(items, scope, 'questions', 12);
  return `<h2 class="drawer-title">${node ? escape(nodeLabel(node)) : 'Questions for you'}</h2>${items.length ? page.items.map(questionCard).join('') + pageControls(page, scope, 'questions') : '<p class="empty-message">There are no open questions.</p>'}`;
}
function eventNodeIds(event) {
  const ids = [...(event.payload?.node_ids || [])];
  if (nodeById(event.entity_id)) ids.push(event.entity_id);
  const data = event.payload?.data || event.payload || {};
  if (data.node_id) ids.push(data.node_id);
  if (data.source) ids.push(data.source);
  if (data.target) ids.push(data.target);
  for (const node of data.nodes || []) ids.push(node.id);
  return [...new Set(ids)].filter(id => nodeById(id));
}
function activityLabel(event) {
  const data = event.payload?.data || event.payload || {};
  const labels = {
    'node.create': 'Added a card', 'node.update': data.status ? `Recorded ${data.status.replaceAll('_',' ')}` : 'Updated findings',
    'node.archive': 'Archived a card', 'comment.add': event.actor === 'agent' ? 'Responded' : 'Added guidance',
    'hold.request': data.requested === false ? 'Withdrew a hold request' : 'Requested a hold',
    'question.create': 'Asked a question', 'question.answer': 'Answered a question', 'question.close': 'Closed a question',
    'node.rate': data.rating === 'like' ? 'Liked this edition' : 'Requested an improvement',
    'edge.create': 'Connected the evidence', 'edge.delete': 'Removed a connection',
    'group.create': 'Created a research group', 'group.update': 'Organized a group', 'group.delete': 'Ungrouped cards',
    'layout.update': 'Rearranged the canvas', 'event.ack': data.status === 'acted' ? 'Acted on guidance' : 'Reviewed guidance',
    'canvas.organize': 'Grouped completed experiments',
    'project.update': 'Updated project preferences', 'attachment.add': 'Added an attachment',
    'resource.upsert': 'Observed resource', 'node.set_paused': data.paused ? 'Paused future inputs' : 'Resumed future inputs',
    'attachment.remove': 'Removed attachment', 'attachment.preview_request': 'Requested preview', 'attachment.preview_ready': 'Added preview',
  };
  return labels[event.kind] || event.summary || event.kind.replaceAll('.', ' ');
}
function activityContent() {
  const events = [...(state.project.events || [])].sort((a, b) => number(b.id) - number(a.id));
  const relevant = events.filter(event => {
    if (['resource.upsert', 'question.create'].includes(event.kind)) return false;
    if (event.actor !== 'agent' || event.kind !== 'node.update') return true;
    const keys = Object.keys(event.payload?.data || {}).filter(key => key !== 'id');
    return !keys.length || keys.some(key => !['observed_at', 'agent_activity'].includes(key));
  });
  return `<h2 class="drawer-title">Activity</h2>
    ${state.project.pending_count ? `<p class="drawer-description">${state.project.pending_count} changes awaiting review</p>` : ''}
    ${relevant.length ? relevant.slice(0, 150).map(event => {
      const ids = eventNodeIds(event);
      return `<article class="activity-item ${event.actor === 'user' && !event.read_at ? 'pending' : ''}">
        <div class="activity-meta"><span>${event.actor === 'agent' ? 'Agent' : event.actor === 'dashboard' ? 'Dashboard' : 'You'}</span><span>${escape(ago(event.created_at))}</span>${event.actor === 'user' ? receipt(event) : ''}</div>
        <div class="activity-trace"><span>${escape(activityLabel(event))}</span>${ids.map(id => {
          const node = nodeById(id);
          return `<button data-action="focus-node" data-id="${escape(id)}" title="${escape(nodeLabel(node))}">#${escape(node.number || node.id)}${icon('arrow-up-right')}</button>`;
        }).join('')}</div>
      </article>`;
    }).join('') : '<p class="empty-message">Your contributions and agent actions appear here.</p>'}`;
}
function isLocalResource(resource) {
  return resource.kind === 'local' || ['127.0.0.1', 'localhost', '::1'].includes(resource.address)
    || (!resource.address && ['This Mac', 'This computer'].includes(resource.name));
}
function relevantResources(includeUnused = false) {
  const used = new Set(activeNodes().map(node => node.host_id).filter(Boolean));
  return (state.project.resources || []).filter(resource => includeUnused || isLocalResource(resource) || used.has(resource.id));
}
function resourceIdentifier(resource) {
  return isLocalResource(resource) ? 'This computer' : resource.address || resource.name;
}
function resourceStorage(resource) {
  const local = !resource.simulated && isLocalResource(resource);
  return {
    disk: local ? state.localResources?.machine?.disk || resource.disk : resource.disk,
    repository: local ? state.localResources?.repository || resource.repository : resource.repository,
  };
}
function repositorySize(repository) {
  if (numeric(repository?.allocated_bytes)) return `${repository.status === 'partial' ? 'At least ' : ''}${bytes(repository.allocated_bytes)}`;
  return repository?.scan_in_progress || repository?.status === 'scanning' ? 'Measuring…' : 'Unavailable';
}
function diskCapacity(disk) {
  if (numeric(disk?.used_bytes) && numeric(disk?.total_bytes)) return `${bytes(disk.used_bytes)} / ${bytes(disk.total_bytes)}`;
  if (numeric(disk?.free_bytes)) return `${bytes(disk.free_bytes)} free`;
  if (numeric(disk?.total_bytes)) return `${bytes(disk.total_bytes)} capacity`;
  return 'Unavailable';
}
function storageRows(disk, repository) {
  return [
    { label: 'Disk usage', value: [disk?.used_bytes, disk?.total_bytes, disk?.free_bytes].some(numeric) ? null : 'Not observed' },
    { label: 'Disk used', value: numeric(disk?.used_bytes) ? bytes(disk.used_bytes) : null },
    { label: 'Disk capacity', value: numeric(disk?.total_bytes) ? bytes(disk.total_bytes) : null },
    { label: 'Disk free', value: numeric(disk?.free_bytes) ? bytes(disk.free_bytes) : null },
    { label: 'Disk location', value: disk?.path },
    { label: 'Disk scope', value: disk?.scope },
    { label: 'Disk observed', value: disk?.observed_at ? new Date(disk.observed_at).toLocaleString() : null },
    { label: 'Repository on disk', value: repository ? repositorySize(repository) : null },
    { label: 'Repository path', value: repository?.path },
    { label: 'Repository observed', value: repository?.observed_at ? new Date(repository.observed_at).toLocaleString() : null },
    { label: 'Repository scan', value: repository?.scan_in_progress ? 'Refreshing' : repository?.status === 'partial' ? 'Partial measurement' : null },
    { label: 'Scan scope', value: repository?.scope },
    { label: 'Storage notes', value: [...(disk?.limitations || []), ...(repository?.limitations || [])].join(' ') },
  ].filter(row => row.value !== undefined && row.value !== null && row.value !== '');
}
function resourceDetails(resource, includeJobs = true) {
  const fresh = isFresh(resource.observed_at);
  const storage = resourceStorage(resource);
  const gpuSummary = [
    resource.gpu?.name,
    numeric(resource.gpu?.free) ? `${resource.gpu.free} free` : '',
    numeric(resource.gpu?.total) ? `${resource.gpu.total} total` : '',
  ].filter(Boolean).join(' · ');
  const rows = [
    { label: 'Connection', value: resource.connection || 'Unknown' },
    { label: 'Source', value: resource.simulated ? 'Simulated' : null },
    { label: 'Address', value: resource.address }, { label: 'Location', value: resource.location },
    { label: 'Allocation', value: resource.allocation },
    { label: 'Reported GPUs', value: gpuSummary },
    { label: 'GPU usage', value: numeric(resource.gpu?.utilization_percent) ? `${resource.gpu.utilization_percent}%` : null },
    { label: 'GPU memory', value: numeric(resource.gpu?.memory_used_gb) ? `${resource.gpu.memory_used_gb}${numeric(resource.gpu.memory_total_gb) ? ` / ${resource.gpu.memory_total_gb}` : ''} GB` : null },
    { label: 'CPU', value: numeric(resource.cpu_percent) ? `${resource.cpu_percent}%` : null },
    { label: 'Memory', value: resource.memory_total_gb ? `${resource.memory_used_gb} / ${resource.memory_total_gb} GB` : null },
    ...storageRows(storage.disk, storage.repository),
  ].filter(row => row.value !== undefined && row.value !== null && row.value !== '');
  const jobs = includeJobs ? activeNodes().filter(node => node.host_id === resource.id) : [];
  return `<article class="resource-detail" data-observed-at="${escape(resource.observed_at || '')}" data-connection="${escape(resource.connection || 'unknown')}">
    <h3><span class="live-dot ${resource.connection !== 'connected' ? 'offline' : fresh ? '' : 'stale'}"></span>${escape(resourceIdentifier(resource))}${!isLocalResource(resource) && resource.name !== resourceIdentifier(resource) ? `<span class="resource-friendly-name">${escape(resource.name)}</span>` : ''}</h3>
    <div class="node-fields">${rows.map(field => `<div class="node-field"><span>${escape(field.label)}</span><strong>${escape(field.value)}</strong></div>`).join('')}</div>
    <p class="field-help resource-observation ${fresh ? '' : 'stale-observation'}">Observed ${escape(ago(resource.observed_at))}${fresh ? '' : ' · last known values'}</p>
    ${jobs.length ? `<div class="resource-jobs">${jobs.map(node => `<button class="resource-job" data-action="focus-node" data-id="${escape(node.id)}">${icon('arrow-up-right')}${escape(node.title)}</button>`).join('')}</div>` : ''}
  </article>`;
}
function filteredResources() {
  const query = state.resourceQuery.trim().toLowerCase();
  return relevantResources(state.showUnusedResources).filter(resource => `${resource.name} ${resourceIdentifier(resource)} ${resource.address} ${resource.location} ${resource.allocation} ${resource.gpu?.name || ''}`.toLowerCase().includes(query));
}
function resourcesContent() {
  const resources = relevantResources(state.showUnusedResources);
  const fresh = resources.filter(resource => resource.connection === 'connected' && isFresh(resource.observed_at));
  const available = fresh.reduce((sum, resource) => sum + (numeric(resource.gpu?.free) ? resource.gpu.free : 0), 0);
  return `<h2 class="drawer-title">Resources</h2>
    <p id="resource-summary" class="drawer-description">${resources.length} resources · ${fresh.length} recently connected · ${available} GPUs available</p>
    <label class="resource-search"><span class="sr-only">Search resources by name or address</span>${icon('search')}<input id="resource-search" value="${escape(state.resourceQuery)}" placeholder="Name, IP address, allocation…" autocomplete="off"></label>
    <label class="check-field resource-filter"><input id="resource-show-unused" type="checkbox" ${state.showUnusedResources ? 'checked' : ''}>Include unused resources</label>
    <div id="resource-list">${filteredResources().map(resource => resourceDetails(resource)).join('') || '<p class="empty-message">No matching resources.</p>'}</div>`;
}
function renderResources() {
  if (!state.project) return;
  const resources = relevantResources();
  setText($('#resource-count'), String(resources.length));
  const visible = [...resources].sort((a, b) => Number(b.connection === 'connected' && isFresh(b.observed_at)) - Number(a.connection === 'connected' && isFresh(a.observed_at))).slice(0, 3);
  const tiles = visible.map(resource => {
    const fresh = isFresh(resource.observed_at);
    const { disk } = resourceStorage(resource);
    let secondary = 'Connected';
    if (resource.connection === 'disconnected') secondary = 'Disconnected';
    else if (resource.connection !== 'connected') secondary = 'Unknown';
    else if (!fresh) secondary = 'Last known';
    else if (numeric(resource.gpu?.free)) secondary = `${resource.gpu.free} GPU free`;
    else if (numeric(resource.gpu?.utilization_percent)) secondary = `${resource.gpu.utilization_percent}% GPU`;
    else if (resource.memory_total_gb) secondary = `${resource.memory_used_gb}/${resource.memory_total_gb} GB`;
    if (numeric(disk?.free_bytes)) secondary += ` · ${bytes(disk.free_bytes)} disk free`;
    const diskObservation = disk?.observed_at ? ` · disk observed ${ago(disk.observed_at)}` : '';
    return `<button class="resource-tile" data-action="resource" data-id="${escape(resource.id)}" title="${escape(`${resource.name} · ${resource.address || ''} · observed ${ago(resource.observed_at)}${diskObservation}`)}">
      <span class="live-dot ${resource.connection !== 'connected' ? 'offline' : fresh ? '' : 'stale'}"></span>
      <span>${escape(resourceIdentifier(resource))}</span>
      <span class="resource-stat">${escape(secondary)}</span>
    </button>`;
  }).join('') + (resources.length > visible.length ? `<button class="resource-more" data-action="all-resources">+${resources.length - visible.length}</button>` : '');
  patchContents($('#resource-tiles'), tiles);
}
function cpuText(value) { return numeric(value) ? `${value.toFixed(1)}%` : state.localResources?.sample_interval_seconds ? 'Unavailable' : 'Measuring'; }
function usageRows() {
  const usage = state.localResources;
  if (!usage) return '<span>Waiting for sample</span>';
  return `<span class="local-usage-row"><strong>This computer</strong><span>CPU ${cpuText(usage.machine?.cpu_percent)} · RAM ${numeric(usage.machine?.memory_used_bytes) ? bytes(usage.machine.memory_used_bytes) : 'Unavailable'}</span></span>
    <span class="local-usage-row"><strong>Disk</strong><span>${escape(diskCapacity(usage.machine?.disk))} · Repo ${escape(repositorySize(usage.repository))}</span></span>`;
}
function usageContent() {
  const usage = state.localResources;
  if (!usage) return '<p class="empty-message">Waiting for the first resource sample.</p>';
  const machine = usage.machine || {};
  const field = (label, value) => `<div class="node-field"><span>${escape(label)}</span><strong>${escape(value)}</strong></div>`;
  return `<p class="field-help">Observed ${escape(ago(usage.observed_at))}</p>
    <section class="usage-section"><h3>This computer</h3><div class="node-fields">${field('CPU', cpuText(machine.cpu_percent))}${field('RAM', numeric(machine.memory_used_bytes) ? `${bytes(machine.memory_used_bytes)} / ${bytes(machine.memory_total_bytes)}` : 'Unavailable')}</div><p>${escape(machine.cpu_scope || '')} ${escape(machine.memory_scope || '')}</p>${machine.limitations?.length ? `<p>${escape(machine.limitations.join(' '))}</p>` : ''}</section>
    <section class="usage-section"><h3>Disk and repository</h3><div class="node-fields">${storageRows(machine.disk, usage.repository).map(row => field(row.label, row.value)).join('')}</div></section>
    <section class="usage-section"><h3>Browser tab</h3><p>${escape(usage.browser?.reason || 'The browser does not expose a complete per-tab CPU or memory measurement.')}</p></section>`;
}
function renderLocalUsage() {
  if (document.hidden || canvasBusy()) { state.localUsagePendingPaint = true; return; }
  state.localUsagePendingPaint = false;
  const usage = state.localResources;
  patchContents($('#local-usage-values'), usageRows());
  $('#local-usage').title = usage ? `This computer and project disk · observed ${ago(usage.observed_at)}${usage.repository?.observed_at ? ` · repository observed ${ago(usage.repository.observed_at)}` : ''}` : 'Waiting for local resource measurements';
  $('#local-usage').classList.toggle('stale', Boolean(usage && Date.now() - new Date(usage.observed_at).getTime() > 15000));
  if ($('#usage-content')) patchContents($('#usage-content'), usageContent());
}
async function refreshLocalUsage() {
  if (document.hidden || state.usagePending) return;
  state.usagePending = true;
  try { state.localResources = await request('/api/resources/local', { signal: AbortSignal.timeout(8000) }); }
  catch { /* The last measured sample keeps its timestamp while reconnecting. */ }
  finally { state.usagePending = false; renderLocalUsage(); }
}
function showPopover(html, anchor, point = null) {
  const popover = $('#popover');
  popover.innerHTML = html;
  popover.hidden = false;
  const rect = anchor?.getBoundingClientRect();
  const x = point?.x ?? rect?.left ?? 30, y = point?.y ?? (rect?.bottom + 8) ?? 80;
  const bounds = popover.getBoundingClientRect();
  popover.style.left = `${clamp(x, 10, innerWidth - bounds.width - 10)}px`;
  popover.style.top = `${clamp(y, 10, innerHeight - bounds.height - 10)}px`;
}
function closePopover() {
  $('#popover').hidden = true;
  $('#project-switcher').setAttribute('aria-expanded', 'false');
}
function showConnectionTooltip(path, clientX, clientY) {
  const tooltip = $('#connection-tooltip');
  if (!path?.isConnected || state.drag || state.viewportIdle || state.layoutMotion || !$('#popover').hidden || $('#modal').open) {
    if (!tooltip.hidden) tooltip.hidden = true;
    return;
  }
  const { sourceTitle, targetTitle, meaning, observation, id } = path.dataset;
  const content = JSON.stringify([sourceTitle, targetTitle, meaning, observation]);
  if (tooltip.dataset.edgeId !== id || state.domMarkup.get(tooltip) !== content) {
    tooltip.dataset.edgeId = id;
    tooltip.innerHTML = `<div class="connection-tooltip-nodes"><strong>${escape(sourceTitle)}</strong>${icon('arrow-right')}<strong>${escape(targetTitle)}</strong></div><p>${escape(meaning)}</p>${observation ? `<small>${escape(observation)}</small>` : ''}`;
    state.domMarkup.set(tooltip, content);
    state.tooltipSize = null;
  }
  if (tooltip.hidden) tooltip.hidden = false;
  const size = state.tooltipSize ??= { width: tooltip.offsetWidth, height: tooltip.offsetHeight };
  const x = clamp(clientX + 15, 8, innerWidth - size.width - 8);
  const y = clamp(clientY + 16, 8, innerHeight - size.height - 8);
  const transform = `translate3d(${x}px,${y}px,0)`;
  if (state.tooltipTransform !== transform) {
    tooltip.style.transform = transform;
    state.tooltipTransform = transform;
  }
}

function clearTooltip() {
  clearTimeout(state.tooltipTimer);
  state.tooltipTimer = null;
  state.tooltipPath = null;
  const tooltip = $('#connection-tooltip');
  if (!tooltip.hidden) tooltip.hidden = true;
}
function setHoveredEdge(id) {
  clearTimeout(state.edgeHoverTimer);
  state.edgeHoverTimer = null;
  if (id === state.hoveredEdge) return;
  for (const key of [state.hoveredEdge, id]) {
    if (!key) continue;
    const view = state.mountedEdges.find(record => record.edge.id === key);
    if (!view) continue;
    view.line.classList.toggle('edge-hovered', key === id);
    state.domMarkup.delete(view.line);
  }
  state.hoveredEdge = id;
  renderEdgeControls();
  queueMapPaint();
}
function clearCanvasHover() {
  clearTooltip();
  setHoveredEdge(null);
  clearPerimeterHover();
  clearAttachmentHover();
}
function updateEdgeHover(target, event) {
  const path = target.closest('.connection-hit');
  const edgeId = path?.dataset.id || target.closest('.edge-endpoint')?.dataset.id;
  if (edgeId && state.edgeHoverTimer) {
    clearTimeout(state.edgeHoverTimer);
    state.edgeHoverTimer = null;
  }
  if (!path) {
    if (state.tooltipPath) clearTooltip();
    if (!edgeId && state.hoveredEdge && !state.edgeHoverTimer) state.edgeHoverTimer = setTimeout(() => setHoveredEdge(null), 160);
    return;
  }
  state.tooltipPoint = { x: event.clientX, y: event.clientY };
  if (edgeId !== state.tooltipPath?.dataset.id) {
    clearTooltip();
    state.tooltipPath = path;
    state.tooltipTimer = setTimeout(() => {
      state.tooltipTimer = null;
      if (!state.tooltipPath?.isConnected) return;
      const { x, y } = state.tooltipPoint;
      setHoveredEdge(state.tooltipPath.dataset.id);
      showConnectionTooltip(state.tooltipPath, x, y);
    }, 110);
  } else {
    state.tooltipPath = path;
    if (!state.tooltipTimer && !$('#connection-tooltip').hidden) showConnectionTooltip(path, event.clientX, event.clientY);
  }
}
function clearAttachmentHover() {
  clearTimeout(state.attachmentHoverTimer);
  state.attachmentHoverTimer = null;
  state.attachmentHover?.removeAttribute('data-revealed');
  state.attachmentHover = null;
}
function updateAttachmentHover(target) {
  const stack = target.closest('.attachment-stack');
  if (state.attachmentHover === stack) return;
  clearAttachmentHover();
  if (!stack) return;
  state.attachmentHover = stack;
  state.attachmentHoverTimer = setTimeout(() => {
    state.attachmentHoverTimer = null;
    if (stack.isConnected) stack.setAttribute('data-revealed', '');
  }, 100);
}
function openEdgeMenu(id, point) {
  const edge = state.project.edges.find(item => item.id === id);
  if (!edge) return;
  $('#connection-tooltip').hidden = true;
  state.selectedEdge = id;
  renderEdges(state.canvasCoverage || undefined);
  const endpoint = (label, cardId) => `<button class="menu-item" data-action="focus-node" data-id="${escape(cardId)}">${icon('arrow-right')}<span>${label}<span class="menu-description">${escape(nodeLabel(nodeById(cardId)))}</span></span></button>`;
  showPopover(`<div class="menu-label">${escape(edge.label || 'Connection')}</div>${endpoint('View source', edge.source)}${endpoint('View target', edge.target)}${isScopedCanvas() ? '' : `<div class="menu-divider"></div><button class="menu-item danger" data-action="delete-edge" data-id="${escape(id)}">${icon('unlink')}Disconnect</button>`}`, null, point);
}
function addMenu(anchor, point = null) {
  if (isScopedCanvas()) { toast('Add your guidance through a card’s comments or questions.'); return; }
  if (!state.project) { newProjectForm(); return; }
  showPopover(`
    <button class="menu-item" data-action="create-node" data-type="card">${icon('note')}<span>New card<span class="menu-description">An idea, text, or a link</span></span></button>
    <button class="menu-item" data-action="create-node" data-type="file">${icon('upload')}<span>Add file or image</span></button>
    <div class="menu-divider"></div>
    <button class="menu-item" data-action="create-group">${icon('folder')}<span>${state.selection.size > 1 ? `Group ${state.selection.size} selected cards` : 'Group'}</span></button>
  `, anchor, point);
}
function modal(title, body, options = {}) {
  clearCanvasHover();
  closePopover();
  if (options.media && !($('#modal').open && $('#modal').classList.contains('media-modal'))) {
    const opener = document.activeElement;
    state.mediaFocus = { opener, keyboard: Boolean(opener?.matches(':focus-visible')), nodeId: options.nodeId, projectId: state.project?.id };
  } else if (!options.media) state.mediaFocus = null;
  state.modalGeneration++;
  delete $('#modal').dataset.nodeId;
  delete $('#modal').dataset.peekNodeId;
  delete $('#modal').dataset.peekGroupId;
  delete $('#modal').dataset.folderBrowser;
  delete $('#modal').dataset.folderSeries;
  delete $('#modal').dataset.edgeBundle;
  $('#modal').dataset.projectId = state.project?.id || '';
  $('#modal').className = options.media ? 'modal media-modal' : 'modal';
  $('#modal').innerHTML = `<div class="modal-header"><h2>${escape(title)}</h2><button class="icon-button" data-action="close-modal" aria-label="Close dialog">${icon('x')}</button></div><div class="modal-body">${body}</div>`;
  for (const form of $('#modal').querySelectorAll('[data-form]')) {
    form.dataset.instance = String(state.modalGeneration);
    if (state.project && !form.dataset.project) form.dataset.project = state.project.id;
  }
  $('#modal').showModal();
  measurePaths($('#modal'));
}
function restoreMediaFocus() {
  if ($('#modal').open) return;
  const origin = state.mediaFocus;
  state.mediaFocus = null;
  if (!origin || origin.projectId !== state.project?.id) return;
  const card = origin.nodeId && document.querySelector(`.node[data-node-id="${CSS.escape(origin.nodeId)}"]`);
  const target = origin.keyboard && origin.opener?.isConnected ? origin.opener : card || $('#canvas');
  target?.focus({ preventScroll: true });
}
async function showStorage(mode, host = null, folder = '', cursor = '') {
  const projectId = state.project?.id;
  if (!projectId || !['directory', 'recorded'].includes(mode)) return;
  const generation = state.modalGeneration;
  const dialogWasOpen = $('#modal').open;
  const base = `/api/projects/${encodeURIComponent(projectId)}`;
  const directory = mode === 'directory';
  const params = directory ? new URLSearchParams({ folder, after: cursor }) :
    new URLSearchParams({ section: 'files', prefix: folder, offset: cursor || '0' });
  if (!directory && host !== null) params.set('host', host);
  try {
    const data = await request(`${base}/${directory ? 'directory' : 'briefing'}?${params}`);
    if (state.project?.id !== projectId || state.modalGeneration !== generation || (dialogWasOpen && !$('#modal').open)) return;
    const button = (label, nextHost, nextFolder, nextCursor = '') => `<button class="content-link" data-action="browse-storage" data-mode="${mode}" data-host="${escape(nextHost)}" data-all-hosts="${nextHost === null}" data-folder="${escape(nextFolder)}" data-cursor="${escape(nextCursor)}">${escape(label)}</button>`;
    const items = data.items.map(entry => {
      if (data.level === 'hosts') return button(`${entry.name} · ${entry.count} paths`, entry.id, '');
      const path = directory ? [folder, entry.name].filter(Boolean).join('/') : entry.path;
      return entry.directory ? button(`▸ ${entry.name}`, host, path) : `<code class="full-path">${escape(entry.name)}</code>`;
    });
    let up = '';
    if (folder) {
      const levels = folder.replace(/\/$/, '').split('/');
      levels.pop();
      const parent = levels.join('/');
      up = button('Parent folder', host, directory || !levels.length ? parent : parent + '/');
    } else if (!directory && host !== null) {
      up = button('Storage hosts', null, '');
    }
    const next = data.next == null ? '' : button('Next page', host, folder, data.next);
    const previous = !directory && data.offset ? button('Previous page', host, folder, Math.max(0, data.offset - 12)) : '';
    modal(directory ? 'Project files' : 'Recorded storage paths', `<div class="tabs">${up}${previous}${next}</div>
      ${folder ? `<code class="full-path">${escape(folder)}</code>` : ''}
      <div class="node-fields">${items.join('') || '<p class="empty-message">This folder has no entries.</p>'}</div>`);
  } catch (error) { toast(error.message, true); }
}
function centerGroup(id) {
  const index = graphIndex();
  const group = index.folderView.byMember.get(id) || index.folderView.series.get(id) || index.groups.get(id);
  if (!group) return;
  if (!index.canvasFolderIds.has(group.id)) {
    if (group.seriesChildren) showFolderSeries(group.id);
    else showGroupPeek(id);
    return;
  }
  state.viewport = groupViewport(group);
  applyViewport();
}
function groupViewport(group) {
  const box = groupBox(group);
  const canvas = $('#canvas');
  const zoom = clamp(state.viewport.zoom, .80, 1);
  return {
    zoom,
    x: canvas.clientWidth / 2 - (box.x + Math.min(box.width, 420) / 2) * zoom,
    y: canvas.clientHeight * .28 - (box.y + Math.min(box.height, 140) / 2) * zoom,
  };
}
function switchFolderPositions() {
  const first = [...graphIndex().groups.values()].find(group => graphIndex().folderPositions.has(group.id))
    || [...graphIndex().groups.values()].find(group => group.collapsed);
  state.savedFolderPositions = !state.savedFolderPositions;
  if (!state.savedFolderPositions) clearCanvasPlacements();
  try { localStorage.setItem(`autoresearch:folder-positions:${state.project.id}`, state.savedFolderPositions ? 'saved' : 'compact'); }
  catch { /* This view remains available for the current session. */ }
  state.graphIndex = null;
  $('#modal').close();
  renderGraph();
  if (first) centerGroup(first.id);
}
async function canvasFolderPage(id = null) {
  const section = id ? 'group' : 'folders';
  const key = id || 'folders';
  const index = state.contentPages.get(`${state.project.id}:${key}:${section}`) || 0;
  const params = new URLSearchParams({ section: id ? 'folder' : 'folders', offset: index * 12 });
  if (id) params.set('focus', id);
  const result = await request(`/api/projects/${encodeURIComponent(state.project.id)}/briefing?${params}`);
  return { items: result.items, first: result.offset, page: index,
    pages: Math.max(1, Math.ceil(result.total / 12)), total: result.total };
}
function folderTile(group, subtitle = '') {
  const isSeries = Boolean(group.seriesChildren);
  const count = group.count ?? graphIndex().counts.get(group.id) ?? 0;
  const size = isSeries ? `${group.seriesChildren.length} folders · ${group.cardCount} cards`
    : `${count} ${count === 1 ? 'card' : 'cards'}`;
  return `<button class="folder-tile" data-action="${isSeries ? 'peek-series' : 'peek-group'}" data-id="${escape(group.id)}" data-title="${escape(group.title)}">
    ${icon(isSeries ? 'layers' : 'folder')}<strong>${escape(group.title)}</strong><small>${size}</small>
    ${subtitle ? `<span class="folder-example">${escape(subtitle)}</span>` : ''}
  </button>`;
}
function showFolderSeries(id) {
  const entry = graphIndex().folderView.series.get(id);
  if (!entry) return;
  const page = contentPage(entry.seriesChildren, id, 'folder-series', 12);
  const cardsByFolder = new Map();
  for (const card of activeNodes()) {
    const selected = cardsByFolder.get(card.group_id);
    if (!selected || number(selected.number) < number(card.number)) cardsByFolder.set(card.group_id, card);
  }
  const tiles = page.items.map(group => {
    const card = cardsByFolder.get(group.id);
    return folderTile(group, card ? titleText(card) : '');
  }).join('');
  modal(entry.title, `<div class="folder-options">
    <button class="button" data-action="browse-folders">${icon('chevron-left')}All folders</button>
    <span>${entry.seriesChildren.length} folders · ${entry.cardCount} cards</span>
    <button class="button" data-action="locate-folder" data-id="${escape(id)}">Locate on canvas</button>
  </div><div class="folder-browser">${tiles}</div>${pageControls(page, id, 'folder-series')}`);
  $('#modal').classList.add('folder-modal');
  $('#modal').dataset.folderSeries = id;
}
async function showFolders() {
  const projectId = state.project?.id;
  const generation = state.modalGeneration;
  const dialogWasOpen = $('#modal').open;
  if (!projectId) return;
  try {
    const page = isScopedCanvas() ? await canvasFolderPage() : contentPage(graphIndex().folderView.entries, 'folders', 'folders', 12);
    if (state.project?.id !== projectId || generation !== state.modalGeneration || (dialogWasOpen && !$('#modal').open)) return;
    const switchPositions = !isScopedCanvas() && (graphIndex().folderPositions.size || graphIndex().aligned.size || state.savedFolderPositions) ?
      `<div class="folder-options"><button class="button" data-action="folder-positions">${state.savedFolderPositions ? 'Align canvas' : 'Show saved layout'}</button></div>` : '';
    modal('Folders', `${switchPositions}<div class="folder-browser">${page.items.map(group => folderTile(group)).join('') || '<p class="empty-message">This workspace has no folders.</p>'}</div>${pageControls(page, 'folders', 'folders')}`);
    $('#modal').classList.add('folder-modal');
    $('#modal').dataset.folderBrowser = 'true';
  } catch (error) { toast(error.message, true); }
}
async function folderRoutePage(id, side) {
  const section = `folder-${side}`;
  if (!isScopedCanvas()) {
    const connections = graphIndex().byFolder.get(id);
    const routes = [...(connections?.[side].values() || [])].sort((a, b) => b.count - a.count || String(a.title || "").localeCompare(String(b.title || "")));
    return contentPage(routes, id, section, 6);
  }
  const index = state.contentPages.get(`${state.project.id}:${id}:${section}`) || 0;
  const params = new URLSearchParams({ section: 'folder_routes', focus: id, offset: index * 12,
    direction: side === 'inputs' ? 'Input' : 'Output' });
  const result = await request(`/api/projects/${encodeURIComponent(state.project.id)}/briefing?${params}`);
  return { items: result.items, first: result.offset, page: index,
    pages: Math.max(1, Math.ceil(result.total / 12)), total: result.total };
}
function folderRouteColumn(page, id, side) {
  const incoming = side === 'inputs';
  const label = incoming ? 'Incoming' : 'Outgoing';
  return `<section class="folder-routes folder-routes-${side}" aria-label="${label}">
    <h3>${label}${page.total ? ` <span>${page.total}</span>` : ''}</h3>
    ${page.items.map(route => `<button class="folder-route" data-action="${route.folder ? 'peek-group' : 'folder-neighbor'}" data-id="${escape(route.id)}" data-title="${escape(route.title)}">
      <strong>${escape(route.title || 'Untitled')}</strong>
      ${route.labels?.length ? `<span>${escape(route.labels.join(' · '))}</span>` : ''}
      <small>${route.count} ${route.count === 1 ? 'connection' : 'connections'}</small>
    </button>`).join('') || '<p class="empty-message">None</p>'}
    ${pageControls(page, id, `folder-${side}`)}
  </section>`;
}
async function showGroupPeek(id, title = '') {
  const projectId = state.project?.id;
  const generation = state.modalGeneration;
  const dialogWasOpen = $('#modal').open;
  const group = graphIndex().groups.get(id);
  if (!group && !isScopedCanvas()) return;
  try {
    const [page, inputs, outputs] = await Promise.all([
      group ? contentPage(activeNodes().filter(node => node.group_id === id), id, 'group', 12) : canvasFolderPage(id),
      folderRoutePage(id, 'inputs'), folderRoutePage(id, 'outputs'),
    ]);
    if (state.project?.id !== projectId || generation !== state.modalGeneration || (dialogWasOpen && !$('#modal').open)) return;
    const label = group?.title || title || 'Folder';
    const series = graphIndex().folderView.byMember.get(id);
    const parent = series ? `data-action="peek-series" data-id="${escape(series.id)}"` : 'data-action="browse-folders"';
    const actions = series ? `<button class="button" data-action="edit-group" data-id="${escape(id)}">Edit folder</button>
      <button class="button" data-action="toggle-group" data-id="${escape(id)}">Expand on canvas</button>` : '';

    const cards = page.items.map(node => `<button class="peek-card" data-action="${group ? 'peek-node' : 'folder-neighbor'}" data-id="${escape(node.id)}"><span class="peek-number">#${escape(node.number || node.id)}</span><strong>${escape(titleText(node))}</strong><span>${escape((node.change_summary || node.body || node.summary || '').slice(0, 180))}</span></button>`).join('');
    modal(label, `<div class="folder-options"><button class="button" ${parent}>${icon('chevron-left')}${series ? escape(series.title) : 'All folders'}</button><span>${page.total} ${page.total === 1 ? 'card' : 'cards'}</span>${actions}${group && !series ? `<button class="button" data-action="locate-folder" data-id="${escape(id)}">Locate on canvas</button>` : ''}</div>
      <div class="folder-neighborhood">
        ${folderRouteColumn(inputs, id, 'inputs')}
        <section class="folder-members" aria-label="Folder cards"><div class="group-peek-list">${cards || '<p class="empty-message">This folder has no cards.</p>'}</div>${pageControls(page, id, 'group')}</section>
        ${folderRouteColumn(outputs, id, 'outputs')}
      </div>`);
    $('#modal').classList.add('folder-modal');
    $('#modal').dataset.peekGroupId = id;
    $('#modal').dataset.peekGroupTitle = label;
  } catch (error) { toast(error.message, true); }
}
function showNodePeek(id, recordVisit = true) {
  const node = nodeById(id);
  if (!node) return;
  if (recordVisit) visitNode(id);
  if (graphIndex().tree.primary?.id === id) { modal('Project tree', projectTreeHTML()); return; }
  const metrics = cardMetrics(node.metrics || []);
  modal(nodeLabel(node), `${node.group_id ? `<button class="text-tool" data-action="peek-group" data-id="${escape(node.group_id)}">${icon('chevron-left')}Back to folder</button>` : ''}
    ${canvasPreview(node)}
    ${timestampDetails(node)}
    ${nodeQuestionPrompt(node)}
    ${node.body || node.change_summary ? `<div class="markdown-body peek-narrative">${nodeMarkdown(node, node.body || node.change_summary)}</div>` : ''}
    ${metrics.length ? `<div class="metrics">${metrics.map(metricHTML).join('')}</div>` : ''}
    ${primaryImage(node, true)}${tableHTML(node, true)}
    <div class="node-fields">${nodeFields(node, false)}${nodeFields(node, true)}</div>
    ${nodeLinks(node, true)}${nodeAttachments(node)}${cardFeedback(node)}`);
  $('#modal').classList.add('record-modal');
  $('#modal').dataset.peekNodeId = id;
}
function createNodeForm(type = 'card') {
  if (isScopedCanvas()) { toast('Add your guidance through a card’s comments or questions.'); return; }
  if (!state.project) { newProjectForm(); return; }
  closePopover();
  if (type === 'file') { state.attachmentTarget = { nodeId: null, projectId: state.project.id }; $('#file-input').click(); return; }
  state.newCardFiles = [];
  modal('New card', `
    <form data-form="create-node" data-type="card">
      <label class="field"><span>Your contribution</span><textarea name="body" placeholder="An idea, a question, something to investigate…" rows="5" autofocus></textarea></label>
      <label class="field"><span>Link</span><input name="url" type="url" placeholder="Optional source or reference"></label>
      <label class="contribution-files">${icon('upload')}<span>Add files or images</span><input id="contribution-files" type="file" multiple></label><div id="contribution-file-list" class="contribution-file-list"></div>
      <div class="form-actions"><button class="button" type="button" data-action="close-modal">Cancel</button><button class="button primary" type="submit">Add card</button></div>
    </form>`);
}
function createGroupForm() {
  if (isScopedCanvas()) { toast('Add your guidance through a card’s comments or questions.'); return; }
  modal('A new research direction', `<form data-form="create-group"><label class="field"><span>Group name</span><input name="title" placeholder="e.g. Robustness & generalization" required autofocus></label><label class="field"><span>Color</span><select name="color"><option value="sage">Sage</option><option value="terracotta">Terracotta</option><option value="blue">Slate</option></select></label><p class="field-help">${state.selection.size > 1 ? `${state.selection.size} selected cards will be added to this group.` : 'Drag cards into the group to add them, and out to ungroup them.'}</p><div class="form-actions"><button class="button primary" type="submit">Create group</button></div></form>`);
}
function editGroupForm(id) {
  const group = graphIndex().groups.get(id);
  if (!group) return;
  modal('Edit group', `<form data-form="edit-group" data-id="${escape(id)}" data-revision="${number(group.revision, 1)}">
    <label class="field"><span>Group name</span><input name="title" value="${escape(group.title)}" required autofocus></label>
    <label class="field"><span>Color</span><select name="color">${['sage', 'terracotta', 'blue'].map(color => `<option value="${color}" ${group.color === color ? 'selected' : ''}>${color[0].toUpperCase() + color.slice(1)}</option>`).join('')}</select></label>
    <div class="form-actions"><button class="button" type="button" data-action="delete-group" data-id="${escape(id)}" data-revision="${number(group.revision, 1)}">${icon('trash')}Delete group</button><button class="button primary" type="submit">Save group</button></div>
  </form>`);
}
function setGroupCollapsed(group, collapsed) {
  return dispatch('group.update', { id: group.id, collapsed, collect_enclosed: !collapsed }, { expectedRevision: group.revision, render: false });
}
function startConnection(id, anchor = null) {
  if (isScopedCanvas()) return;
  closePopover();
  state.reconnecting = null;
  state.selectedEdge = null;
  state.hoveredEdge = null;
  state.connecting = id;
  state.connectionAnchor = anchor;
  renderGraph();
}
function cancelConnection() {
  const drag = state.drag;
  if (['connection', 'connection-target', 'edge-endpoint'].includes(drag?.type)) {
    state.drag = null;
    cancelPointerFrame();
    if ($('#canvas').hasPointerCapture(drag.pointerId)) $('#canvas').releasePointerCapture(drag.pointerId);
  }
  state.connecting = null;
  state.connectionAnchor = null;
  state.reconnecting = null;
  $('#connection-preview').setAttribute('hidden', '');
  if (!settleCanvasChanges({ forceCanvas: true })) renderGraph();
}
function startReconnection(edgeId, endpoint) {
  if (isScopedCanvas()) return false;
  const edge = graphIndex().edges.find(item => item.id === edgeId);
  if (!edge || !['source', 'target'].includes(endpoint)) return false;
  const source = connectionBox(edge.source), target = connectionBox(edge.target);
  if (!source || !target) return false;
  const presented = { ...edge, ...state.edgeAnchors?.get(edgeId) };
  const route = routeConnection(source, target, [], presented, [], true);
  const fixedEnd = endpoint === 'source' ? 'target' : 'source';
  const fixedPoint = endpoint === 'source' ? route.end : route.start;
  closePopover();
  state.selectedEdge = edgeId;
  state.reconnecting = { edgeId, endpoint, originalNodeId: edge[endpoint], revision: number(edge.revision, 1), projectId: state.project.id };
  state.connecting = edge[fixedEnd];
  state.connectionAnchor = presented[`${fixedEnd}_anchor`] || { side: fixedPoint.side, offset: .5 };
  renderGraph();
  return true;
}
async function chooseConnectionTarget(nodeId, anchor = null) {
  if (!state.connecting || nodeId === state.connecting) return;
  const reconnecting = state.reconnecting;
  if (!reconnecting) { connectionForm(state.connecting, nodeId, anchor); return; }
  if (state.project?.id !== reconnecting.projectId || nodeId === reconnecting.originalNodeId) { cancelConnection(); return; }
  const patch = { id: reconnecting.edgeId, [reconnecting.endpoint]: nodeId };
  if (anchor) patch[`${reconnecting.endpoint}_anchor`] = anchor;
  state.connecting = null;
  state.connectionAnchor = null;
  state.reconnecting = null;
  if (!settleCanvasChanges({ forceCanvas: true })) renderGraph();
  try { await dispatch('edge.update', patch, { projectId: reconnecting.projectId, expectedRevision: reconnecting.revision }); }
  catch { /* The action path reports conflicts and reloads the saved edge. */ }
}
async function finishEndpointDrop(clientX, clientY) {
  const reconnecting = state.reconnecting;
  const elements = document.elementsFromPoint(clientX, clientY);
  const surface = elements[0];
  if (!reconnecting || state.project?.id !== reconnecting.projectId || !surface?.closest('#canvas')) { cancelConnection(); return; }
  if (surface.closest('.graph-group.collapsed,.group-header,.group-resize')) { cancelConnection(); return; }
  const target = elements.map(element => element.closest('.node')).find(Boolean);
  if (target) {
    const nodeId = target.dataset.nodeId;
    if ([state.connecting, reconnecting.originalNodeId].includes(nodeId)) { cancelConnection(); return; }
    await chooseConnectionTarget(nodeId, nearestAnchor(connectionBox(nodeId), screenToWorld(clientX, clientY)));
    return;
  }
  if (surface.closest('button,a,input,textarea,select,[data-action]')) { cancelConnection(); return; }
  state.selectedEdge = null;
  state.hoveredEdge = null;
  cancelConnection();
  try { await dispatch('edge.delete', { id: reconnecting.edgeId }, { projectId: reconnecting.projectId, expectedRevision: reconnecting.revision }); }
  catch { /* Conflicts retain the saved edge and use the shared action feedback. */ }
}
function connectionForm(source, target, targetAnchor = null) {
  const sourceAnchor = state.connectionAnchor;
  state.connecting = null;
  state.connectionAnchor = null;
  renderGraph();
  const first = nodeById(source), second = nodeById(target);
  const anchors = { source: sourceAnchor, target: targetAnchor };
  modal('Connect cards', `
    <form data-form="create-edge" data-source="${escape(source)}" data-target="${escape(target)}"
          data-anchors="${escape(JSON.stringify(anchors))}">
      <div class="connection-direction"><strong>${escape(first?.title)}</strong>${icon('arrow-right')}<strong>${escape(second?.title)}</strong></div>
      <label class="field"><span>Relationship</span><select name="relation">
        <option value="guidance">Guidance · informs the target</option>
        <option value="input">Input · supplies the target</option>
        <option value="ancestry">Ancestry · target derives from source</option>
        <option value="evidence">Evidence · supports or challenges the target</option>
      </select></label>
      <label class="field"><span>Label</span><input name="label" placeholder="Optional description" maxlength="120"></label>
      <label class="check-field"><input type="checkbox" name="proposed">Proposed connection</label>
      <div class="form-actions"><button class="button" type="button" data-action="close-modal">Cancel</button><button class="button primary" type="submit">Connect</button></div>
    </form>`);
}
function populatedField(node, kind) {
  const sections = {
    summary: node.change_summary || node.body,
    metrics: node.metrics?.length, progress: node.progress?.total, table: node.table?.rows?.length,
    image: node.preview_url || node.image_url || node.attachments?.some(file => attachmentImage(file)),
    attachments: node.attachments?.length, links: node.url || node.links?.length,
    discussion: node.comments?.length, status: node.status, execution: node.host_id,
    storage: Array.isArray(node.paths) ? node.paths.length : node.paths && Object.keys(node.paths).length,
  };
  return Boolean(sections[kind] || node.fields?.some(field => {
    const matches = field.kind === kind || (kind === 'storage' && /^(?:\/|[A-Za-z]:[\\/]|~\/)/.test(String(field.value)));
    return matches && field.value !== undefined && field.value !== null && field.value !== '';
  }));
}
function applicationInfoContent(info) {
  if (!info) return '<p class="empty-message">Application information could not be loaded. Reopen settings to retry.</p>';
  const backend = info.backend || {};
  const rows = [
    { label: 'Version', value: info.version },
    { label: 'Runtime', value: [backend.language, backend.python_version].filter(Boolean).join(' ') },
    { label: 'HTTP server', value: backend.http },
    { label: 'Database', value: [backend.database, backend.sqlite_version].filter(Boolean).join(' ') },
    { label: 'Skills', value: numeric(info.skill_count) ? String(info.skill_count) : 'Unavailable' },
    { label: 'Access', value: info.local_only ? 'This computer' : null },
  ].filter(row => row.value);
  const paths = [
    { label: 'Application', value: info.paths?.application_root },
    { label: 'Project', value: info.paths?.project_root },
    { label: 'Local data', value: info.paths?.runtime_dir },
  ].filter(row => row.value);
  const field = row => `<div class="node-field"><span>${escape(row.label)}</span><strong title="${escape(row.value)}">${escape(row.value)}</strong></div>`;
  return `<div class="settings-info-heading"><h3>${escape(info.name || 'Autoresearch')}</h3></div>
    <div class="node-fields">${rows.map(field).join('')}</div>
    <div class="node-fields settings-info-paths">${paths.map(field).join('')}</div>`;
}
async function settingsForm() {
  const project = state.project;
  if (!project) { newProjectForm(); return; }
  const generation = state.modalGeneration;
  let applicationInfo = null;
  try {
    const [catalog, info] = await Promise.allSettled([request('/api/field-catalog'), request('/api/info')]);
    if (state.project?.id !== project.id || generation !== state.modalGeneration) return;
    if (catalog.status === 'rejected') throw catalog.reason;
    state.fieldCatalog = catalog.value.fields || [];
    if (info.status === 'fulfilled') applicationInfo = info.value;
  } catch (error) { toast(error.message, true); return; }
  const settings = project.settings || {};
  modal('Workspace settings', `<form data-form="settings" data-project="${escape(project.id)}">
    <div class="settings-tabs" role="tablist" aria-label="Settings sections">
      <button type="button" role="tab" aria-selected="true" class="active" data-action="settings-tab" data-tab="general">General</button>
      <button type="button" role="tab" aria-selected="false" data-action="settings-tab" data-tab="nodes">Nodes</button>
      <button type="button" role="tab" aria-selected="false" data-action="settings-tab" data-tab="info">Info</button>
    </div>
    <section class="settings-section" data-settings-section="general">
      <label class="field"><span>Project name</span><input name="name" value="${escape(project.name)}" required maxlength="250"></label>
      <div class="settings-pair">
        <label class="field"><span>Project type</span><select name="kind">${['research', 'competition', 'application'].map(kind => `<option value="${kind}" ${project.kind === kind ? 'selected' : ''}>${kind[0].toUpperCase() + kind.slice(1)}</option>`).join('')}</select></label>
        <label class="field"><span>New card size</span><select name="default_node_size">${['compact', 'medium', 'large'].map(size => `<option value="${size}" ${(settings.default_node_size || 'medium') === size ? 'selected' : ''}>${size[0].toUpperCase() + size.slice(1)}</option>`).join('')}</select></label>
      </div>
      <label class="field"><span>Project direction</span><textarea name="description" rows="2">${escape(project.description || '')}</textarea></label>
      <label class="field"><span>Preferred working language</span><input name="language" value="${escape(settings.language || 'English')}" placeholder="Type your preferred language"></label>
      <label class="check-field"><input type="checkbox" name="reduce_motion" ${settings.reduce_motion ? 'checked' : ''}>Reduce animations</label>
      <label class="check-field optimization-setting"><input type="checkbox" name="codebase_optimization_enabled" ${settings.codebase_optimization_enabled ? 'checked' : ''} ${!project.adoption?.initial_graph_ready && !settings.codebase_optimization_enabled ? 'disabled' : ''}>Allow codebase restructuring and optimization</label>
      <p class="field-help">${project.adoption?.initial_graph_ready ? 'The agent may apply structural code improvements when this preference is enabled.' : 'Available after the agent has organized the initial project graph.'}</p>
    </section>
    <section class="settings-section" data-settings-section="nodes" hidden>
      <p class="settings-intro">Choose the information shown on cards. Each field appears when it has content.</p>
      <div class="field-catalog">${state.fieldCatalog.map(field => {
        const count = activeNodes().filter(node => populatedField(node, field.kind)).length;
        return `<label class="field-toggle ${count ? '' : 'unpopulated'}">
          <span><strong>${escape(field.label)}</strong>${field.description ? `<small>${escape(field.description)}</small>` : ''}<small>${count ? `${count} card${count === 1 ? '' : 's'}` : 'Available when populated'}</small></span>
          <input type="checkbox" name="field:${escape(field.kind)}" ${fieldVisible(field.kind) ? 'checked' : ''} aria-label="Show ${escape(field.label)}">
        </label>`;
      }).join('')}</div>
    </section>
    <section class="settings-section" data-settings-section="info" hidden>${applicationInfoContent(applicationInfo)}</section>
    <div class="form-actions"><button class="button" type="button" data-action="close-modal" data-settings-close>Cancel</button><button class="button primary" type="submit" data-settings-save>Save preferences</button></div>
  </form>`);
  $('#modal').classList.add('settings-modal');
}
function searchForm() {
  modal('Search workspace', '<input id="search-input" class="search-input" placeholder="Search ideas, experiments, and references…" aria-label="Search workspace" autofocus><div id="search-results" class="search-results"></div>');
  renderSearch('');
}
async function renderSearch(query) {
  const projectId = state.project?.id;
  const area = $('#search-results');
  if (!projectId || !area) return;
  const normalized = query.toLowerCase().trim();
  let results;
  if (isScopedCanvas() && normalized) {
    const params = new URLSearchParams({ q: normalized.slice(0, 1000), limit: '30' });
    try {
      const result = await request(`/api/projects/${encodeURIComponent(projectId)}/nodes/search?${params}`);
      if (state.project?.id !== projectId || area !== $('#search-results') || query !== $('#search-input')?.value) return;
      results = result.nodes || [];
    } catch (error) {
      if (area === $('#search-results') && query === $('#search-input')?.value) area.textContent = error.message;
      return;
    }
  } else {
    results = activeNodes().filter(node => !graphIndex().tree.aliases.has(node.id) && `${nodeLabel(node)} ${node.body} ${(node.tags || []).join(' ')} ${(node.fields || []).map(field => `${field.label} ${field.value}`).join(' ')}`.toLowerCase().includes(normalized));
  }
  area.innerHTML = results.length ? results.slice(0, 30).map(node => `<button class="search-result" data-action="search-result" data-id="${escape(node.id)}">${icon(types[node.type]?.icon || 'note')}<span>${escape(nodeLabel(node))}<small>${escape([node.type, node.status].filter(Boolean).join(' · '))}</small></span></button>`).join('') : '<p class="empty-message">No matching cards yet.</p>';
}
function projectMenu() {
  $('#project-switcher').setAttribute('aria-expanded', 'true');
  showPopover(`<div class="menu-label">Your workspaces</div>${state.projects.map(project => `<button class="menu-item ${project.id === state.project?.id ? 'active' : ''}" data-action="select-project" data-id="${escape(project.id)}">${icon(project.kind === 'application' ? 'layers' : project.kind === 'competition' ? 'activity' : 'experiment')}<span>${escape(project.name)}<span class="menu-description">${escape(project.kind)}${project.demo ? ' · demo workspace' : ''}</span></span>${project.id === state.project?.id ? `<span class="menu-trailing">${icon('check')}</span>` : ''}</button>`).join('')}<div class="menu-divider"></div><button class="menu-item" data-action="new-project">${icon('plus')}New local workspace</button>`, $('#project-switcher'));
}
function newProjectForm() {
  modal('A new workspace', `<form data-form="new-project"><label class="field"><span>Project name</span><input name="name" required autofocus placeholder="What are we working on?"></label><label class="field"><span>Project type</span><select name="kind"><option value="research">Research</option><option value="competition">Competition</option><option value="application">Application</option></select></label><label class="field"><span>Objective</span><textarea name="description" placeholder="What would a useful outcome look like?"></textarea></label><p class="field-help">This workspace is stored in the current local instance.</p><div class="form-actions"><button class="button primary" type="submit">Create workspace</button></div></form>`);
}
function confirmation(title, message, action, id, options = {}) {
  const label = options.label || (title.startsWith('Reset') ? 'Reset demo' : 'Archive card');
  modal(title, `<p class="modal-description">${escape(message)}</p><div class="form-actions"><button class="button" data-action="close-modal">Cancel</button><button class="button primary" data-action="${escape(action)}" data-id="${escape(id)}" data-project="${escape(state.project.id)}" ${options.revision !== undefined ? `data-revision="${number(options.revision, 1)}"` : ''}>${escape(label)}</button></div>`);
}

function skillCatalog(query = '') {
  const normalized = query.trim().toLowerCase();
  const skills = (state.skills?.skills || []).filter(skill => /\.md$/i.test(skill.entrypoint || '') && `${skill.name} ${skill.description} ${skill.source}`.toLowerCase().includes(normalized));
  return skills.length ? skills.map(skill => `<button class="skill-catalog-entry ${state.skillPath === skill.entrypoint ? 'active' : ''}" data-action="skill-open" data-path="${escape(skill.entrypoint)}">
    <strong>${escape(skill.name)}</strong>${skill.description ? `<span>${escape(skill.description)}</span>` : ''}${skill.source && skill.source !== 'skills' ? `<small>${escape(skill.source)}</small>` : ''}
  </button>`).join('') : '<p class="empty-message">No matching skills.</p>';
}
async function openSkills() {
  modal('Skills', '<p class="empty-message">Loading the local skill library…</p>');
  const generation = state.modalGeneration;
  $('#modal').classList.add('skills-modal');
  try {
    state.skills = await request('/api/skills');
    if (generation !== state.modalGeneration || !$('#modal').open) return;
    $('#modal .modal-body').innerHTML = `
      <div class="skills-browser">
        <aside class="skills-tree-panel"><label class="resource-search">${icon('search')}<input id="skill-search" placeholder="Find a skill…" aria-label="Search skills"></label><div id="skills-tree">${skillCatalog()}</div></aside>
        <section class="skill-document"><div id="skill-document-toolbar"></div><div id="skill-document-content" class="markdown-body"><p class="empty-message">Choose a skill to read its instructions.</p></div></section>
      </div>`;
    const first = state.skillPath || state.skills.skills?.[0]?.entrypoint;
    if (first) await openSkillFile(first);
  } catch (error) {
    if (generation === state.modalGeneration && $('#modal').open) $('#modal .modal-body').innerHTML = `<p class="empty-message">${escape(error.message)}</p>`;
  }
}
async function openSkillFile(path) {
  const generation = ++state.skillGeneration;
  const modalGeneration = state.modalGeneration;
  const result = await request(`/api/skills/file?${new URLSearchParams({ path })}`);
  if (generation !== state.skillGeneration || modalGeneration !== state.modalGeneration || !$('#modal').open || !$('#modal').classList.contains('skills-modal')) return;
  state.skillPath = result.path;
  state.skillDocument = result;
  state.skillSource = false;
  $('#skills-tree').innerHTML = skillCatalog($('#skill-search')?.value || '');
  renderSkillDocument();
}
function renderSkillDocument() {
  const file = state.skillDocument;
  if (!file) return;
  const markdown = /\.md$/i.test(file.name);
  const skill = state.skills?.skills?.find(item => item.entrypoint === file.path);
  $('#skill-document-toolbar').innerHTML = `
    <div class="skill-file-heading" title="${escape(file.path)}"><strong>${escape(skill?.name || file.name)}</strong></div>
    <div>${markdown ? `<button class="button" data-action="skill-source">${state.skillSource ? 'Read' : 'Source'}</button>` : ''}<button class="icon-button" data-action="skill-copy" title="Copy file contents" aria-label="Copy file contents">${icon('copy')}</button></div>`;
  const content = $('#skill-document-content');
  const readable = file.content.replace(/^\uFEFF?---\r?\n[\s\S]*?\r?\n---(?:\r?\n|$)/, '');
  content.innerHTML = markdown && !state.skillSource ? renderMarkdown(readable, { basePath: file.path }) : `<pre class="source-view"><code>${escape(file.content)}</code></pre>`;
  content.scrollTop = 0;
}
function previewImage(url, name, nodeId) {
  const local = localMediaURL(url);
  if (!local) return;
  modal(name || 'Image', `<img class="image-viewer" src="${escape(local)}" alt="${escape(name || 'Attachment')}">`, { media: true, nodeId });
  if (nodeId) $('#modal').dataset.nodeId = nodeId;
}

async function openEvidence(nodeId, value, label, recordedPath = false) {
  const projectId = state.project.id;
  const url = recordedPath ? null : evidenceURL(value);
  if (!recordedPath && (!url || !isLocalEvidence(url))) return;
  const name = label || 'Evidence';
  const projectArtifact = path => `/api/projects/${encodeURIComponent(projectId)}/artifact-preview?${new URLSearchParams({ path })}`;
  const candidates = [];
  if (recordedPath) {
    candidates.push(projectArtifact(value));
  } else if (url.pathname.startsWith(`/files/${encodeURIComponent(projectId)}/`)) {
    const owner = activeNodes().find(node => node.attachments?.some(file => evidenceURL(file.url)?.pathname === url.pathname));
    const file = owner?.attachments.find(item => evidenceURL(item.url)?.pathname === url.pathname);
    if (file) return viewAttachment(owner.id, file.id);
  } else if (url.origin === location.origin && url.pathname.startsWith('/demo-assets/')) {
    candidates.push(url.href);
  } else if ((url.protocol === 'file:' && !url.hostname) || url.origin === location.origin) {
    let path = url.pathname;
    try { path = decodeURIComponent(path); } catch { /* Preserve literal percent characters in old references. */ }
    if (url.protocol === 'file:' || value.startsWith('/')) candidates.push(projectArtifact(path));
    if (url.protocol !== 'file:') candidates.push(projectArtifact(path.slice(1)));
  }

  const unavailable = `<p class="field-help">Ask the agent to add this evidence to the card for an in-canvas preview.</p><code class="full-path">${escape(value)}</code>
    <div class="form-actions"><button class="button" data-action="request-evidence-preview" data-id="${escape(nodeId)}" data-url="${escape(value)}" data-label="${escape(name)}">${icon('message')}Ask for preview</button></div>`;
  if (!candidates.length) { modal(name, unavailable); return; }
  modal(name, '<p class="field-help">Opening preview…</p>', { media: true, nodeId });
  const generation = state.modalGeneration;
  let body = unavailable;
  try {
    for (const preview of candidates) {
      const response = await fetch(preview, { method: 'HEAD' });
      if (!response.ok) continue;
      const type = response.headers.get('Content-Type')?.split(';')[0];
      if (['image/png', 'image/jpeg', 'image/webp', 'image/gif'].includes(type)) {
        body = `<img class="image-viewer" src="${escape(preview)}" alt="${escape(name)}">`;
      } else if (type === 'application/pdf') {
        body = `<iframe class="pdf-viewer" src="${escape(preview)}" title="${escape(name)}"></iframe>`;
      } else if (type?.startsWith('text/') && number(response.headers.get('Content-Length')) <= 1024 * 1024) {
        const content = await fetch(preview);
        if (content.ok) body = `<pre class="text-file-preview">${escape(await content.text())}</pre>`;
      }
      break;
    }
  } catch { /* The card can request an attached edition if the original is unavailable. */ }
  if ($('#modal').open && state.modalGeneration === generation && state.project.id === projectId) {
    $('#modal .modal-body').innerHTML = body;
  }
}

async function viewAttachment(nodeId, fileId) {
  const node = nodeById(nodeId);
  const file = node?.attachments?.find(item => item.id === fileId) || node?.attachments?.[0];
  if (!file) return;
  const generation = (state.attachmentGeneration || 0) + 1;
  state.attachmentGeneration = generation;
  const url = localMediaURL(file.url);
  const preview = attachmentImage(file);
  const body = preview ? `<img class="image-viewer" src="${escape(preview)}" alt="${escape(file.name)}">`
    : file.mime === 'application/pdf' && url ? `<iframe class="pdf-viewer" src="${escape(url)}" title="${escape(file.name)}"></iframe>`
    : `<div class="file-preview-placeholder">${icon('file')}<strong>${escape(file.name)}</strong><span>${escape(file.mime || 'File')} · ${bytes(file.size)}</span></div>`;
  modal(file.name, `<div class="attachment-viewer" data-node-id="${escape(node.id)}" data-file-id="${escape(file.id)}">
    <div id="attachment-viewer-content">${body}</div>
    <div class="attachment-viewer-tools">
      ${url ? `<a class="button" href="${escape(url)}" download="${escape(file.name)}">${icon('download')}Download</a>` : ''}
      ${!preview ? `<button class="button" data-action="request-preview" data-id="${escape(node.id)}" data-file="${escape(file.id)}" ${file.preview_status === 'pending' ? 'disabled' : ''}>${icon('image')}${file.preview_status === 'pending' ? 'Preview requested' : 'Ask agent for preview'}</button>` : ''}
      <button class="icon-button" data-action="remove-attachment" data-id="${escape(node.id)}" data-file="${escape(file.id)}" title="Remove attachment" aria-label="Remove attachment">${icon('trash')}</button>
    </div>
    <div class="attachment-gallery">${node.attachments.map(item => `<button class="${item.id === file.id ? 'active' : ''}" data-action="view-attachment" data-id="${escape(node.id)}" data-file="${escape(item.id)}" title="${escape(item.name)}">${attachmentImage(item) ? `<img src="${escape(attachmentImage(item))}" alt="${escape(item.name)}">` : icon('file')}<span>${escape(item.name)}</span></button>`).join('')}</div>
  </div>`, { media: true, nodeId });
  $('#modal').dataset.nodeId = node.id;
  if (['text/plain', 'text/csv'].includes(file.mime) && url && file.size <= 1024 * 1024) {
    try {
      const response = await fetch(url);
      if (!response.ok) throw new Error('Could not load this file.');
      const text = await response.text();
      if (generation === state.attachmentGeneration && $('#attachment-viewer-content')) $('#attachment-viewer-content').innerHTML = `<pre class="text-file-preview">${escape(text)}</pre>`;
    } catch (error) { toast(error.message, true); }
  }
}
async function importWorkspace(file) {
  if (!file) return;
  const button = $('#import-button');
  const navigation = state.selectionGeneration;
  const modalGeneration = state.modalGeneration;
  button.disabled = true;
  captureDrawerDraft();
  try {
    const result = await request('/api/projects/import?receipt=1', { method: 'POST', body: file, headers: { 'Content-Type': 'application/zip' } });
    const projects = await request('/api/projects');
    state.projects = projects.projects || [];
    const contextCurrent = navigation === state.selectionGeneration && modalGeneration === state.modalGeneration && !$('#modal').open;
    if (contextCurrent) await selectProject(result.project_id || (result.project || result).id);
    toast(contextCurrent ? 'Workspace imported.' : 'Workspace imported. Open it from the workspace menu.');
  } catch (error) { toast(error.message, true); }
  finally { button.disabled = false; }
}

async function uploadFiles(files, nodeId = null, point = null, projectId = state.project?.id) {
  if (isScopedCanvas()) { toast('Add your guidance through a card’s comments or questions.'); return files; }
  if (!projectId) return;
  const position = point || state.insertPosition || centerPoint();
  const insertion = state.insertPosition;
  const failed = [];
  for (let index = 0; index < files.length; index++) {
    const file = files[index];
    if (!file) continue;
    if (file.size > 32 * 1024 * 1024) { toast(`${file.name} exceeds the 32 MB attachment limit.`, true); failed.push(file); continue; }
    const query = new URLSearchParams({ filename: file.name || `clipboard-${Date.now()}.png`, x: String(Math.round(position.x + index * 35)), y: String(Math.round(position.y + index * 35)) });
    if (nodeId) query.set('node_id', nodeId);
    state.busy++;
    try {
      const result = await request(`/api/projects/${encodeURIComponent(projectId)}/attachments?${query}`, { method: 'POST', body: file, headers: { 'Content-Type': file.type || 'application/octet-stream' } });
      if (state.project.id === projectId) acceptProject(result);
      toast(`${file.name || 'Image'} saved in this workspace.`);
    } catch (error) { failed.push(file); toast(error.message, true); }
    finally { state.busy--; }
  }
  if (state.project?.id === projectId && state.insertPosition === insertion) state.insertPosition = null;
  return failed;
}
async function demoAction(action) {
  if (!state.project?.demo) return;
  const projectId = state.project.id;
  const button = action === 'step' ? $('#demo-step') : $('#demo-reset');
  captureDrawerDraft();
  button.disabled = true;
  state.busy++;
  try {
    const result = await request(`/api/projects/${encodeURIComponent(projectId)}/demo/${action}`, { method: 'POST', body: '{}' });
    if (action === 'reset') {
      for (const key of state.drafts.keys()) if (key.startsWith(`${projectId}:`)) state.drafts.delete(key);
      for (const key of state.quickDrafts.keys()) if (key.startsWith(`${projectId}:`)) state.quickDrafts.delete(key);
      for (const key of state.conflicts) if (key.startsWith(`${projectId}:`)) state.conflicts.delete(key);
      for (const key of state.replays.keys()) if (key.startsWith(`${projectId}:`)) state.replays.delete(key);
    }
    if (state.project.id !== projectId) return;
    state.dirty = false;
    if (action === 'reset') {
      clearCanvasPlacements();
      closeDrawer(); state.selection.clear(); state.selected = null;
      for (const key of state.drafts.keys()) if (key.startsWith(`${projectId}:`)) state.drafts.delete(key);
    }
    acceptProject(result, { forceDrawer: true });
    if (action === 'reset') fitGraph();
    toast(action === 'step' ? (state.project.id.endsWith('-evidence') ? 'Recorded playback advanced.' : 'Simulated demo advanced.') : 'Demo restored. The previous workspace is kept in local demo history.');
  } catch (error) { toast(error.message, true); }
  finally { state.busy--; button.disabled = false; }
}

// A single event path keeps controls working after graph and panel updates.
document.addEventListener('click', async event => {
  if (state.suppressClick > Date.now() && event.target.closest('#canvas')) return;
  const button = event.target.closest('[data-action]');
  if (!button) {
    if (!event.target.closest('#popover') && !event.target.closest('#add-button,#project-switcher,#recent-button')) closePopover();
    return;
  }
  const action = button.dataset.action, id = button.dataset.id;
  try {
    if (action === 'content-page') {
      captureDrawerDraft();
      state.contentPages.set(`${state.project.id}:${id}:${button.dataset.section}`, Math.max(0, number(button.dataset.page)));
      const peekNode = $('#modal').open && $('#modal').dataset.peekNodeId;
      const peekGroup = $('#modal').open && $('#modal').dataset.peekGroupId;
      if (peekNode) showNodePeek(peekNode, false);
      else if (peekGroup) await showGroupPeek(peekGroup, $('#modal').dataset.peekGroupTitle);
      else if ($('#modal').open && $('#modal').dataset.edgeBundle) showConnectionBundle($('#modal').dataset.edgeBundle);
      else if ($('#modal').open && $('#modal').dataset.folderSeries) showFolderSeries($('#modal').dataset.folderSeries);
      else if ($('#modal').open && $('#modal').dataset.folderBrowser) showFolders();
      else {
        const scroller = button.closest('.table-section')?.querySelector('.run-table-scroll');
        if (scroller) scroller.scrollTop = 0;
        renderGraph();
        if (state.drawer) renderDrawer();
      }
    }
    if (action === 'show-path') {
      const value = escape(button.dataset.value);
      const file = /\.(png|jpe?g|webp|gif|pdf|md|txt|log|[ct]sv|json)$/i.test(button.dataset.value);
      modal(button.dataset.label || 'Path', `<code class="full-path">${value}</code><div class="form-actions"><button class="button" data-action="copy-path" data-value="${value}">${icon('copy')}Copy path</button>${file ? `<button class="button primary" data-action="open-evidence" data-id="${escape(id)}" data-artifact-path="true" data-url="${value}" data-label="${escape(button.dataset.label)}">Preview file</button>` : ''}</div>`);
    }
    if (action === 'open-evidence') await openEvidence(id, button.dataset.url, button.dataset.label, button.dataset.artifactPath === 'true');
    if (action === 'request-evidence-preview') {
      button.disabled = true;
      try {
        await dispatch('comment.add', { node_id: id, body: `Please add an in-canvas preview for “${button.dataset.label}” (${button.dataset.url}).` });
        button.textContent = 'Preview requested';
      } catch (error) { button.disabled = false; throw error; }
    }
    if (action === 'search-canvas') searchForm();
    if (action === 'browse-storage') {
      await showStorage(button.dataset.mode, button.dataset.allHosts === 'true' ? null : button.dataset.host,
                        button.dataset.folder || '', button.dataset.cursor || '');
    }
    if (action === 'browse-folders') await showFolders();
    if (action === 'peek-series') showFolderSeries(id);
    if (action === 'folder-positions') switchFolderPositions();
    if (action === 'locate-folder') { $('#modal').close(); centerGroup(id); }
    if (action === 'folder-neighbor') {
      $('#modal').close();
      focusNode(id);
    }
    if (action === 'peek-group') await showGroupPeek(id, button.dataset.title);
    if (action === 'peek-node') showNodePeek(id);
    if (action === 'node-questions') {
      $('#modal').close();
      state.openQuestion = null;
      state.questionNodeId = id; state.selected = id; state.selection = new Set([id]);
      visitNode(id); renderGraph(); openDrawer('questions');
    }
    if (action === 'mark-inbox-read' || action === 'open-inbox-item') {
      const projectId = state.project.id;
      const item = state.inbox?.items.find(message => message.id === number(id));
      if (!item) return;
      button.disabled = true;
      try {
        if (action === 'open-inbox-item' && item.question_id) {
          const question = await loadOpenQuestion(item.question_id);
          if (state.project.id !== projectId) return;
          state.questionNodeId = item.node_id;
          state.contentPages.delete(`${projectId}:${nodeById(item.node_id)?.id || projectId}:questions`);
          if (acceptsQuestions(question)) openDrawer('questions');
        } else if (action === 'open-inbox-item' && item.node_id) {
          focusNode(item.node_id);
        }
        if (state.project.id === projectId) await markInboxRead(item.id);
      } finally { button.disabled = false; }
    }
    if (action === 'rate-node') {
      const key = `${state.project.id}:rating:${id}`;
      if (state.pendingForms.has(key)) return;
      state.pendingForms.add(key);
      const peekNode = $('#modal').open && $('#modal').dataset.peekNodeId;
      const projectId = state.project.id;
      try {
        await dispatch('node.rate', { id, rating: button.dataset.value }, { expectedRevision: number(button.dataset.revision) });
      } catch (error) {
        if (error.status === 409 && state.project.id === projectId) await refreshProject(true);
        throw error;
      } finally {
        state.pendingForms.delete(key);
        if (state.project.id === projectId && peekNode === id && $('#modal').open && $('#modal').dataset.peekNodeId === id) showNodePeek(id, false);
      }
    }
    if (action === 'settings-tab') {
      for (const tab of $('#modal').querySelectorAll('[data-action="settings-tab"]')) {
        const active = tab.dataset.tab === button.dataset.tab;
        tab.classList.toggle('active', active); tab.setAttribute('aria-selected', String(active));
      }
      for (const section of $('#modal').querySelectorAll('[data-settings-section]')) section.hidden = section.dataset.settingsSection !== button.dataset.tab;
      $('#modal [data-settings-save]').hidden = button.dataset.tab === 'info';
      $('#modal [data-settings-close]').textContent = button.dataset.tab === 'info' ? 'Close' : 'Cancel';
    }
    if (action === 'drawer-tab') openDrawer(button.dataset.tab);
    if (action === 'close-drawer') closeDrawer();
    if (action === 'close-modal') $('#modal').close();
    if (action === 'add-note') createNodeForm('card');
    if (action === 'create-node') createNodeForm(button.dataset.type);
    if (action === 'create-group') createGroupForm();
    if (action === 'edit-group') editGroupForm(id);
    if (action === 'delete-group') {
      confirmation('Delete this group?', 'The group container will be removed. Its cards will be kept on the canvas.', 'confirm-delete-group', id, { label: 'Delete group', revision: number(button.dataset.revision, 1) });
    }
    if (action === 'confirm-delete-group') {
      const generation = state.modalGeneration;
      await dispatch('group.delete', { id }, { projectId: button.dataset.project, expectedRevision: number(button.dataset.revision, 1) });
      if (generation === state.modalGeneration && button.isConnected) $('#modal').close();
      toast('Group deleted.');
    }
    if (action === 'focus-node') {
      closePopover();
      focusNode(id);
      if (button.dataset.inboxEvent) await markInboxRead(number(button.dataset.inboxEvent));
    }
    if (action === 'search-result') { $('#modal').close(); focusNode(id); }
    if (action === 'connect') {
      const anchor = button.dataset.side ? { side: button.dataset.side, offset: number(button.dataset.offset, .5) } : null;
      if (state.connecting && state.connecting !== id) await chooseConnectionTarget(id, anchor);
      else startConnection(id, anchor);
    }
    if (action === 'reconnect-edge') startReconnection(id, button.dataset.endpoint);
    if (action === 'toggle-replay') {
      const replay = replayState(nodeById(id));
      if (replay) {
        const key = `${state.project.id}:${id}`;
        state.replays.set(key, { ...state.replays.get(key), cursor: replay.cursor, playing: !replay.playing, started: Date.now() });
        renderGraph();
      }
    }
    if (action === 'cycle-size') {
      const node = nodeById(id);
      const sizes = { compact: { width: 270, height: 250 }, medium: { width: 330, height: 360 }, large: { width: 430, height: 510 } };
      const order = Object.keys(sizes);
      const size = order[(order.indexOf(node.size || 'medium') + 1) % order.length];
      await dispatch('node.update', { id, size, ...sizes[size] });
    }
    if (action === 'toggle-pause') {
      const paused = !nodeById(id).paused;
      await dispatch('node.set_paused', { id, paused });
      toast(paused ? 'Paused for future experiments.' : 'Available for future experiments.');
    }
    if (action === 'archive-node') {
      closePopover();
      confirmation('Archive this card?', 'The card leaves the canvas. Its research record and history remain stored locally.', 'confirm-archive', id);
    }
    if (action === 'confirm-archive') {
      $('#modal').close();
      state.selection.delete(id);
      if (state.selected === id) { state.selected = null; closeDrawer(); }
      await dispatch('node.archive', { id });
      toast('Card archived. Its history is preserved.');
    }
    if (action === 'confirm-reset') { $('#modal').close(); await demoAction('reset'); }
    if (action === 'toggle-group') {
      const group = state.project.groups.find(item => item.id === id);
      const projectId = state.project.id;
      const generation = state.selectionGeneration;
      const cameraAt = state.viewportChangedAt;
      const fromDialog = button.closest('#modal');
      const index = graphIndex();
      const from = index.folderView.byMember.get(id)?.id || id;
      const moved = index.folderPositions.has(id) || from !== id;
      if (index.emptyTiles.has(id)) {
        await dispatch('group.update', { id, collapsed: false, x: group.x, y: group.y }, { expectedRevision: group.revision, render: false });
      } else await setGroupCollapsed(group, !group.collapsed);
      if (state.project.id !== projectId || state.selectionGeneration !== generation) return;
      if (fromDialog && $('#modal').contains(button)) $('#modal').close();
      const layout = captureCanvasLayout();
      const updated = graphIndex();
      const target = updated.folderView.byMember.get(id) || updated.groups.get(id);
      if (state.viewportChangedAt === cameraAt && target && updated.canvasFolderIds.has(target.id) && (moved || updated.folderPositions.has(id) || target.id !== id)) {
        clearCameraGesture();
        state.viewport = groupViewport(target);
      }
      if (layout && !updated.groups.get(id)?.collapsed) {
        layout.opening = { id, from, members: new Set(updated.visible.filter(node => node.group_id === id).map(node => node.id)) };
      }
      renderAll({ layout });
    }
    if (action === 'edge-bundle') { $('#connection-tooltip').hidden = true; showConnectionBundle(id); }
    if (action === 'edge-menu') openEdgeMenu(id, { x: event.clientX, y: event.clientY });
    if (action === 'delete-edge') { closePopover(); await dispatch('edge.delete', { id }); }
    if (action === 'answer-question') {
      const projectId = state.project.id;
      const key = `${projectId}:question:${id}`;
      const peekNode = $('#modal').open && $('#modal').dataset.peekNodeId;
      const modalGeneration = state.modalGeneration;
      if (state.pendingForms.has(key)) return;
      state.pendingForms.add(key);
      captureDrawerDraft();
      state.drafts.set(key, { values: [['answer', button.dataset.answer]], revision: button.dataset.revision });
      try {
        await dispatch('question.answer', { id, answer: button.dataset.answer }, { expectedRevision: number(button.dataset.revision, 1) });
        state.drafts.delete(key);
        clearQuestionDrafts(id, button.dataset.answer, projectId);
        if (state.project.id === projectId) {
          if (state.openQuestion?.id === id) await loadOpenQuestion(id);
          refreshInbox();
          renderGraph(); renderDrawer();
          if (peekNode && $('#modal').open && state.modalGeneration === modalGeneration) showNodePeek(peekNode, false);
          toast('Your answer is saved for the agent.');
        }
      } finally {
        releaseSubmission(key);
      }
    }
    if (action === 'resource') {
      state.resourceQuery = resourceById(id)?.address || resourceById(id)?.name || '';
      openDrawer('resources');
    }
    if (action === 'all-resources') { state.resourceQuery = ''; openDrawer('resources'); }
    if (action === 'node-question') { state.selected = id; openDrawer('questions'); }
    if (action === 'view-attachments' || action === 'view-attachment') await viewAttachment(id, button.dataset.file);
    if (action === 'add-to-card') { closePopover(); state.attachmentTarget = { nodeId: id, projectId: state.project.id }; $('#file-input').click(); }
    if (action === 'remove-attachment') {
      const projectId = state.project.id;
      const generation = state.attachmentGeneration;
      const viewer = $('#modal .attachment-viewer');
      const viewedNode = viewer?.dataset.nodeId;
      const viewedFile = viewer?.dataset.fileId;
      await dispatch('attachment.remove', { node_id: id, attachment_id: button.dataset.file });
      if (state.project.id === projectId && generation === state.attachmentGeneration && $('#modal').open && viewedNode === id && $('#modal .attachment-viewer')?.dataset.fileId === viewedFile) {
        if (nodeById(id)?.attachments?.length) await viewAttachment(id, viewedFile === button.dataset.file ? null : viewedFile);
        else $('#modal').close();
      }
      toast('Attachment removed.');
    }
    if (action === 'request-preview') {
      const projectId = state.project.id;
      const generation = state.attachmentGeneration;
      await dispatch('attachment.preview_request', { node_id: id, attachment_id: button.dataset.file });
      if (state.project.id === projectId && generation === state.attachmentGeneration && $('#modal').open && $('#modal .attachment-viewer')?.dataset.nodeId === id && $('#modal .attachment-viewer')?.dataset.fileId === button.dataset.file) await viewAttachment(id, button.dataset.file);
    }
    if (action === 'preview-image') previewImage(button.dataset.url, button.dataset.name, id);
    if (action === 'copy-path') { await navigator.clipboard.writeText(button.dataset.value); toast('Path copied.'); }
    if (action === 'skill-open') await openSkillFile(button.dataset.path);
    if (action === 'skill-source') { state.skillSource = !state.skillSource; renderSkillDocument(); }
    if (action === 'skill-copy') { await navigator.clipboard.writeText(state.skillDocument.content); toast('File contents copied.'); }
    if (action === 'select-project') await selectProject(id);
    if (action === 'new-project') newProjectForm();
  } catch (error) { toast(error.message, true); }
});

document.addEventListener('submit', async event => {
  const form = event.target.closest('[data-form]');
  if (!form) return;
  event.preventDefault();
  const originalProjectId = form.dataset.project || state.project?.id;
  const modalGeneration = state.modalGeneration;
  const currentForm = () => form.isConnected && modalGeneration === state.modalGeneration && $('#modal').open && $('#modal').contains(form);
  const submitAction = (action, data, options = {}) => dispatch(action, data, { ...options, projectId: originalProjectId });
  const pendingKey = submissionKey(form);
  if (state.pendingForms.has(pendingKey)) return;
  state.pendingForms.add(pendingKey);
  const submitter = event.submitter;
  if (submitter) submitter.disabled = true;
  const values = new FormData(form), action = form.dataset.form;
  const savedSnapshot = formSnapshot(form);
  const lockedFields = form.closest('#modal') ? [...form.querySelectorAll('input,textarea,select')].filter(field => !field.disabled) : [];
  for (const field of lockedFields) field.disabled = true;
  captureDrawerDraft();
  try {
    if (action === 'create-node') {
      const body = String(values.get('body') || '').trim();
      const url = String(values.get('url') || '').trim();
      const files = [...(state.newCardFiles || [])];
      if (!body && !url && !files.length) { toast('Add text, a link, or a file.'); return; }
      const point = state.insertPosition || centerPoint();
      const id = form.dataset.createdNode || uid('node');
      const presets = { compact: { width: 270, height: 250 }, medium: { width: 330, height: 360 }, large: { width: 430, height: 510 } };
      const size = state.project.settings?.default_node_size || 'medium';
      const { width, height } = presets[size] || presets.medium;
      const preferred = { x: Math.round(point.x - width / 2), y: Math.round(point.y - height / 2) };
      const position = state.insertPosition ? preferred : openCardPosition(preferred, width, height);
      const title = body ? body.split('\n')[0].slice(0, 90) : url ? new URL(url).hostname : files[0].name;
      if (!form.dataset.createdNode) {
        const data = { id, type: 'card', title, body, x: position.x, y: position.y, width, height, size, group_id: null };
        if (url) data.url = url;
        await submitAction('node.create', data);
        form.dataset.createdNode = id;
      }
      const failed = files.length ? await uploadFiles(files, id, point, originalProjectId) : [];
      if (!currentForm() || state.project.id !== originalProjectId) return;
      const additional = (state.newCardFiles || []).filter(file => !files.includes(file));
      state.newCardFiles = [...failed, ...additional];
      if (state.newCardFiles.length) {
        $('#contribution-file-list').textContent = `${state.newCardFiles.length} file${state.newCardFiles.length === 1 ? '' : 's'} ready to upload. The card is saved.`;
        return;
      }
      $('#modal').close(); state.insertPosition = null; state.newCardFiles = []; focusNode(id);
    }
    if (action === 'create-group') {
      const selected = [...state.selection].map(nodeById).filter(Boolean);
      const bounds = selected.length > 1 ? graphBounds(selected, false) : null;
      const point = state.insertPosition || centerPoint();
      const group = { id: uid('group'), title: values.get('title').trim(), color: values.get('color'), x: bounds ? bounds.x - 25 : Math.round(point.x - 210), y: bounds ? bounds.y - 60 : Math.round(point.y - 160), width: bounds ? bounds.width + 50 : 430, height: bounds ? bounds.height + 85 : 340, collapsed: false };
      group.members = selected.length > 1 ? selected.map(node => {
        const { x, y } = nodeBox(node);
        return { id: node.id, expected_revision: node.revision, x, y };
      }) : [];
      await submitAction('group.create', group);
      if (currentForm() && state.project.id === originalProjectId) { renderAll(); $('#modal').close(); state.insertPosition = null; }
    }
    if (action === 'edit-group') {
      await submitAction('group.update', { id: form.dataset.id, title: values.get('title').trim(), color: values.get('color') }, { expectedRevision: number(form.dataset.revision, 1) });
      if (currentForm()) $('#modal').close();
    }
    if (action === 'create-edge') {
      const anchors = JSON.parse(form.dataset.anchors || '{}');
      const edge = { source: form.dataset.source, target: form.dataset.target, relation: values.get('relation'), label: values.get('label').trim(), proposed: values.get('proposed') === 'on' };
      if (anchors.source) edge.source_anchor = anchors.source;
      if (anchors.target) edge.target_anchor = anchors.target;
      await submitAction('edge.create', edge);
      if (currentForm()) $('#modal').close();
    }
    if (action === 'quick-comment') {
      const body = values.get('body').trim();
      if (!body) return;
      if (form.dataset.questionId) await submitAction('question.answer', { id: form.dataset.questionId, answer: body }, { expectedRevision: number(form.dataset.questionRevision, 1) });
      else await submitAction('comment.add', { node_id: form.dataset.id, body });
      const key = `${form.dataset.project}:${form.dataset.id}`;
      if (state.quickDrafts.get(key)?.text === values.get('body')) state.quickDrafts.delete(key);
      if (state.project.id !== originalProjectId) return;
      const current = document.querySelector(`.node-reply[data-id="${CSS.escape(form.dataset.id)}"] input`);
      if (current?.value.trim() === body) current.value = '';
      renderGraph();
    }
    if (action === 'comment') {
      const body = values.get('body').trim();
      if (!body) return;
      await submitAction('comment.add', { node_id: form.dataset.id, body });
      clearSavedDraft(form, savedSnapshot);
      if (state.project.id === originalProjectId) { captureDrawerDraft(); renderDrawer(); }
    }
    if (action === 'question') {
      const answer = values.get('answer').trim();
      if (!answer) return;
      await submitAction('question.answer', { id: form.dataset.id, answer }, { expectedRevision: number(form.dataset.revision, 1) });
      clearSavedDraft(form, savedSnapshot);
      clearQuestionDrafts(form.dataset.id, answer, originalProjectId);
      if (state.project.id === originalProjectId) {
        if (state.openQuestion?.id === form.dataset.id) await loadOpenQuestion(form.dataset.id);
        refreshInbox();
        captureDrawerDraft(); renderGraph(); renderDrawer();
      }
    }
    if (action === 'settings') {
      await submitAction('project.update', { name: values.get('name').trim(), kind: values.get('kind'), description: values.get('description'), settings: { language: values.get('language').trim() || 'English', reduce_motion: values.get('reduce_motion') === 'on', codebase_optimization_enabled: values.get('codebase_optimization_enabled') === 'on', default_node_size: values.get('default_node_size'), field_visibility: Object.fromEntries(state.fieldCatalog.map(field => [field.kind, values.get(`field:${field.kind}`) === 'on'])) } });
      const result = await request('/api/projects'); state.projects = result.projects;
      if (currentForm()) $('#modal').close();
      toast('Preferences saved for the agent.');
    }
    if (action === 'new-project') {
      const result = await request('/api/projects', { method: 'POST', body: JSON.stringify({ name: values.get('name').trim(), kind: values.get('kind'), description: values.get('description') }) });
      const project = result.project || result;
      const list = await request('/api/projects'); state.projects = list.projects;
      if (currentForm()) { $('#modal').close(); await selectProject(project.id); }
      else toast('Workspace created. Open it from the workspace menu.');
    }
  } catch (error) {
    if (error.status === 409 && action === 'quick-comment' && form.dataset.questionId && state.project.id === originalProjectId) {
      const question = state.project.questions.find(item => item.id === form.dataset.questionId);
      state.drafts.set(`${form.dataset.project}:question:${form.dataset.questionId}`, { values: [['answer', values.get('body')]], revision: String(number(question?.revision, 1)) });
      state.selected = form.dataset.id;
      openDrawer('questions');
    }
    toast(error.message, true);
  }
  finally {
    releaseSubmission(pendingKey);
    for (const field of lockedFields) field.disabled = false;
    if (submitter?.isConnected) submitter.disabled = false;
  }
});

document.addEventListener('change', event => {
  if (event.target.id === 'resource-show-unused') { state.showUnusedResources = event.target.checked; renderDrawer(); }
  if (event.target.id === 'contribution-files') {
    state.newCardFiles = [...event.target.files];
    $('#contribution-file-list').textContent = state.newCardFiles.map(file => file.name).join(' · ');
  }
});
document.addEventListener('input', event => {
  if (event.target.id === 'search-input') renderSearch(event.target.value);
  if (event.target.id === 'resource-search') {
    state.resourceQuery = event.target.value;
    $('#resource-list').innerHTML = filteredResources().map(resource => resourceDetails(resource)).join('') || '<p class="empty-message">No matching resources.</p>';
    return;
  }
  if (event.target.id === 'skill-search') $('#skills-tree').innerHTML = skillCatalog(event.target.value);
  const quickForm = event.target.closest('.node-reply');
  if (quickForm) {
    const key = `${quickForm.dataset.project}:${quickForm.dataset.id}`;
    const previous = state.quickDrafts.get(key);
    const target = previous && typeof previous === 'object' ? previous : {
      questionId: quickForm.dataset.questionId || null,
      questionRevision: quickForm.dataset.questionRevision ? number(quickForm.dataset.questionRevision, 1) : null,
    };
    if (event.target.value) state.quickDrafts.set(key, { ...target, text: event.target.value });
    else state.quickDrafts.delete(key);
    state.domMarkup.delete(quickForm.closest('.node'));
  }
  if (event.target.closest('#drawer')) {
    state.dirty = true;
    const form = event.target.closest('form');
    if (form) form.dataset.dirty = 'true';
  }
});

function groupAtPosition(node) {
  const size = dimensions(node);
  const center = { x: number(node.x) + size.width / 2, y: number(node.y) + size.height / 2 };
  const emptyTiles = graphIndex().emptyTiles;
  return (state.project.groups || []).filter(group => !group.archived && !group.collapsed && !emptyTiles.has(group.id)
    && center.x >= group.x && center.x <= group.x + group.width
    && center.y >= group.y && center.y <= group.y + group.height)
    .sort((a, b) => a.width * a.height - b.width * b.height)[0] || null;
}
function highlightDropGroups(nodes) {
  const targetIds = new Set(nodes.map(groupAtPosition).filter(Boolean).map(group => group.id));
  for (const element of $('#groups-layer').children) element.classList.toggle('drop-target', targetIds.has(element.dataset.groupId));
}
function highlightEnclosedCards(group, original) {
  const enlarging = group.width > original.width || group.height > original.height;
  const enclosed = enlarging ? activeNodes().filter(node => {
    if (node.group_id) return false;
    const size = dimensions(node);
    return node.x >= group.x && node.y >= group.y
      && node.x + size.width <= group.x + group.width
      && node.y + size.height <= group.y + group.height;
  }) : [];
  const candidates = new Set(enclosed.map(node => node.id));
  for (const element of $('#nodes-layer').children) element.classList.toggle('group-candidate', candidates.has(element.dataset.nodeId));
}
function borderAnchor(node, point) {
  const box = connectionBox(node.id);
  if (!box) return null;
  const anchor = nearestAnchor(box, point), endpoint = anchorPoint(box, anchor);
  return Math.hypot(point.x - endpoint.x, point.y - endpoint.y) * state.viewport.zoom <= 11 ? anchor : null;
}
function clearPerimeterHover() {
  if (state.hoverPort?.isConnected) state.hoverPort.hidden = true;
  state.hoverPort = null;
  state.hoverAnchor = null;
}
function nearbyPerimeter(point) {
  const hover = state.hoverAnchor;
  return state.hoverPort?.isConnected && hover
    && Math.hypot(point.x - hover.position.x, point.y - hover.position.y) * state.viewport.zoom <= 8 ? hover : null;
}
function updatePerimeterHover(target, point) {
  const element = target.closest('.node');
  if (state.layoutSave || state.viewportIdle || state.layoutMotion || state.canvasOverview || isScopedCanvas()) {
    clearPerimeterHover();
    return;
  }
  if (!element && !target.closest('button,a,[data-action]') && nearbyPerimeter(point)) return;
  const node = element && nodeById(element.dataset.nodeId);
  const anchor = node && !target.closest('input,textarea,button,a,.node-resize') && borderAnchor(node, point);
  const handle = anchor && element.querySelector('.perimeter-port');
  if (!handle) { clearPerimeterHover(); return; }
  const box = nodeBox(node), position = anchorPoint(box, anchor);
  // The dot follows the perimeter without becoming the pointer's next target.
  if (state.hoverPort !== handle) clearPerimeterHover();
  const left = `${position.x - box.x}px`, top = `${position.y - box.y}px`;
  if (handle.style.left !== left) handle.style.left = left;
  if (handle.style.top !== top) handle.style.top = top;
  if (handle.hidden) handle.hidden = false;
  state.hoverPort = handle;
  state.hoverAnchor = { anchor, position, nodeId: node.id };
}
function setDragAppearance(drag) {
  const itemDrag = ['nodes', 'group', 'resize', 'group-resize'].includes(drag.type);
  $('#canvas').classList.toggle('dragging-item', itemDrag);
  $('#edge-controls-layer').toggleAttribute('hidden', itemDrag);
  if (['group', 'group-resize'].includes(drag.type)) {
    const group = document.querySelector(`[data-group-id="${CSS.escape(drag.id)}"]`);
    if (group) {
      drag.groupElement = group;
      drag.groupNext = group.nextElementSibling;
      const foreground = $('#nodes-layer');
      if (foreground.moveBefore) foreground.moveBefore(group, null);
      else foreground.append(group);
      group.classList.add('dragging');
      group.style.zIndex = '35';
    }
  }
  const ids = drag.items?.map(item => item.id) || (drag.type === 'resize' ? [drag.id] : []);
  drag.elements = new Map();
  for (const id of ids) {
    const element = document.querySelector(`[data-node-id="${CSS.escape(id)}"]`);
    if (element) {
      drag.elements.set(id, element);
      element.classList.add(drag.type === 'group' ? 'group-dragging' : 'dragging');
      element.style.zIndex = '40';
    }
  }
}
function clearDragAppearance(drag) {
  $('#canvas').classList.remove('dragging-item');
  if (drag.groupElement?.isConnected) {
    const layer = $('#groups-layer');
    const next = drag.groupNext?.parentElement === layer ? drag.groupNext : null;
    if (layer.moveBefore) layer.moveBefore(drag.groupElement, next);
    else layer.insertBefore(drag.groupElement, next);
  }
  $('#edge-controls-layer').removeAttribute('hidden');
  for (const element of $('#world').querySelectorAll('.dragging,.group-dragging')) {
    element.classList.remove('dragging', 'group-dragging');
    element.style.removeProperty('z-index');
    // Pointer movement writes geometry directly, so restore it from saved state.
    state.domMarkup.delete(element);
  }
  for (const element of $('#groups-layer').querySelectorAll('.drop-target')) element.classList.remove('drop-target');
  for (const element of $('#nodes-layer').querySelectorAll('.group-candidate')) element.classList.remove('group-candidate');
}
$('#canvas').addEventListener('pointerdown', event => {
  if (event.button !== 0 || !state.project || state.layoutSave) return;
  stopLayoutMotion();
  cardReveal.cancel();
  state.wheelGesture = null;
  const endpoint = event.target.closest('.edge-endpoint');
  const nodeElement = event.target.closest('.node');
  if (isScopedCanvas() && (nodeElement || endpoint || event.target.closest('.graph-group'))) return;
  const point = screenToWorld(event.clientX, event.clientY);
  const nearby = !nodeElement && !event.target.closest('button,a,[data-action]') && nearbyPerimeter(point);
  const node = nodeById(nodeElement?.dataset.nodeId || nearby?.nodeId);
  const port = event.target.closest('.node-port');
  const resize = event.target.closest('.node-resize');
  const anchor = node && !state.canvasOverview && !resize && (!event.target.closest('button') || port)
    && (port ? { side: port.dataset.side || 'right', offset: number(port.dataset.offset, .5) } : nearby?.anchor || borderAnchor(node, point));
  let drag;
  if (endpoint) {
    if (!startReconnection(endpoint.dataset.id, endpoint.dataset.endpoint)) return;
    drag = { type: 'edge-endpoint', id: endpoint.dataset.id };
  } else if (anchor && !event.target.closest('input,textarea,a')) {
    if (state.connecting && state.connecting !== node.id) drag = { type: 'connection-target', id: node.id, targetAnchor: anchor };
    else { startConnection(node.id, anchor); drag = { type: 'connection', id: node.id }; }
  } else {
    if (event.target.closest('button,input,textarea,a,select,[data-action]')) return;
    const groupElement = event.target.closest('.graph-group');
    const group = groupElement && graphIndex().groups.get(groupElement.dataset.groupId);
    const groupResize = event.target.closest('.group-resize');
    if (node && resize) drag = { type: 'resize', id: node.id, revision: node.revision, original: dimensions(node) };
    else if (group && groupResize) {
      const { x, y, width, height } = groupBox(group);
      drag = { type: 'group-resize', id: group.id, revision: group.revision, side: groupResize.dataset.resize, original: { x, y, width, height } };
    }
    else if (node && (state.canvasMap || event.target.closest('.node-header'))) {
      if (!state.selection.has(node.id)) state.selection = new Set([node.id]);
      const items = [...state.selection].map(nodeById).filter(Boolean).map(item => ({
        id: item.id, x: number(item.x), y: number(item.y), position: nodeBox(item), revision: item.revision,
      }));
      drag = { type: 'nodes', id: node.id, shiftKey: event.shiftKey, items };
    } else if (group && (group.collapsed || event.target.closest('.group-header') || event.target === groupElement)) {
      drag = { type: 'group', id: group.id, revision: group.revision, original: { x: number(group.x), y: number(group.y) }, visibleOrigin: groupBox(group), items: activeNodes().filter(item => item.group_id === group.id).map(item => ({ id: item.id, x: number(item.x), y: number(item.y), revision: item.revision })) };
    } else if (node || event.target.closest('.connection-hit')) return;
    else drag = { type: 'pan', original: { ...state.viewport } };
  }
  cancelPointerFrame();
  clearCanvasHover();
  state.drag = { ...drag, startX: event.clientX, startY: event.clientY, pointerId: event.pointerId, moved: false };
  setDragAppearance(state.drag);
  $('#canvas').setPointerCapture(event.pointerId);
  event.preventDefault();
});
function moveCanvasPan(event, drag) {
  if (event.pointerId !== drag.pointerId) return;
  const dx = event.clientX - drag.startX, dy = event.clientY - drag.startY;
  if (!drag.moved && Math.abs(dx) + Math.abs(dy) <= 4) return;
  drag.moved = true;
  const x = drag.original.x + dx, y = drag.original.y + dy;
  if (x === state.viewport.x && y === state.viewport.y) return;
  state.viewport.x = x;
  state.viewport.y = y;
  applyViewport();
}
function paintPointerMove(event) {
  if (!state.drag) {
    if (state.wheelGesture && performance.now() - state.wheelGesture.lastWheel > 500) state.wheelGesture = null;
    if (state.wheelGesture) updateWheelTarget(event);
    const target = event.target.isConnected ? event.target : document.elementFromPoint(event.clientX, event.clientY);
    if (!target?.closest('#canvas') || state.viewportIdle || state.layoutMotion || state.layoutSave) { clearCanvasHover(); return; }
    if (state.connecting || state.hoverAnchor || target.closest('.node')) {
      const point = screenToWorld(event.clientX, event.clientY);
      if (state.connecting) previewConnection(point);
      updatePerimeterHover(target, point);
    }
    updateEdgeHover(target, event);
    updateAttachmentHover(target);
    return;
  }
  const drag = state.drag;
  if (event.pointerId !== drag.pointerId) return;
  if (state.connecting) previewConnection(screenToWorld(event.clientX, event.clientY));
  if (drag.type === 'pan') { moveCanvasPan(event, drag); return; }
  const dx = event.clientX - drag.startX, dy = event.clientY - drag.startY;
  if (Math.abs(dx) + Math.abs(dy) > 4) drag.moved = true;
  if (!drag.moved || ['connection', 'connection-target', 'edge-endpoint'].includes(drag.type)) return;
  if (drag.dx === dx && drag.dy === dy) return;
  drag.dx = dx;
  drag.dy = dy;
  drag.preview = dragPreview(drag, dx, dy, state.viewport.zoom);
  const { cards, folder } = drag.preview;
  if (drag.type === 'group-resize') {
    const element = drag.groupElement;
    if (element) {
      positionCanvasItem(element, folder);
      element.style.width = `${folder.width}px`;
      element.style.height = `${folder.height}px`;
    }
    highlightEnclosedCards(folder, drag.original);
  } else if (drag.type === 'resize') {
    const { width, height } = cards.get(drag.id);
    const element = drag.elements.get(drag.id);
    if (element) {
      element.style.width = `${width}px`;
      element.style.height = `${height}px`;
      element.style.setProperty('--card-height', `${height}px`);
    }
  } else {
    for (const [id, position] of cards) positionCanvasItem(drag.elements.get(id), position);
    if (folder) positionCanvasItem(drag.groupElement, folder);
    else highlightDropGroups([...cards].map(([id, position]) => ({ ...nodeById(id), ...position })));
  }
  paintDraggedEdges(drag);
  queueMapPaint();
}
function cancelPointerFrame() {
  canvasFrames.cancel('pointer');
  state.pendingPointer = null;
}
$('#canvas').addEventListener('pointermove', event => {
  if (state.drag?.type === 'pan' && !state.connecting) {
    moveCanvasPan(event, state.drag);
    return;
  }
  state.pendingPointer = event;
  canvasFrames.schedule('pointer', () => {
    const latest = state.pendingPointer;
    state.pendingPointer = null;
    if (latest) paintPointerMove(latest);
  });
});
async function finishDrag(event) {
  const drag = state.drag;
  if (!drag || drag.pointerId !== event.pointerId) return;
  cancelPointerFrame();
  paintPointerMove(event);
  state.drag = null;
  clearDragAppearance(drag);
  if ($('#canvas').hasPointerCapture(event.pointerId)) $('#canvas').releasePointerCapture(event.pointerId);
  if (['connection', 'connection-target', 'edge-endpoint'].includes(drag.type)) {
    state.suppressClick = Date.now() + 150;
    if (drag.type === 'edge-endpoint' && drag.moved) {
      await finishEndpointDrop(event.clientX, event.clientY);
      return;
    }
    const fixedId = state.connecting;
    const targetElement = document.elementsFromPoint(event.clientX, event.clientY).map(element => element.closest('.node')).find(element => element && element.dataset.nodeId !== fixedId);
    if (targetElement && (drag.moved || drag.type === 'connection-target')) {
      const targetId = targetElement.dataset.nodeId;
      const anchor = drag.type === 'connection-target' && !drag.moved ? drag.targetAnchor : nearestAnchor(connectionBox(targetId), screenToWorld(event.clientX, event.clientY));
      await chooseConnectionTarget(targetId, anchor);
    } else if (drag.moved) cancelConnection();
    settleCanvasChanges();
    return;
  }
  if (!drag.moved) {
    settleCanvasChanges();
    if (drag.type === 'nodes') { selectNode(drag.id, drag.shiftKey); state.suppressClick = Date.now() + 100; }
    return;
  }
  state.suppressClick = Date.now() + 100;
  if (drag.type === 'pan') {
    settleCanvasChanges();
    saveViewport(); return;
  }
  await saveDraggedLayout(drag);
}
function dragAction(drag) {
  const { cards, folder } = drag.preview;
  if (drag.type === 'group-resize') {
    return { action: 'group.update', expectedRevision: drag.revision, data: { id: drag.id, ...folder, collect_enclosed: true } };
  }
  const layout = { nodes: [], groups: [] };
  if (drag.type === 'resize') {
    layout.nodes.push({ id: drag.id, ...cards.get(drag.id), expected_revision: drag.revision });
  } else {
    for (const item of drag.items) {
      const position = cards.get(item.id);
      const patch = { id: item.id, ...position, expected_revision: item.revision };
      if (drag.type === 'nodes') patch.group_id = groupAtPosition({ ...nodeById(item.id), ...position })?.id || null;
      layout.nodes.push(patch);
    }
    if (drag.type === 'nodes') {
      const origins = new Map(drag.items.map(item => [item.id, item.position]));
      layout.drag_view = visibleNodes().map(node => {
        const { x, y } = origins.get(node.id) || nodeBox(node);
        return { id: node.id, x, y, expected_revision: node.revision };
      });
    }
    if (drag.type === 'group') {
      const size = graphIndex().emptyTiles.has(drag.id) ? { width: drag.visibleOrigin.width, height: 100 } : {};
      layout.groups.push({ id: drag.id, ...folder, ...size, expected_revision: drag.revision });
    }
  }
  return { action: 'layout.update', data: layout };
}
async function saveDraggedLayout(drag) {
  const projectId = state.project.id;
  const generation = state.selectionGeneration;
  const previousLayout = captureCanvasLayout();
  const { action, data, expectedRevision } = dragAction(drag);
  state.layoutSave = drag;
  let failed = false;
  try { await dispatch(action, data, { projectId, expectedRevision, render: false }); }
  catch {
    failed = true;
  } finally {
    if (state.layoutSave === drag) state.layoutSave = null;
  }
  if (state.project.id !== projectId || state.selectionGeneration !== generation) return;
  const options = { layout: previousLayout, forceCanvas: true };
  const painted = settleCanvasChanges(options);
  if (!painted) renderAll(options);
  if (failed && !painted) await refreshProject(true);
}
function cancelDrag(event) {
  const drag = state.drag;
  if (!drag || drag.pointerId !== event.pointerId) return;
  cancelPointerFrame();
  if (['connection', 'connection-target', 'edge-endpoint'].includes(drag.type)) { cancelConnection(); return; }
  state.drag = null;
  if ($('#canvas').hasPointerCapture(drag.pointerId)) $('#canvas').releasePointerCapture(drag.pointerId);
  if (drag.type === 'pan') state.viewport = drag.original;
  clearDragAppearance(drag);
  if (!settleCanvasChanges({ forceCanvas: true })) renderGraph();
}
$('#canvas').addEventListener('pointerleave', () => {
  state.wheelGesture = null;
  if (!state.drag) { cancelPointerFrame(); clearCanvasHover(); }
});
$('#canvas').addEventListener('pointerup', finishDrag);
$('#canvas').addEventListener('pointercancel', cancelDrag);
$('#canvas').addEventListener('lostpointercapture', cancelDrag);
$('#canvas').addEventListener('focusin', event => {
  if (!event.target.matches('.connection-hit')) return;
  const rect = event.target.getBoundingClientRect();
  setHoveredEdge(event.target.dataset.id);
  showConnectionTooltip(event.target, (rect.left + rect.right) / 2, (rect.top + rect.bottom) / 2);
});
$('#canvas').addEventListener('focusout', event => {
  if (!event.target.matches('.connection-hit,.edge-endpoint')) return;
  if (event.relatedTarget?.closest('[data-edge-id]')?.dataset.edgeId === event.target.dataset.id) return;
  clearTooltip();
});
$('#canvas').addEventListener('click', event => {
  if (state.suppressClick > Date.now() || event.target.closest('[data-action],a,button,input,textarea')) return;
  const node = event.target.closest('.node');
  if (node) {
    if (state.connecting && state.connecting !== node.dataset.nodeId) {
      chooseConnectionTarget(node.dataset.nodeId, nearestAnchor(connectionBox(node.dataset.nodeId), screenToWorld(event.clientX, event.clientY)));
    } else selectNode(node.dataset.nodeId, event.shiftKey);
  } else {
    const groupElement = event.target.closest('.graph-group');
    const group = groupElement && state.project.groups.find(item => item.id === groupElement.dataset.groupId);
    if (group && (group.collapsed || graphIndex().emptyTiles.has(group.id))) showGroupPeek(group.id);
    else if (!groupElement) { state.selection.clear(); state.selectedEdge = null; state.hoveredEdge = null; renderGraph(); }
  }
});
$('#canvas').addEventListener('dblclick', event => {
  const target = document.elementFromPoint(event.clientX, event.clientY) || event.target;
  const card = target.closest('.node');
  if (card && state.canvasOverview) { focusNode(card.dataset.nodeId, false); return; }
  if (target.closest('.node,.graph-group,button,a,[data-action]')) return;
  state.insertPosition = screenToWorld(event.clientX, event.clientY); createNodeForm('card');
});
$('#canvas').addEventListener('contextmenu', event => {
  event.preventDefault();
  const node = event.target.closest('.node');
  if (node) {
    showPopover(`<button class="menu-item" data-action="add-to-card" data-id="${escape(node.dataset.nodeId)}">${icon('upload')}Add files</button>`, null, { x: event.clientX, y: event.clientY });
  } else { state.insertPosition = screenToWorld(event.clientX, event.clientY); addMenu(null, { x: event.clientX, y: event.clientY }); }
});
function wheelScrollers(target) {
  const scrollers = [];
  let element = target.closest('.run-table-scroll,.markdown-table,.node-main') || target.closest('.node')?.querySelector('.node-main');
  while (element) {
    scrollers.push(element);
    if (element.classList.contains('node-main')) break;
    element = element.parentElement?.closest('.run-table-scroll,.markdown-table,.node-main');
  }
  return scrollers;
}
function updateWheelTarget(event) {
  const pointerX = Number.isFinite(event.clientX) ? event.clientX : 0;
  const pointerY = Number.isFinite(event.clientY) ? event.clientY : 0;
  const gesture = state.wheelGesture;
  const ownerAvailable = gesture?.mode !== 'node' || gesture.scrollers.some(element => element.isConnected);
  // Moving cards beneath a stationary pointer preserves the current scroll owner.
  if (gesture && ownerAvailable && Math.hypot(pointerX - gesture.pointerX, pointerY - gesture.pointerY) < 4) return;
  const target = document.elementFromPoint(pointerX, pointerY) || event.target;
  const scrollers = wheelScrollers(target);
  if (gesture && scrollers.length === gesture.scrollers.length && scrollers.every((element, index) => element === gesture.scrollers[index])) {
    Object.assign(gesture, { pointerX, pointerY });
    return;
  }
  state.wheelGesture = { mode: scrollers.length ? 'node' : 'canvas', scrollers, pointerX, pointerY, lastWheel: gesture?.lastWheel || 0,
    offsets: new WeakMap() };
}
function scrollCardAxis(element, property, distance, maximum, offsets) {
  const visible = element[property];
  const previous = offsets[property];
  // Scroll offsets can be rounded by the browser. Keep the fractional part until the next event.
  const from = clamp(previous?.visible === visible ? previous.target : visible, 0, Math.max(0, maximum));
  const target = clamp(from + distance, 0, Math.max(0, maximum));
  if (target !== from) {
    element[property] = target;
    offsets[property] = { target, visible: element[property] };
  }
  return distance - (target - from);
}
function flushCardScroll() {
  for (const pending of pendingCardScrolls.splice(0)) {
    const { scrollers, offsets } = pending.gesture;
    let { x, y } = pending;
    for (const element of scrollers) {
      if (Math.abs(x) < 1e-6 && Math.abs(y) < 1e-6) break;
      if (!element.isConnected) continue;
      const previous = offsets.get(element) || {};
      if (Math.abs(x) >= 1e-6) x = scrollCardAxis(element, 'scrollLeft', x, element.scrollWidth - element.clientWidth, previous);
      if (Math.abs(y) >= 1e-6) y = scrollCardAxis(element, 'scrollTop', y, element.scrollHeight - element.clientHeight, previous);
      offsets.set(element, previous);
    }
  }
}
function settleCardScroll() {
  canvasFrames.schedule('scroll-settle', finishCardScroll);
}
function finishCardScroll() {
  if (cardScrollTimer === null) return;
  const remaining = VIEWPORT_IDLE_MS - (performance.now() - lastCardScrollAt);
  if (remaining > 0) {
    cardScrollTimer = setTimeout(settleCardScroll, remaining);
    return;
  }
  cardScrollTimer = null;
  canvasFrames.schedule('project', () => settleCanvasChanges());
}
function queueCardScroll(gesture, x, y) {
  const pending = pendingCardScrolls.at(-1);
  if (pending?.gesture === gesture && pending.x * x >= 0 && pending.y * y >= 0) {
    pending.x += x;
    pending.y += y;
  } else pendingCardScrolls.push({ gesture, x, y });
  canvasFrames.schedule('scroll', flushCardScroll);
  lastCardScrollAt = performance.now();
  if (cardScrollTimer === null) cardScrollTimer = setTimeout(settleCardScroll, VIEWPORT_IDLE_MS);
}
function cancelCardScroll() {
  canvasFrames.cancel('scroll');
  canvasFrames.cancel('scroll-settle');
  pendingCardScrolls.length = 0;
  clearTimeout(cardScrollTimer);
  cardScrollTimer = null;
}
$('#canvas').addEventListener('wheel', event => {
  event.preventDefault();
  if (state.drag) return;
  if (event.ctrlKey || event.metaKey) {
    if (pendingCardScrolls.length) flushCardScroll();
    cancelCardScroll();
    state.wheelGesture = null;
    setZoom(state.viewport.zoom * Math.exp(-event.deltaY * .008), event.clientX, event.clientY);
    return;
  }
  const now = performance.now();
  if (state.wheelGesture && now - state.wheelGesture.lastWheel > 500) state.wheelGesture = null;
  updateWheelTarget(event);
  const gesture = state.wheelGesture;
  gesture.lastWheel = now;
  const units = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? $('#canvas').clientHeight : 1;
  let delta = { x: event.deltaX * units, y: event.deltaY * units };
  if (event.shiftKey && !delta.x) delta = { x: delta.y, y: 0 };
  if (gesture.mode === 'node') {
    queueCardScroll(gesture, delta.x, delta.y);
    return;
  }
  state.viewport.x -= delta.x;
  state.viewport.y -= delta.y;
  applyViewport(null, true);
}, { passive: false });

$('#project-switcher').addEventListener('click', () => $('#popover').hidden ? projectMenu() : closePopover());
$('#search-button').addEventListener('click', searchForm);
$('#settings-button').addEventListener('click', settingsForm);
$('#skills-button').addEventListener('click', openSkills);
$('#import-button').addEventListener('click', () => $('#import-input').click());
$('#import-input').addEventListener('change', event => { importWorkspace(event.target.files[0]); event.target.value = ''; });
$('#activity-button').addEventListener('click', () => openDrawer('activity'));
$('#questions-button').addEventListener('click', () => { state.questionNodeId = null; state.openQuestion = null; openDrawer('questions'); });
$('#inbox-button').addEventListener('click', () => openDrawer('inbox'));
$('#local-usage').addEventListener('click', () => modal('Local resource usage', `<div id="usage-content">${usageContent()}</div>`));
$('#resource-toggle').addEventListener('click', () => { state.resourceQuery = ''; openDrawer('resources'); });
$('#zoom-in').addEventListener('click', () => setZoom(state.viewport.zoom * 1.2));
$('#zoom-out').addEventListener('click', () => setZoom(state.viewport.zoom / 1.2));
$('#zoom-label').addEventListener('click', () => setZoom(1));
$('#fit-button').addEventListener('click', () => fitGraph());
$('#home-button').addEventListener('click', () => { closeDrawer(); state.selection.clear(); state.selected = null; renderGraph(); fitGraph(); });
$('#folders-button').addEventListener('click', showFolders);
$('#current-work').addEventListener('click', async () => {
  if (!state.project) return;
  const id = latestActivityNode(state.project);
  if (id) focusNode(id); else toast('No research activity has been recorded yet.');
});
$('#recent-button').addEventListener('click', () => showPopover(`<div class="menu-label">Recently visited</div>${state.recent.length ? state.recent.map(id => nodeById(id)).filter(Boolean).map(node => `<button class="menu-item" data-action="focus-node" data-id="${escape(node.id)}">${icon(types[node.type]?.icon || 'note')}${escape(node.title)}</button>`).join('') : '<p class="empty-message" style="padding:8px 12px">Visit a card to find it here.</p>'}`, $('#recent-button')));
$('#help-button').addEventListener('click', () => modal('Canvas shortcuts', `<div class="shortcut-list">${[
  ['Drag empty space', 'Move around the canvas'], ['⌘ / Ctrl + scroll', 'Zoom around your pointer'],
  ['F', 'Fit the visible graph'], ['⌘ / Ctrl + K', 'Find a card or #number'],
  ...(!isScopedCanvas() ? [['N or double-click', 'Create a card'],
  ['Shift + click', 'Select several cards'], ['⌘ / Ctrl + G', 'Group selected cards'],
  ['Drag card header', 'Move a card'], ['Drag bottom-right corner', 'Resize a card'],
  ['Drag a card edge', 'Connect from that point'], ['Paste', 'Attach to the selected card'],
  ['Drop a file', 'Attach to a card or empty canvas']] : []), ['Esc', 'Close the current panel'],
].map(([key, description]) => `<div class="shortcut-row"><strong>${escape(key)}</strong><span>${escape(description)}</span></div>`).join('')}</div>`));
$('#cancel-connection').addEventListener('click', cancelConnection);
$('#demo-step').addEventListener('click', () => demoAction('step'));
$('#demo-reset').addEventListener('click', () => confirmation('Reset this demo?', 'Restore the sample workspace. Your saved graph and attachments will be preserved in local demo history. Unsent comments will be cleared.', 'confirm-reset', state.project.id));
$('#file-input').addEventListener('change', event => {
  const target = state.attachmentTarget;
  uploadFiles([...event.target.files], target?.nodeId || null, null, target?.projectId || state.project?.id);
  state.attachmentTarget = null;
  event.target.value = '';
});
$('#workspace').addEventListener('dragenter', event => {
  if (!event.dataTransfer.types.includes('Files')) return;
  event.preventDefault();
  if (isScopedCanvas()) return;
  dragDepth++; $('#canvas-drop-hint').hidden = false;
});
$('#workspace').addEventListener('dragover', event => { if (event.dataTransfer.types.includes('Files')) event.preventDefault(); });
$('#workspace').addEventListener('dragleave', event => { if (event.dataTransfer.types.includes('Files')) { dragDepth--; if (dragDepth <= 0) $('#canvas-drop-hint').hidden = true; } });
$('#workspace').addEventListener('drop', event => {
  if (!event.dataTransfer.files.length) return;
  event.preventDefault(); dragDepth = 0; $('#canvas-drop-hint').hidden = true;
  const node = event.target.closest('.node');
  uploadFiles([...event.dataTransfer.files], node?.dataset.nodeId || null, screenToWorld(event.clientX, event.clientY));
});
document.addEventListener('paste', event => {
  const files = [...(event.clipboardData?.items || [])].filter(item => item.kind === 'file').map(item => item.getAsFile()).filter(Boolean);
  if (!files.length) return;
  event.preventDefault();
  if ($('#modal').open && $('#modal [data-form="create-node"]')) {
    state.newCardFiles = [...(state.newCardFiles || []), ...files];
    $('#contribution-file-list').textContent = state.newCardFiles.map(file => file.name).join(' · ');
    return;
  }
  const media = $('#modal').open && $('#modal').dataset.nodeId;
  const target = media || event.target.closest('.node')?.dataset.nodeId || (state.selection.size === 1 ? [...state.selection][0] : null);
  uploadFiles(files, target, null, media ? $('#modal').dataset.projectId : state.project?.id);
});
document.addEventListener('keydown', event => {
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') { event.preventDefault(); searchForm(); return; }
  if (event.key === 'Escape') {
    closePopover();
    if (state.connecting) cancelConnection();
    else if (!$('#modal').open) closeDrawer();
    return;
  }
  if (['INPUT','TEXTAREA','SELECT'].includes(event.target.tagName) || $('#modal').open) return;
  const connection = event.target.closest('.connection-hit');
  if (connection && ['Enter', ' '].includes(event.key)) {
    event.preventDefault();
    $('#connection-tooltip').hidden = true;
    if (connection.dataset.action === 'edge-bundle') showConnectionBundle(connection.dataset.id);
    else {
      const rect = connection.getBoundingClientRect();
      openEdgeMenu(connection.dataset.id, { x: (rect.left + rect.right) / 2, y: (rect.top + rect.bottom) / 2 });
    }
    return;
  }
  const endpoint = event.target.closest('.edge-endpoint');
  if (endpoint && ['Enter', ' '].includes(event.key)) {
    event.preventDefault();
    startReconnection(endpoint.dataset.id, endpoint.dataset.endpoint);
    return;
  }
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'g') { event.preventDefault(); createGroupForm(); }
  else if (event.key.toLowerCase() === 'f') { event.preventDefault(); fitGraph(); }
  else if (event.key.toLowerCase() === 'n') { event.preventDefault(); createNodeForm('card'); }
  else if (event.key === '+' || event.key === '=') setZoom(state.viewport.zoom * 1.2);
  else if (event.key === '-') setZoom(state.viewport.zoom / 1.2);
  else if (event.key === 'Enter' && event.target.matches('.node')) {
    const nodeId = event.target.dataset.nodeId;
    if (state.connecting) { event.preventDefault(); chooseConnectionTarget(nodeId); }
    else selectNode(nodeId);
  }
});
$('#modal').addEventListener('click', event => { if (event.target === $('#modal')) { const rect = $('#modal').getBoundingClientRect(); if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) $('#modal').close(); } });
$('#modal').addEventListener('close', restoreMediaFocus);
window.addEventListener('resize', () => { state.tooltipSize = null; state.cameraBounds = null; closePopover(); applyViewport(); });
document.addEventListener('visibilitychange', () => {
  if (document.hidden) {
    state.resumeCamera = state.viewportIdle !== null;
    clearCameraGesture();
    cardReveal.cancel();
    state.cardPreparation = null;
    cancelPointerFrame();
    cancelCardScroll();
    stopLayoutMotion();
    canvasFrames.cancel('map');
    canvasFrames.cancel('project');
    state.wheelGesture = null;
    clearCanvasHover();
    return;
  }
  if (state.resumeCamera) {
    state.resumeCamera = false;
    canvasFrames.schedule('camera', paintCameraFrame);
    if (state.saveCamera) { state.saveCamera = false; saveViewport(); }
  }
  canvasFrames.schedule('project', () => settleCanvasChanges());
  queueMapPaint();
  updateFreshness(); refreshProject(); refreshInbox(); refreshLocalUsage();
});

async function initialize() {
  hydrateIcons();
  try {
    const result = await request('/api/projects');
    state.projects = result.projects || [];
    const requested = new URLSearchParams(location.search).get('project');
    const project = state.projects.find(item => item.id === requested) || state.projects.find(item => item.id === 'research-evidence') || state.projects[0];
    if (project) {
      const parameters = new URLSearchParams(location.search);
      const card = parameters.get('card');
      const large = number(project.summary?.node_count, number(project.node_count)) > 2000;
      await selectProject(project.id, parameters.get('focus') || (large && card ? card : null));
      if (card && !large) focusNode(card);
      if (parameters.has('storage') && state.project?.id === project.id) {
        await showStorage(parameters.get('storage'), parameters.get('host'));
      }
    }
    else {
      $('#workspace-description').textContent = 'Create a workspace to begin.';
      $('#canvas-empty').hidden = false;
      newProjectForm();
    }
  } catch (error) {
    $('#workspace-description').textContent = 'The local server could not be reached. Reload to reconnect.';
    toast(error.message, true);
  }
  refreshLocalUsage();
  setInterval(() => { updateFreshness(); refreshProject(); refreshInbox(); }, 3000);
  setInterval(refreshLocalUsage, 5000);
  setInterval(() => {
    if (!state.project || document.hidden || canvasBusy() || $('#modal').open) return;
    const playing = canvasItems().nodes.some(node => replayState(node)?.playing);
    if (playing) renderGraph();
  }, 1000);
}
initialize();

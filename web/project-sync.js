export function mergeCanvasUpdate(current, response) {
  if (response.project) return response.project;
  if (response.base !== current.revision || response.header?.id !== current.id) return null;
  const project = { ...current, ...response.header };
  for (const [name, change] of Object.entries(response.collections)) {
    const edits = new Map((change.upsert || []).map(record => [record.id, record]));
    if (change.order) {
      const prior = new Map(current[name].map(record => [record.id, record]));
      project[name] = change.order.map(id => edits.get(id) || prior.get(id));
      if (project[name].some(record => !record)) return null;
    } else {
      project[name] = current[name].map(record => edits.get(record.id) || record);
    }
  }
  return project;
}

export function newestCanvasUpdate(pending, project, options) {
  const latest = !pending || Number(project.revision) >= Number(pending.project.revision);
  const retained = latest ? options : pending.options;
  return {
    project: latest ? project : pending.project,
    options: { ...retained, forceDrawer: options.forceDrawer || pending?.options.forceDrawer },
  };
}

const geometry = ['id', 'title', 'number', 'role', 'type', 'x', 'y', 'width', 'height', 'size', 'group_id', 'status',
  'hold_requested', 'archived', 'deleted', 'stale', 'superseded_by', 'owner_positioned', 'dashboard_position',
  'project_tree', 'file_tree_host'];
const steering = new Set(['comment.add', 'node.rate', 'question.answer', 'hold.request', 'attachment.preview_request']);
export const protectsCard = event => event.actor === 'user' && !event.acted_at && steering.has(event.kind);

export function canvasContentUpdate(previous, next) {
  if (!previous || ['id', 'name', 'kind', 'description', 'demo', 'groups', 'edges', 'questions', 'resources', '_scope']
    .some(key => previous[key] !== next[key])) return null;
  for (const key of ['settings', 'owner_positioned_nodes', 'owner_positioned_groups']) {
    if (JSON.stringify(previous[key]) !== JSON.stringify(next[key])) return null;
  }
  if (previous.nodes.length !== next.nodes.length) return null;
  const protectedIDs = project => project.events.filter(protectsCard).map(event => event.id).join(',');
  if (previous.events !== next.events && protectedIDs(previous) !== protectedIDs(next)) return null;
  const changed = new Map();
  for (const [index, node] of next.nodes.entries()) {
    const prior = previous.nodes[index];
    if (node === prior) continue;
    if (geometry.some(key => prior[key] !== node[key]) ||
        Boolean(prior.tags?.includes('canvas:history')) !== Boolean(node.tags?.includes('canvas:history'))) return null;
    changed.set(node.id, node);
  }
  return changed;
}

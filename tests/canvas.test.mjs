import assert from 'node:assert/strict';
import { test } from 'node:test';
import { currentCanvas, incrementalCanvasPositions, placeConnectedFolders } from '../web/folders.js';
import { moveConnectionEndpoints, routeConnection } from '../web/routing.js';
import { canvasContentUpdate, mergeCanvasUpdate, newestCanvasUpdate } from '../web/project-sync.js';
import { cameraTransform, canvasPresentation, cardPresentation } from '../web/canvas-camera.js';
import { dragPreview } from '../web/canvas-drag.js';
import { createCanvasFrames } from '../web/canvas-frame.js';
import { animateLayout } from '../web/canvas-motion.js';
import { createCardReveal, restoreCardScroll } from '../web/card-reveal.js';

function frameClock(stages) {
  let id = 0;
  const scheduled = new Map();
  const frames = createCanvasFrames(stages, callback => {
    scheduled.set(++id, callback);
    return id;
  }, key => scheduled.delete(key));
  return { frames, scheduled, tick(now) {
    const callbacks = [...scheduled.values()];
    scheduled.clear();
    for (const callback of callbacks) callback(now);
  } };
}

test('bursts coalesce camera, pointer, and map work into one ordered frame', () => {
  const { frames, scheduled, tick } = frameClock(['camera', 'pointer', 'project', 'map']);
  const calls = [];
  for (let frame = 0; frame < 500; frame++) {
    for (let sample = 0; sample < 32; sample++) {
      frames.schedule('pointer', () => {
        calls.push(['pointer', sample]);
        frames.schedule('map', () => calls.push(['map', sample]));
      });
      frames.schedule('camera', () => calls.push(['camera', sample]));
    }
    frames.schedule('project', () => calls.push(['project', frame]));
    assert.equal(scheduled.size, 1);
    tick(frame * 16);
    assert.deepEqual(calls.splice(0), [['camera', 31], ['pointer', 31], ['project', frame], ['map', 31]]);
    assert.equal(scheduled.size, 0);
  }
  frames.schedule('map', () => frames.schedule('camera', () => calls.push(['camera', 0])));
  tick(8000);
  assert.deepEqual(calls, []);
  assert.equal(scheduled.size, 1);
  assert.equal(frames.cancel('camera'), true);
  assert.equal(scheduled.size, 0);
});

test('drag previews preserve saved positions and translate members with their folder', () => {
  const saved = Object.freeze({ id: 'member', x: 10080, y: 20060, revision: 8 });
  const original = Object.freeze({ x: 10000, y: 20000, width: 620, height: 520 });
  const visible = Object.freeze({ x: 600, y: -300 });
  const drag = Object.freeze({ type: 'group', id: 'folder', original, visibleOrigin: visible, items: Object.freeze([saved]) });
  const preview = dragPreview(drag, 24, -12, .3);
  assert.deepEqual(preview.folder, { x: 680, y: -340 });
  assert.deepEqual(preview.cards.get(saved.id), { x: 760, y: -280 });
  assert.deepEqual(saved, { id: 'member', x: 10080, y: 20060, revision: 8 });
  const resized = dragPreview({ type: 'group-resize', original, side: 'nw' }, 10000, 10000, .5);
  assert.deepEqual(resized.folder, { x: 10400, y: 20420, width: 220, height: 100 });
});

test('layout animation cancellation restores styles and releases its frame once', () => {
  const { frames, scheduled } = frameClock(['layout']);
  const styles = new Map(), classes = new Set();
  const card = {
    dataset: { nodeId: 'card' },
    getBoundingClientRect: () => ({ left: 40, top: 30, width: 200, height: 100 }),
    style: { set transform(value) { styles.set('transform', value); }, removeProperty: key => styles.delete(key) },
  };
  const world = {
    querySelector: selector => ({ children: selector === '#nodes-layer' ? [card] : [] }),
    classList: { add: name => classes.add(name), remove: name => classes.delete(name) },
  };
  let completed = 0;
  const finish = animateLayout({ world, previous: {
    cards: new Map([['card', { left: 10, top: 30, width: 200, height: 100 }]]), folders: new Map(),
  }, routes: [], folderEndpoints: new Map(), zoom: .5, frames, onFinish: () => completed++ });
  assert.equal(scheduled.size, 1);
  assert.ok(styles.has('transform'));
  finish();
  finish();
  assert.equal(completed, 1);
  assert.equal(scheduled.size, 0);
  assert.equal(styles.size, 0);
  assert.equal(classes.size, 0);
});

test('late responses keep the newest deferred project and its drawer refresh', () => {
  const newest = { revision: 23 };
  let pending = newestCanvasUpdate(null, newest, {});
  pending = newestCanvasUpdate(pending, { revision: 21 }, { forceDrawer: true });
  assert.equal(pending.project, newest);
  assert.equal(pending.options.forceDrawer, true);
  pending = newestCanvasUpdate(pending, { revision: 24 }, {});
  assert.equal(pending.project.revision, 24);
  assert.equal(pending.options.forceDrawer, true);
});

test('restoring the detailed content keeps its scroll position', () => {
  const layout = new Map([['.node-main', {}], ['.run-table-scroll', {}], ['.card-storage', {}]]);
  const card = { querySelector: key => layout.get(key) };
  const scroll = { main: 110, tableTop: 28, tableLeft: 65, storage: 42 };
  restoreCardScroll(card, scroll);
  assert.deepEqual(layout.get('.run-table-scroll'), { scrollTop: 28, scrollLeft: 65 });
  assert.equal(layout.get('.node-main').scrollTop, 110);
  assert.equal(layout.get('.card-storage').scrollTop, 42);
});

test('content reveals cancel earlier opacity effects on rapid reversals', () => {
  const animations = [];
  const content = {
    animate(keyframes, timing) {
      assert.equal(timing.fill, 'both');
      assert.ok(keyframes[0].opacity > 0 && keyframes[1].opacity === 1);
      const animation = { keyframes, canceled: false, cancel() { this.canceled = true; } };
      animations.push(animation);
      return animation;
    },
  };
  const reveal = createCardReveal();
  reveal.start([content]);
  for (let index = 1; index <= 100; index++) {
    reveal.start([content]);
    const previous = animations[index - 1];
    assert.equal(previous.canceled, true);
    previous.onfinish();
    assert.equal(animations[index].canceled, false);
  }
  animations.at(-1).onfinish();
  assert.equal(animations.every(animation => animation.canceled), true);
});

test('the map boundary leaves the compact card detail level unchanged', () => {
  const before = canvasPresentation(.26, true, false, false, true);
  const after = canvasPresentation(.16, true, false, false, true);
  assert.equal(before.map, false);
  assert.equal(after.map, true);
  assert.equal(cardPresentation(before), 'overview');
  assert.equal(cardPresentation(after), 'overview');
});

test('zoom gestures retain the same card renderer and settle with hysteresis', () => {
  assert.deepEqual(canvasPresentation(.16, false, false, true, true), { overview: false, map: false });
  assert.deepEqual(canvasPresentation(.85, true, true, true, true), { overview: true, map: true });
  assert.deepEqual(canvasPresentation(.16, false, false, false, true), { overview: true, map: true });
  assert.deepEqual(canvasPresentation(.20, true, true, false, true), { overview: true, map: true });
  assert.deepEqual(canvasPresentation(.30, true, true, false, true), { overview: true, map: false });
  assert.deepEqual(canvasPresentation(.42, true, false, false, true), { overview: true, map: false });
  assert.deepEqual(canvasPresentation(.48, true, false, false, true), { overview: false, map: false });
});

test('rebasing a far section of canvas preserves screen coordinates', () => {
  assert.equal(cameraTransform({ x: 30, y: -14300, zoom: .5 }, { x: -1000, y: 28000 }),
    'translate3d(-470px, -300px, 0) scale(0.5)');
});

test('progress deltas reuse the graph and moved cards request full layout work', () => {
  const first = { id: 'first', x: 0, status: 'running' };
  const second = { id: 'second', x: 400, status: 'planned' };
  const edges = [{ id: 'flow', source: first.id, target: second.id }];
  const project = { id: 'project', revision: 4, nodes: [first, second], edges, groups: [], resources: [], questions: [], events: [] };
  const next = { ...second, progress: { current: 2, total: 8 } };
  const update = { base: 4, header: { id: 'project', revision: 5 }, collections: { nodes: { upsert: [next] } } };
  const merged = mergeCanvasUpdate(project, update);
  assert.equal(merged.nodes[0], first);
  assert.equal(merged.edges, edges);
  assert.deepEqual([...canvasContentUpdate(project, merged)], [[second.id, next]]);
  assert.equal(mergeCanvasUpdate(merged, update), null);
  assert.equal(canvasContentUpdate(project, { ...merged, nodes: [first, { ...next, x: 480 }] }), null);
  const trimmed = mergeCanvasUpdate(merged, { base: 5, header: { id: 'project', revision: 6 }, collections: { nodes: { order: [second.id] } } });
  assert.deepEqual(trimmed.nodes, [next]);
  assert.equal(canvasContentUpdate(merged, trimmed), null);
});

test('the current canvas retains dependencies and pending guidance while hiding old work', () => {
  const nodes = [
    { id: 'current' },
    { id: 'input', tags: ['canvas:history'] },
    { id: 'original', status: 'superseded' },
    { id: 'pending', stale: true },
    { id: 'old', tags: ['canvas:history'], group_id: 'old-group' },
  ];
  const entries = [{ id: 'old-group', collapsed: true }];
  const edges = [
    { source: 'original', target: 'input', relation: 'ancestry' },
    { source: 'input', target: 'current', relation: 'input' },
    { source: 'old', target: 'current', relation: 'evidence' },
  ];
  const view = currentCanvas(nodes, edges, { entries }, new Set(['pending']), false);
  assert.deepEqual(view.nodes.map(node => node.id), ['current', 'input', 'original', 'pending']);
  assert.deepEqual(view.folders, []);
  assert.deepEqual(currentCanvas(nodes, edges, { entries }, new Set(), true), { nodes, folders: entries });
});

test('pending work in a historical series restores only its relevant cards', () => {
  const nodes = [
    { id: 'current' }, { id: 'pending', group_id: 'part-1' }, { id: 'old', group_id: 'part-2' },
  ];
  const series = { id: 'history', title: 'Earlier runs', seriesChildren: [{ id: 'part-1' }, { id: 'part-2' }] };
  const entries = [series];
  assert.deepEqual(currentCanvas(nodes, [], { entries }, new Set(), false), { nodes: [nodes[0]], folders: [] });
  assert.deepEqual(currentCanvas(nodes, [], { entries }, new Set(['pending']), false), {
    nodes: nodes.slice(0, 2), folders: [series],
  });
});

test('closed folders move toward stronger links without overlapping or moving fixed items', () => {
  const cards = [
    { id: 'main', x: 0, y: 0, width: 400, height: 300 },
    { id: 'secondary', x: 1400, y: 0, width: 400, height: 300 },
  ];
  const groups = [
    { id: 'folder', collapsed: true, x: 800, y: 1900 },
    { id: 'fixed', collapsed: true, x: 50, y: 350 },
  ];
  const edges = [
    { source: 'main', target: 'group:folder', links: Array(16).fill({}) },
    { source: 'secondary', target: 'group:folder' },
  ];
  const positions = placeConnectedFolders(groups, cards, edges, new Map(), new Set(['fixed']), new Map());
  const folder = positions.get('folder');
  assert.ok(folder.x < 500 && Math.abs(folder.y) < 400);
  assert.equal(positions.has('fixed'), false);
  for (const obstacle of [...cards, { ...groups[1], width: 288, height: 88 }]) {
    assert.ok(folder.x + 288 <= obstacle.x || obstacle.x + obstacle.width <= folder.x ||
      folder.y + 88 <= obstacle.y || obstacle.y + obstacle.height <= folder.y);
  }
});

test('layout motion bends a route between the moving endpoints and restores the original route', () => {
  const source = { id: 'source', x: 0, y: 0, width: 110, height: 90 };
  const target = { id: 'target', x: 260, y: 140, width: 120, height: 100 };
  const route = routeConnection(source, target, [source, target], {}, [], true);
  assert.equal(moveConnectionEndpoints(route, route.start, route.end), route.path);
  const start = { x: 40, y: 220 }, end = { x: 200, y: 380 };
  const path = moveConnectionEndpoints(route, start, end);
  assert.ok(path.startsWith('M40,220 '));
  assert.ok(path.endsWith(' L200,380'));
  assert.doesNotMatch(path, /NaN|Infinity/);
});

test('a move or resize preserves settled cards and folders even if the new bounds overlap', () => {
  const box = (id, x, width = 100) => ({ id, key: id, x, y: 0, width, height: 80, autoPlace: true });
  const previous = new Map([
    ['reading', { x: 170, y: 0, savedX: 100, savedY: 0 }],
    ['moved', { x: 292, y: 0, savedX: 300, savedY: 0 }],
    ['folder', { x: 414, y: 0, savedX: 600, savedY: 0 }],
  ]);
  const items = [box('reading', 100, 210), box('moved', 289), box('folder', 600)];
  const edges = [{ source: 'moved', target: 'folder' }];
  assert.deepEqual(incrementalCanvasPositions(items, [], edges, previous), new Map([
    ['reading', previous.get('reading')],
    ['moved', { x: 289, y: 0, savedX: 289, savedY: 0 }],
    ['folder', previous.get('folder')],
  ]));
});

test('new connected items find free space beside established items', () => {
  const box = (id, x, y = 0) => ({ id, key: id, x, y, width: 100, height: 80, autoPlace: true });
  const positions = new Map([['source', { x: 0, y: 0, savedX: 400, savedY: 0 }]]);
  const items = [box('source', 400), box('new', 900), box('new-folder', 1240)];
  const edges = [{ source: 'source', target: 'new' }, { source: 'new', target: 'new-folder' }];
  const result = incrementalCanvasPositions(items, [box('fixed', 122)], edges, positions);
  assert.deepEqual(result.get('source'), positions.get('source'));
  assert.deepEqual(result.get('new'), { x: 244, y: 0, savedX: 900, savedY: 0 });
  assert.deepEqual(result.get('new-folder'), { x: 366, y: 0, savedX: 1240, savedY: 0 });
});

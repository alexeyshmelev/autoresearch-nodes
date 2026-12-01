const clamp = (value, low, high) => Math.max(low, Math.min(high, value));

function resizedFolder(original, side, x, y) {
  let left = original.x, top = original.y;
  let right = left + original.width, bottom = top + original.height;
  if (side.includes('w')) left = clamp(left + x, right - 20000, right - 220);
  if (side.includes('e')) right = clamp(right + x, left + 220, left + 20000);
  if (side.includes('n')) top = clamp(top + y, bottom - 20000, bottom - 100);
  if (side.includes('s')) bottom = clamp(bottom + y, top + 100, top + 20000);
  return { x: Math.round(left), y: Math.round(top), width: Math.round(right - left), height: Math.round(bottom - top) };
}

export function dragPreview(drag, dx, dy, zoom) {
  const x = dx / zoom, y = dy / zoom;
  const cards = new Map();
  let folder = null;
  if (drag.type === 'group-resize') {
    folder = resizedFolder(drag.original, drag.side, x, y);
  } else if (drag.type === 'resize') {
    const { width, height } = drag.original;
    cards.set(drag.id, { width: Math.round(clamp(width + x, 220, 850)), height: Math.round(clamp(height + y, 165, 1000)) });
  } else {
    const move = (origin, offsetX = 0, offsetY = 0) => ({
      x: Math.round(origin.x + x + offsetX), y: Math.round(origin.y + y + offsetY),
    });
    const offsetX = drag.visibleOrigin ? drag.visibleOrigin.x - drag.original.x : 0;
    const offsetY = drag.visibleOrigin ? drag.visibleOrigin.y - drag.original.y : 0;
    for (const item of drag.items) cards.set(item.id, move(item.position || item, offsetX, offsetY));
    if (drag.type === 'group') folder = move(drag.visibleOrigin);
  }
  return { cards, folder };
}

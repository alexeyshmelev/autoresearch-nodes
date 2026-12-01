export function canvasPresentation(zoom, overview, map, navigating, supportsMap) {
  if (navigating) return { overview, map };
  return {
    overview: zoom < (overview ? .46 : .38),
    map: supportsMap && zoom <= (map ? .22 : .18),
  };
}

export function cardPresentation({ overview }) {
  return overview ? 'overview' : 'detail';
}

export function cameraTransform({ x, y, zoom }, origin) {
  return `translate3d(${x + origin.x * zoom}px, ${y + origin.y * zoom}px, 0) scale(${zoom})`;
}

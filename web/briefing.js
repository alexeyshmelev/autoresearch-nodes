// Keep existing project, card, and storage links usable after moving navigation to the canvas.
const source = new URLSearchParams(location.search);
const section = new URLSearchParams(location.hash.slice(1));
const target = new URLSearchParams();
for (const key of ['project', 'card', 'focus']) {
  if (source.has(key)) target.set(key, source.get(key));
}
if (section.get('section') === 'files') {
  target.set('storage', section.get('directory') === '1' ? 'directory' : 'recorded');
  if (section.has('host')) target.set('host', section.get('host'));
}
location.replace(target.size ? '/?' + target : '/');

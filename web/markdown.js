const escape = value => String(value ?? '').replace(/[&<>"']/g, character => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[character]));

function linkTarget(value, basePath) {
  if (/^(https?:|mailto:)/i.test(value)) {
    try {
      const url = new URL(value);
      if (['http:', 'https:', 'mailto:'].includes(url.protocol)) return { url: url.href };
    } catch { return null; }
  }
  if (value.startsWith('/') && !value.startsWith('//') && !basePath) return { url: value };
  if (!basePath || value.startsWith('#') || /[\x00-\x20]/.test(value) || /^[a-z]+:/i.test(value)) return null;
  const parts = basePath.split('/').slice(0, -1);
  for (const part of value.split('#')[0].split('/')) {
    if (!part || part === '.') continue;
    if (part === '..') parts.pop(); else parts.push(part);
  }
  return { path: parts.join('/') };
}
function inline(source, basePath, renderLink) {
  const pattern = /`([^`\n]+)`|(!?)\[([^\]]*)\]\(([^\s)]+)\)|\*\*([^*\n]+)\*\*|__([^_\n]+)__|\*([^*\n]+)\*/g;
  let result = '', lastIndex = 0;
  for (const match of source.matchAll(pattern)) {
    result += escape(source.slice(lastIndex, match.index));
    if (match[1]) result += `<code>${escape(match[1])}</code>`;
    else if (match[4]) {
      const target = linkTarget(match[4], basePath);
      const text = escape(match[3] || match[4]);
      const custom = renderLink?.(match[4], match[3] || match[4], Boolean(match[2]));
      if (custom != null) result += custom;
      else if (target?.path) result += `<button class="markdown-link" data-action="skill-open" data-path="${escape(target.path)}">${text}</button>`;
      else if (target?.url) {
        const url = new URL(target.url, location.origin);
        if (match[2] && url.origin === location.origin) result += `<img src="${escape(target.url)}" alt="${text}" loading="lazy">`;
        else result += `<a href="${escape(target.url)}" target="_blank" rel="noopener noreferrer">${text}</a>`;
      } else result += text;
    } else if (match[5] || match[6]) result += `<strong>${escape(match[5] || match[6])}</strong>`;
    else result += `<em>${escape(match[7])}</em>`;
    lastIndex = match.index + match[0].length;
  }
  return result + escape(source.slice(lastIndex));
}

export function renderMarkdown(value, { basePath = '', renderLink } = {}) {
  const renderInline = source => inline(source, basePath, renderLink);
  const lines = String(value || '').replaceAll('\r\n', '\n').split('\n');
  const output = [];
  let paragraph = [], list = [], listType = '', code = null, language = '';
  const flushParagraph = () => {
    if (paragraph.length) output.push(`<p>${renderInline(paragraph.join('\n')).replaceAll('\n', '<br>')}</p>`);
    paragraph = [];
  };
  const flushList = () => {
    if (list.length) output.push(`<${listType}>${list.map(item => `<li>${renderInline(item)}</li>`).join('')}</${listType}>`);
    list = []; listType = '';
  };
  const flush = () => { flushParagraph(); flushList(); };
  for (let index = 0; index < lines.length; index++) {
    const line = lines[index];
    if (code !== null) {
      if (/^\s*```/.test(line)) {
        output.push(`<pre${language ? ` data-language="${escape(language)}"` : ''}><code>${escape(code.join('\n'))}</code></pre>`);
        code = null;
      } else code.push(line);
      continue;
    }
    const fence = line.match(/^\s*```(.*)$/);
    if (fence) { flush(); code = []; language = fence[1].trim(); continue; }
    if (!line.trim()) { flush(); continue; }
    const heading = line.match(/^(#{1,6})\s+(.+)$/);
    if (heading) { flush(); const level = heading[1].length; output.push(`<h${level}>${renderInline(heading[2])}</h${level}>`); continue; }
    if (/^\s*([-*_])(?:\s*\1){2,}\s*$/.test(line)) { flush(); output.push('<hr>'); continue; }
    if (line.includes('|') && /^\s*\|?\s*:?-{3,}/.test(lines[index + 1] || '')) {
      flush();
      const cells = row => row.trim().replace(/^\||\|$/g, '').split('|').map(cell => cell.trim());
      const header = cells(line);
      index += 2;
      const rows = [];
      while (index < lines.length && lines[index].includes('|') && lines[index].trim()) {
        rows.push(cells(lines[index])); index++;
      }
      index--;
      output.push(`<div class="markdown-table"><table><thead><tr>${header.map(cell => `<th>${renderInline(cell)}</th>`).join('')}</tr></thead><tbody>${rows.map(row => `<tr>${row.map(cell => `<td>${renderInline(cell)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`);
      continue;
    }
    const item = line.match(/^\s*(?:([-+*])|\d+\.)\s+(.+)$/);
    if (item) {
      flushParagraph();
      const type = item[1] ? 'ul' : 'ol';
      if (listType && listType !== type) flushList();
      listType = type; list.push(item[2]); continue;
    }
    flushList();
    if (/^>\s?/.test(line)) { flushParagraph(); output.push(`<blockquote>${renderInline(line.replace(/^>\s?/, ''))}</blockquote>`); continue; }
    paragraph.push(line);
  }
  flush();
  if (code !== null) output.push(`<pre><code>${escape(code.join('\n'))}</code></pre>`);
  return output.join('\n');
}

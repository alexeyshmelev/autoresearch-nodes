export function restoreCardScroll(card, scroll) {
  if (!scroll) return;
  const main = card.querySelector('.node-main');
  const table = card.querySelector('.run-table-scroll');
  const storage = card.querySelector('.card-storage');
  if (main) main.scrollTop = scroll.main;
  if (table) { table.scrollTop = scroll.tableTop; table.scrollLeft = scroll.tableLeft; }
  if (storage) storage.scrollTop = scroll.storage;
}

export function createCardReveal() {
  const active = new Set();

  function cancel() {
    for (const animation of active) animation.cancel();
    active.clear();
  }

  return {
    cancel,
    start(contents) {
      cancel();
      for (const content of contents) {
        if (typeof content.animate !== 'function') continue;
        const animation = content.animate([{ opacity: .72 }, { opacity: 1 }], {
          duration: 140, easing: 'ease-out', fill: 'both',
        });
        active.add(animation);
        animation.onfinish = () => { if (active.delete(animation)) animation.cancel(); };
      }
    },
  };
}

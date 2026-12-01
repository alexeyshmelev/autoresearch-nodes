export function createCanvasFrames(stages, requestFrame, cancelFrame) {
  const pending = new Map();
  let frame = null;
  let painting = false;

  function request() {
    if (pending.size && frame === null && !painting) frame = requestFrame(paint);
  }

  function paint(now) {
    frame = null;
    painting = true;
    try {
      for (const stage of stages) {
        const work = pending.get(stage);
        if (!work) continue;
        pending.delete(stage);
        work(now);
      }
    } finally {
      painting = false;
      request();
    }
  }

  return {
    schedule(stage, work) {
      if (!stages.includes(stage)) throw new RangeError(`Unknown canvas frame stage: ${stage}`);
      pending.set(stage, work);
      request();
    },
    cancel(stage) {
      const removed = pending.delete(stage);
      if (!pending.size && frame !== null) {
        cancelFrame(frame);
        frame = null;
      }
      return removed;
    },
  };
}

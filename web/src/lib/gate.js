/**
 * Optimistic changes and server events meet here. While a request for an item is under way, events about
 * that item wait, so the echo of an older change cannot undo a newer one on screen. The last one wins at the end.
 */
export function createGate(apply) {
  const busy = new Map(); // id -> requests under way
  const held = new Map(); // id -> last event that arrived meanwhile

  return {
    /** The items that may be applied now. */
    pass(items) {
      if (!busy.size) return items;
      return items.filter((item) => {
        if (!busy.has(item.id)) return true;
        held.set(item.id, item);
        return false;
      });
    },

    /** Runs `request`; on failure calls `undo` and throws again. */
    async run(ids, request, undo) {
      for (const id of ids) busy.set(id, (busy.get(id) ?? 0) + 1);
      try {
        return await request();
      } catch (error) {
        undo?.();
        throw error;
      } finally {
        const ready = [];
        for (const id of ids) {
          const left = busy.get(id) - 1;
          if (left > 0) {
            busy.set(id, left);
            continue;
          }
          busy.delete(id);
          if (held.has(id)) ready.push(held.get(id));
          held.delete(id);
        }
        if (ready.length) apply(ready);
      }
    },
  };
}

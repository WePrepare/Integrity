/**
 * FR-18.5, the browser half: when this page stops being in front, and for how long. One absence is one event, however
 * many blur and visibility events the browser fires for it. Nothing else is watched.
 */

export interface AwayEvent {
  kind: "blur";
  at_ms: number;
  duration_ms: number;
}

export interface Watched {
  window: EventTarget;
  document: EventTarget & { hidden: boolean; hasFocus(): boolean };
}

/** Shorter than this is focus flickering (a menu, a browser prompt), not somebody looking elsewhere. */
export const MIN_AWAY_MS = 1_000;

export interface CollectorOptions {
  watched: Watched;
  /** Wall clock, so a session resumed after a refresh keeps the same timeline. */
  now: () => number;
  startedAt: number;
  send: (events: AwayEvent[]) => Promise<unknown>;
  /** Focus has not landed yet when `blur` fires (clicking into a frame), so look one tick later. */
  defer?: (fn: () => void) => void;
}

export function startCollector({ watched, now, startedAt, send, defer = (fn) => void setTimeout(fn, 0) }: CollectorOptions) {
  const { window, document } = watched;
  let since: number | null = null;
  let stopped = false;
  let waiting: AwayEvent[] = [];
  let chain: Promise<void> = Promise.resolve();

  const flush = () => {
    chain = chain.then(async () => {
      if (!waiting.length) return;
      const batch = waiting;
      waiting = [];
      try {
        await send(batch);
      } catch {
        waiting = [...batch, ...waiting];
      }
    });
    return chain;
  };

  const close = (at: number) => {
    if (since === null) return;
    const duration_ms = at - since;
    if (duration_ms >= MIN_AWAY_MS) waiting.push({ kind: "blur", at_ms: Math.max(0, since - startedAt), duration_ms });
    since = null;
  };

  const look = () => {
    const at = now();
    defer(() => {
      if (stopped) return;
      const away = document.hidden || !document.hasFocus();
      if (away) since ??= at;
      else if (since !== null) {
        close(at);
        void flush();
      }
    });
  };

  const listening: [EventTarget, string][] = [
    [window, "blur"],
    [window, "focus"],
    [document, "visibilitychange"],
  ];
  listening.forEach(([target, name]) => target.addEventListener(name, look));

  return {
    /** Stop watching and send what is left. False when something could not be sent. */
    async stop(): Promise<boolean> {
      stopped = true;
      listening.forEach(([target, name]) => target.removeEventListener(name, look));
      close(now());
      await flush();
      return waiting.length === 0;
    },
  };
}

/**
 * Mode gating in the browser (spec 6.1). Practice sends and stores nothing; proctored does nothing before consent.
 * The open session is remembered for this tab, so a refresh resumes it instead of opening another.
 */

import type { Mode } from "./types";

export interface Live {
  sessionId: string;
  startedAt: number;
}

export type Store = Pick<Storage, "getItem" | "setItem" | "removeItem">;

export interface OpenBody {
  host_interview_id?: string;
  candidate_id: string;
  mode: Mode;
  consent: boolean;
  collectors: ("focus" | "paste_editor")[];
}

export interface StartOptions {
  /** A host session ID keeps separate interviews from sharing an Integrity record. */
  scope?: string;
  candidateId: string;
  mode: Mode;
  consent: boolean;
  /** The host has a code editor that reports pastes to the server. */
  pasteWatched?: boolean;
  post: (body: OpenBody) => Promise<{ session_id: string; collecting: boolean }>;
  now: () => number;
  store: Store;
}

const key = (candidateId: string, mode: Mode, scope?: string) =>
  scope ? `m18:interview:${candidateId}:${mode}:${scope}` : `m18:live:${candidateId}:${mode}`;
const opening = new Map<string, Promise<Live | null>>();

export function loadLive(store: Store, candidateId: string, mode: Mode, scope?: string): Live | null {
  try {
    const found = JSON.parse(store.getItem(key(candidateId, mode, scope)) ?? "null") as Partial<Live> | null;
    return found?.sessionId && typeof found.startedAt === "number"
      ? { sessionId: found.sessionId, startedAt: found.startedAt }
      : null;
  } catch {
    return null;
  }
}

export function clearLive(store: Store, candidateId: string, mode: Mode, scope?: string): void {
  store.removeItem(key(candidateId, mode, scope));
}

export function startLive(o: StartOptions): Promise<Live | null> {
  if (o.mode === "practice" || (o.mode === "proctored" && !o.consent)) return Promise.resolve(null);
  const found = loadLive(o.store, o.candidateId, o.mode, o.scope);
  if (found) return Promise.resolve(found);

  const id = key(o.candidateId, o.mode, o.scope);
  const pending = opening.get(id);
  if (pending) return pending;

  const started = o
    .post({
      candidate_id: o.candidateId,
      ...(o.scope ? { host_interview_id: o.scope } : {}),
      mode: o.mode,
      consent: o.mode === "proctored",
      collectors: o.pasteWatched ? ["focus", "paste_editor"] : ["focus"],
    })
    .then((reply) => {
      if (!reply.collecting) return null;
      const live = { sessionId: reply.session_id, startedAt: o.now() };
      o.store.setItem(id, JSON.stringify(live));
      return live;
    })
    .finally(() => opening.delete(id));
  opening.set(id, started);
  return started;
}

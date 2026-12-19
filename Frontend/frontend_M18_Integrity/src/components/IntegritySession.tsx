/**
 * What a host module wraps its screen in. Practice renders the content and does nothing else. Self-check starts at once.
 * Proctored shows consent first and the recording bar throughout. Collection stops when `end()` is called or the
 * wrapper leaves the page.
 */

import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";

import { Button, ErrorNote, Spinner, detailOf } from "@ai/core";

import { openSession, sendEvents } from "../api";
import { startCollector } from "../collector";
import { type Live, type Store, clearLive, loadLive, startLive } from "../session";
import type { Mode } from "../types";
import { ProctoringConsent } from "./ProctoringConsent";
import { RecordingIndicator } from "./RecordingIndicator";

export interface Ended {
  sessionId: string;
  /** False when an absence could not be sent. */
  allSent: boolean;
}

type End = () => Promise<Ended | null>;

const memory = new Map<string, string>();
const fallback: Store = {
  getItem: (k) => memory.get(k) ?? null,
  setItem: (k, v) => void memory.set(k, v),
  removeItem: (k) => void memory.delete(k),
};

export function tabStore(): Store {
  try {
    return typeof window === "undefined" ? fallback : window.sessionStorage;
  } catch {
    return fallback; // blocked site data: a refresh then starts a new session
  }
}

export function IntegritySession({
  candidateId,
  mode,
  scope,
  pasteWatched = false,
  onDecline,
  children,
}: {
  candidateId: string;
  mode: Mode;
  scope?: string;
  pasteWatched?: boolean;
  onDecline: () => void;
  children: ReactNode | ((end: End, integritySessionId: string | null) => ReactNode);
}) {
  const [live, setLive] = useState<Live | null>(() => (mode === "practice" ? null : loadLive(tabStore(), candidateId, mode, scope)));
  const [consent, setConsent] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [over, setOver] = useState(false);
  const collector = useRef<ReturnType<typeof startCollector> | null>(null);
  const ready = mode === "self_assessed" || (mode === "proctored" && consent);

  const open = useCallback(() => {
    setError(null);
    startLive({ candidateId, mode, scope, consent, pasteWatched, post: openSession, now: Date.now, store: tabStore() })
      .then((started) => {
        if (started) setLive(started);
        else setError(new Error("The integrity service did not start collecting."));
      }, setError);
  }, [candidateId, mode, scope, consent, pasteWatched]);

  useEffect(() => {
    if (!live && ready) open();
  }, [live, ready, open]);

  useEffect(() => {
    if (!live) return;
    const running = startCollector({
      watched: { window, document },
      now: Date.now,
      startedAt: live.startedAt,
      send: (events) => sendEvents(live.sessionId, events),
    });
    collector.current = running;
    return () => void running.stop();
  }, [live]);

  const end: End = async () => {
    if (!live) return null;
    const allSent = (await collector.current?.stop()) ?? true;
    clearLive(tabStore(), candidateId, mode, scope);
    setOver(true); // nothing is watched any more, so the bar must not claim it is (FR-18.3)
    return { sessionId: live.sessionId, allSent };
  };

  const content = () => (typeof children === "function" ? children(end, live?.sessionId ?? null) : children);

  if (mode === "practice") return <>{content()}</>;
  if (!live) {
    if (mode === "proctored" && !consent) {
      return <ProctoringConsent pasteWatched={pasteWatched} onAccept={() => setConsent(true)} onDecline={onDecline} />;
    }
    return error ? (
      <div className="space-y-3">
        <ErrorNote message="The session could not be started." detail={detailOf(error, "The integrity service did not answer.")} onRetry={open} />
        <Button variant="secondary" onClick={onDecline}>Go back</Button>
      </div>
    ) : (
      <Spinner label="Starting the session" />
    );
  }
  return (
    <>
      {mode === "proctored" && !over && <RecordingIndicator pasteWatched={pasteWatched} />}
      {content()}
    </>
  );
}

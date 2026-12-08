/** /integrity — a student's past sessions, and the way into a self-check. */

import { Link, useNavigate } from "react-router-dom";

import { Button, Card, EmptyState, ErrorNote, PageHeader, Spinner, candidateIdOf, useSession } from "@ai/core";

import { useSessions } from "../api";
import { clearLive } from "../session";
import { BAND_LABEL, MODE_LABEL, when } from "../words";
import { tabStore } from "./IntegritySession";

export function IntegrityHome({ preview }: { preview: boolean }) {
  const cid = candidateIdOf(useSession());
  const sessions = useSessions(cid);
  const go = useNavigate();
  if (!cid) return <p className="p-8 text-ink-soft">This page is a student's own record. Sign in as a student to see it.</p>;

  const start = (path: string, mode: "self_assessed" | "proctored") => {
    clearLive(tabStore(), cid, mode); // "start" means a new session; a refresh on the page itself resumes
    go(path);
  };

  return (
    <div className="mx-auto w-full max-w-3xl px-6 py-6">
      <PageHeader
        eyebrow="Integrity"
        title="What a proctored test would notice"
        subtitle="Try it on yourself first. Practice elsewhere on the platform is never watched."
      />
      <div className="mt-6 space-y-4">
        <div className="flex flex-wrap gap-3">
          <Button onClick={() => start("/integrity/check", "self_assessed")}>Start a self-check</Button>
          {preview && (
            <Button variant="secondary" onClick={() => start("/integrity/preview", "proctored")}>
              Preview a proctored session
            </Button>
          )}
        </div>
        <Card title="Your sessions">
          {sessions.isLoading ? (
            <Spinner label="Loading" />
          ) : sessions.isError ? (
            <ErrorNote message="Your sessions could not be loaded." onRetry={() => sessions.refetch()} />
          ) : !sessions.data?.length ? (
            <EmptyState title="Nothing yet">Sessions you were watched in appear here.</EmptyState>
          ) : (
            <ul className="divide-y divide-line">
              {sessions.data.map((s) => (
                <li key={s.session_id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                  <span className="text-ink">
                    {MODE_LABEL[s.mode]} · {when(s.created_at)} · {BAND_LABEL[s.band]} ({s.flags} noted)
                  </span>
                  <Link to={`/integrity/sessions/${s.session_id}`} className="text-brand underline">
                    Open
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </div>
  );
}

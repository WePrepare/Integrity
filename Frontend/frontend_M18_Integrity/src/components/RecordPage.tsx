/** /integrity/sessions/:sessionId — the full disclosure. Kept on its own page, away from any interview results. */

import { useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";

import { Button, Card, EmptyState, ErrorNote, PageHeader, Spinner, detailOf } from "@ai/core";

import { useAppeals, useAttestation, useDeleteRecord, useFileAppeal, useRecord } from "../api";
import { BAND_LABEL, MODE_LABEL } from "../words";
import { AttestationView } from "./AttestationView";
import { SignalCard } from "./SignalCard";

export function RecordPage() {
  const sid = useParams().sessionId!;
  const unsent = (useLocation().state as { unsent?: boolean } | null)?.unsent;
  const record = useRecord(sid);
  const appeals = useAppeals(sid);
  const attestation = useAttestation(sid, record.data?.mode === "proctored");
  const file = useFileAppeal();
  const remove = useDeleteRecord();
  const [confirming, setConfirming] = useState(false);
  const go = useNavigate();

  if (record.isLoading) return <Spinner label="Loading this session" />;
  if (!record.data) return <ErrorNote message="This session could not be loaded." detail={detailOf(record.error, "It may have been deleted.")} />;
  const { mode, signals, band } = record.data;

  return (
    <div className="mx-auto w-full max-w-3xl px-6 py-6">
      <PageHeader
        eyebrow={MODE_LABEL[mode]}
        title="A note about this session"
        subtitle={mode === "proctored" ? "Shown to you and your placement cell." : "Only you can see this."}
      />
      <div className="mt-6 space-y-4">
        <p className="font-semibold text-ink">{BAND_LABEL[band]}</p>
        {unsent && <p role="alert" className="text-sm text-ink">Something recorded in this tab could not be sent, so this list may be short.</p>}
        {signals.length === 0 && <EmptyState title="Nothing was noticed">This window was not recorded leaving the front.</EmptyState>}
        {signals.map((s) => (
          <SignalCard
            key={s.id}
            signal={s}
            mode={mode}
            appeal={appeals.data?.find((a) => a.signal_id === s.id)}
            busy={file.isPending}
            error={file.isError && file.variables?.signalId === s.id ? detailOf(file.error, "Not sent. Try again.") : undefined}
            onAppeal={(statement) => file.mutate({ signalId: s.id, statement })}
          />
        ))}
        {attestation.data && <AttestationView attestation={attestation.data} />}

        <Card title="Delete this record">
          <p className="text-sm text-ink-soft">Removes the flags, any appeal and the session. This cannot be undone.</p>
          <div className="mt-3 flex flex-wrap gap-2">
            {confirming ? (
              <>
                <Button size="sm" disabled={remove.isPending} onClick={() => remove.mutate(sid, { onSuccess: () => go("/integrity") })}>
                  Delete for good
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setConfirming(false)}>
                  Keep it
                </Button>
              </>
            ) : (
              <Button size="sm" variant="secondary" onClick={() => setConfirming(true)}>
                Delete
              </Button>
            )}
          </div>
          {remove.isError && <p role="alert" className="mt-2 text-sm text-red-700">{detailOf(remove.error, "Not deleted.")}</p>}
        </Card>
        <Link to="/integrity" className="text-brand underline">All sessions</Link>
      </div>
    </div>
  );
}

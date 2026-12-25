/** M18 API client: one call per student or staff route. The service-only routes are for other backends. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@ai/core";

import type { AwayEvent } from "./collector";
import type { OpenBody } from "./session";
import type { Appeal, Attestation, QueueItem, SessionRecord, SessionSummary, ToRead } from "./types";

const M18 = "/v1/integrity";

export const openSession = (body: OpenBody) => api.post<{ session_id: string; collecting: boolean }>(`${M18}/sessions`, body);
export const sendEvents = (sid: string, events: AwayEvent[]) => api.post(`${M18}/${sid}/telemetry`, { events });

export const m18Keys = {
  sessions: (cid: string) => ["m18", "sessions", cid] as const,
  record: (sid: string) => ["m18", "record", sid] as const,
  appeals: (sid: string) => ["m18", "appeals", sid] as const,
  attestation: (sid: string) => ["m18", "attestation", sid] as const,
  queue: ["m18", "queue"] as const,
  toRead: ["m18", "to-read"] as const,
};

export function useSessions(cid: string | null) {
  return useQuery({
    queryKey: m18Keys.sessions(cid ?? ""),
    queryFn: () => api.get<SessionSummary[]>(`${M18}/candidates/${cid}/sessions`),
    enabled: !!cid,
    staleTime: 0,
  });
}

export function useRecord(sid: string) {
  return useQuery({ queryKey: m18Keys.record(sid), queryFn: () => api.get<SessionRecord>(`${M18}/${sid}`), staleTime: 0, retry: false });
}

export function useAppeals(sid: string) {
  return useQuery({ queryKey: m18Keys.appeals(sid), queryFn: () => api.get<Appeal[]>(`${M18}/${sid}/appeals`), staleTime: 0 });
}

export function useAttestation(sid: string, enabled: boolean) {
  return useQuery({
    queryKey: m18Keys.attestation(sid),
    queryFn: () => api.get<Attestation>(`${M18}/${sid}/attestation`),
    enabled,
    staleTime: 0,
  });
}

export function useFileAppeal() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (b: { signalId: string; statement: string }) =>
      api.post<Appeal>(`${M18}/signals/${b.signalId}/appeal`, { statement: b.statement }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["m18"] }),
  });
}

export function useDeleteRecord() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (sid: string) => api.del(`${M18}/${sid}`),
    onSuccess: (_, sid) => {
      qc.removeQueries({ queryKey: m18Keys.record(sid) });
      return qc.invalidateQueries({ queryKey: ["m18", "sessions"] });
    },
  });
}

export function useQueue() {
  return useQuery({ queryKey: m18Keys.queue, queryFn: () => api.get<QueueItem[]>(`${M18}/appeals/queue`), staleTime: 0, retry: false });
}

export function useToRead() {
  return useQuery({ queryKey: m18Keys.toRead, queryFn: () => api.get<ToRead[]>(`${M18}/reviews/queue`), staleTime: 0, retry: false });
}

export function useResolve() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (b: { appealId: string; outcome: "upheld" | "dismissed"; note: string }) =>
      api.post<Appeal>(`${M18}/appeals/${b.appealId}/resolve`, { outcome: b.outcome, note: b.note }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["m18"] }),
  });
}

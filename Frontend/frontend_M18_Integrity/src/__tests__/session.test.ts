/** Mode gating in the browser (spec 6.1): practice does nothing, proctored does nothing before consent. */

import { describe, expect, it } from "vitest";

import { clearLive, loadLive, startLive, type OpenBody } from "../session";

function deps() {
  const data = new Map<string, string>();
  const store = {
    getItem: (k: string) => data.get(k) ?? null,
    setItem: (k: string, v: string) => void data.set(k, v),
    removeItem: (k: string) => void data.delete(k),
  };
  const posted: OpenBody[] = [];
  const post = async (body: OpenBody) => {
    posted.push(body);
    return { session_id: `s${posted.length}`, collecting: true };
  };
  return { data, store, posted, post, now: () => 5_000 };
}

describe("startLive", () => {
  it("sends and stores nothing in practice", async () => {
    const d = deps();
    expect(await startLive({ candidateId: "a", mode: "practice", consent: true, ...d })).toBeNull();
    expect(d.posted).toEqual([]);
    expect(d.data.size).toBe(0);
  });

  it("sends nothing for a proctored session without consent", async () => {
    const d = deps();
    expect(await startLive({ candidateId: "b", mode: "proctored", consent: false, ...d })).toBeNull();
    expect(d.posted).toEqual([]);
  });

  it("declares only what is watched", async () => {
    const d = deps();
    await startLive({ candidateId: "c", mode: "proctored", consent: true, ...d });
    await startLive({ candidateId: "d", mode: "self_assessed", consent: false, pasteWatched: true, ...d });
    expect(d.posted.map((p) => p.collectors)).toEqual([["focus"], ["focus", "paste_editor"]]);
  });

  it("opens one session when asked twice at once, and resumes it after a refresh", async () => {
    const d = deps();
    const ask = () => startLive({ candidateId: "e", mode: "self_assessed", consent: false, ...d });
    const [one, two] = await Promise.all([ask(), ask()]);
    const after = await ask();
    expect(d.posted).toHaveLength(1);
    expect([one, two, after]).toEqual(Array(3).fill({ sessionId: "s1", startedAt: 5_000 }));
    clearLive(d.store, "e", "self_assessed");
    expect(loadLive(d.store, "e", "self_assessed")).toBeNull();
  });

  it("keeps two interviews for the same student and mode separate", async () => {
    const d = deps();
    const options = { candidateId: "student", mode: "proctored", consent: true, ...d } as const;
    const [first, second] = await Promise.all([
      startLive({ ...options, scope: "first" }),
      startLive({ ...options, scope: "second" }),
    ]);
    expect(first?.sessionId).not.toBe(second?.sessionId);
    expect(loadLive(d.store, "student", "proctored", "first")).toEqual(first);
    clearLive(d.store, "student", "proctored", "first");
    expect(loadLive(d.store, "student", "proctored", "second")).toEqual(second);
    expect(d.posted).toHaveLength(2);
  });
});

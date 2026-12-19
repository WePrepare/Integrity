/** The browser half of FR-18.5: one absence is one event, and nothing is invented. */

import { describe, expect, it } from "vitest";

import { startCollector, type AwayEvent } from "../collector";

function page(defer: (fn: () => void) => void = (fn) => fn()) {
  const window = new EventTarget();
  const document = Object.assign(new EventTarget(), { hidden: false, focused: true, hasFocus: () => document.focused });
  let t = 10_000;
  const sent: AwayEvent[][] = [];
  let failing = false;
  const collector = startCollector({
    watched: { window, document },
    now: () => t,
    startedAt: 10_000,
    defer,
    send: async (events) => {
      if (failing) throw new TypeError("offline");
      sent.push(events);
    },
  });
  const at = (ms: number) => (t = 10_000 + ms);
  const leave = () => {
    document.focused = false;
    window.dispatchEvent(new Event("blur"));
    document.hidden = true;
    document.dispatchEvent(new Event("visibilitychange"));
  };
  const back = () => {
    document.hidden = false;
    document.dispatchEvent(new Event("visibilitychange"));
    document.focused = true;
    window.dispatchEvent(new Event("focus"));
  };
  return { window, sent, collector, at, leave, back, offline: (v: boolean) => (failing = v) };
}

const settle = () => new Promise((r) => setTimeout(r, 0));

describe("collector", () => {
  it("reports one absence once, with when and how long", async () => {
    const p = page();
    p.at(2_000);
    p.leave();
    p.at(24_000);
    p.back();
    await settle();
    expect(p.sent).toEqual([[{ kind: "blur", at_ms: 2_000, duration_ms: 22_000 }]]);
  });

  it("ignores a blur while the page still has focus, such as clicking into a frame", async () => {
    const p = page();
    p.window.dispatchEvent(new Event("blur"));
    p.at(5_000);
    p.window.dispatchEvent(new Event("focus"));
    await settle();
    expect(p.sent).toEqual([]);
  });

  it("keeps an absence it could not send and sends it with the next", async () => {
    const p = page();
    p.offline(true);
    p.at(1_000);
    p.leave();
    p.at(3_000);
    p.back();
    await settle();
    p.offline(false);
    p.at(8_000);
    p.leave();
    p.at(9_000);
    p.back();
    await settle();
    expect(p.sent).toEqual([
      [
        { kind: "blur", at_ms: 1_000, duration_ms: 2_000 },
        { kind: "blur", at_ms: 8_000, duration_ms: 1_000 },
      ],
    ]);
  });

  it("closes an absence still open when stopped, and then watches nothing", async () => {
    const p = page();
    p.at(4_000);
    p.leave();
    p.at(6_000);
    expect(await p.collector.stop()).toBe(true);
    p.back();
    p.leave();
    p.back();
    await settle();
    expect(p.sent).toEqual([[{ kind: "blur", at_ms: 4_000, duration_ms: 2_000 }]]);
  });

  it("ignores a deferred focus check after the host has unmounted", async () => {
    const deferred: (() => void)[] = [];
    const p = page((fn) => deferred.push(fn));
    p.leave();
    await p.collector.stop();
    deferred.forEach((fn) => fn());
    p.at(5_000);
    await p.collector.stop();
    expect(p.sent).toEqual([]);
  });

  it("does not report a flicker of under a second", async () => {
    const p = page();
    p.at(2_000);
    p.leave();
    p.at(2_400);
    p.back();
    await settle();
    expect(await p.collector.stop()).toBe(true);
    expect(p.sent).toEqual([]);
  });

  it("says so when something could not be sent", async () => {
    const p = page();
    p.offline(true);
    p.leave();
    p.at(1_000);
    expect(await p.collector.stop()).toBe(false);
  });

  it("stopping twice is harmless, as when a host calls end() and then leaves the page", async () => {
    const p = page();
    p.at(1_000);
    p.leave();
    p.at(4_000);
    expect(await p.collector.stop()).toBe(true);
    expect(await p.collector.stop()).toBe(true);
    await settle();
    expect(p.sent).toEqual([[{ kind: "blur", at_ms: 1_000, duration_ms: 3_000 }]]);
  });
});

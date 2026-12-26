import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../../src/renderer/lib/api";
import { usePolling } from "../../src/renderer/lib/hooks";
import { FORGET_AFTER } from "../../src/renderer/lib/hooks";
import { servicesOf } from "../../src/renderer/lib/services";
import type { AppResponse } from "../../src/shared/ipc";

const request = vi.fn<() => Promise<AppResponse>>();
const ok = (data: unknown): Promise<AppResponse> => Promise.resolve({ ok: true, status: 200, data });
const pass = (ms: number): Promise<void> => act(async () => { await vi.advanceTimersByTimeAsync(ms); });

let hidden = false;
const show = (now: boolean): void => {
  hidden = !now;
  act(() => void document.dispatchEvent(new Event("visibilitychange")));
};

beforeEach(() => {
  vi.useFakeTimers();
  request.mockReset();
  hidden = false;
  vi.spyOn(document, "hidden", "get").mockImplementation(() => hidden);
  (window as unknown as { app: unknown }).app = { request };
});
afterEach(() => vi.useRealTimers());

describe("asking again and again", () => {
  it("rests while the window is hidden, and asks at once when it is back", async () => {
    request.mockImplementation(() => ok("fine"));
    renderHook(() => usePolling("/health", 6000));
    await pass(6000);
    expect(request).toHaveBeenCalledTimes(2);
    show(false);
    await pass(60_000);
    expect(request).toHaveBeenCalledTimes(2);
    show(true);
    await pass(0);
    expect(request).toHaveBeenCalledTimes(3);
  });
  it("does not go on saying that all is well when no answer comes", async () => {
    request.mockImplementationOnce(() => ok("fine")).mockImplementation(() => new Promise(() => undefined));
    const { result } = renderHook(() => usePolling("/health", 6000));
    await pass(0);
    expect(result.current.data).toBe("fine");
    await pass(6000 + FORGET_AFTER);
    expect(result.current).toEqual({});
  });
  it("forgets what was seen before the window was hidden for long", async () => {
    request.mockImplementationOnce(() => ok("fine")).mockImplementation(() => new Promise(() => undefined));
    const { result } = renderHook(() => usePolling("/health", 6000));
    await pass(0);
    show(false);
    await pass(120_000);
    show(true);
    await pass(0);
    expect(result.current).toEqual({});
  });
});

describe("the state of the three services", () => {
  const status = (state: string) => ({ data: { state, model: null, models: [] } });
  it("comes from answers only", () => {
    expect(servicesOf({}, {}, true)).toMatchObject({ engine: "checking", database: "checking", ai: "checking" });
    expect(servicesOf({ data: {} }, status("READY"), true)).toMatchObject({ engine: "ok", database: "ok", ai: "ok" });
    expect(servicesOf({ data: {} }, status("MODEL_MISSING"), true).ai).toBe("off");
    expect(servicesOf({ data: {} }, status("LOADING"), true).ai).toBe("starting");
  });
  it("does not call the AI engine ready when its state could not be read", () => {
    expect(servicesOf({ data: {} }, { error: new ApiError(503, null, "") }, true).ai).toBe("off");
  });
  it("says nothing about the AI engine to an administrator", () => {
    expect(servicesOf({ data: {} }, {}, false).ai).toBeNull();
  });
});

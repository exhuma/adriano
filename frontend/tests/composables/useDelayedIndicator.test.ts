/**
 * Ensure an indicator appears only for a wait of a second or more,
 * then stays long enough to be seen, also across overlapping requests,
 * and leaves no timer behind.
 */
import { effectScope, nextTick, ref } from "vue";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useDelayedIndicator } from "@/composables/useDelayedIndicator";

function setup() {
  const busy = ref(false);
  const scope = effectScope();
  const visible = scope.run(() => useDelayedIndicator(() => busy.value))!;
  async function setBusy(value: boolean) {
    busy.value = value;
    await nextTick();
  }
  return { visible, scope, setBusy };
}

describe("useDelayedIndicator", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("shows nothing for an answer within a second", async () => {
    const { visible, setBusy } = setup();

    await setBusy(true);
    vi.advanceTimersByTime(999);
    expect(visible.value).toBe(false);
    await setBusy(false);
    vi.advanceTimersByTime(5000);

    expect(visible.value).toBe(false);
  });

  it("appears after a second and then stays for half a second", async () => {
    const { visible, setBusy } = setup();

    await setBusy(true);
    vi.advanceTimersByTime(1000);
    expect(visible.value).toBe(true);
    await setBusy(false);
    vi.advanceTimersByTime(499);
    expect(visible.value).toBe(true);
    vi.advanceTimersByTime(1);

    expect(visible.value).toBe(false);
  });

  it("stays when new work starts while it is about to go", async () => {
    const { visible, setBusy } = setup();
    await setBusy(true);
    vi.advanceTimersByTime(1000);

    await setBusy(false);
    vi.advanceTimersByTime(300);
    await setBusy(true);
    vi.advanceTimersByTime(5000);

    expect(visible.value).toBe(true);
  });

  it("leaves no timer behind when its scope ends", async () => {
    const { scope, setBusy } = setup();
    await setBusy(true);

    scope.stop();

    expect(vi.getTimerCount()).toBe(0);
  });
});

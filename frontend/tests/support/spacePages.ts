/**
 * Shared helpers: open a page of the application at its real address,
 * with a server that answers from a table.
 */
import { flushPromises, mount } from "@vue/test-utils";
import { vi } from "vitest";
import { VApp } from "vuetify/components";

import { useMe } from "@/composables/useMe";
import vuetify from "@/plugins/vuetify";
import router from "@/router";
import type { MeOut, Permission } from "@/types/auth";
import type { ManagedSourceOut } from "@/types/sources";
import type { SpaceOut } from "@/types/spaces";

import { meGranted } from "./me";

/** An answer; a function gets the body and can fail with `refusal`. */
type Answer = unknown | ((body: unknown) => unknown);

/** Lets the server refuse a request. */
export function refusal(status: number, detail: unknown, code?: string) {
  return new Response(JSON.stringify({ detail, code }), { status });
}

/**
 * Answer requests from *answers*, by "METHOD /path" below `/api/v1`.
 * Everything else is a 404, as for something the caller may not see.
 *
 * :returns: The changes that were asked for, each as "METHOD /path"
 *     and body, and every address that was requested.
 */
export function serve(answers: Record<string, Answer>) {
  const changes: [string, unknown][] = [];
  const urls: string[] = [];
  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    const request = `${init.method} ${url.replace("/api/v1", "")}`;
    const body = init.body ? JSON.parse(init.body as string) : undefined;
    urls.push(url);
    if (init.method !== "GET") {
      changes.push([request, body]);
    }
    if (!(request in answers)) {
      return refusal(404, "not found");
    }
    const answer = answers[request];
    const result = typeof answer === "function" ? answer(body) : answer;
    return result instanceof Response
      ? result
      : new Response(JSON.stringify(result ?? null));
  });
  return { changes, urls };
}

/** The space "platform", as somebody with *permissions* sees it. */
export function spaceOut(...permissions: Permission[]): SpaceOut {
  return {
    slug: "platform",
    name: "Platform engineering",
    description: "",
    visibility: "members",
    approval_required: true,
    allow_self_approval: false,
    accepts_shared_runners: permissions.includes("manage") ? true : null,
    permissions,
    reviewer: { eligible: false, reason: "n/a" },
  };
}

/** A git source of the space "platform", as its managers see it. */
export function managedSource(
  overrides: Partial<ManagedSourceOut> = {},
): ManagedSourceOut {
  return {
    id: "s-1",
    space: "platform",
    name: "central",
    adapter: "git",
    activity: "idle",
    waiting_for_runner: false,
    last_attempt_at: null,
    last_success_at: null,
    last_status: "never",
    problems: [],
    stale: false,
    not_indexed_count: 0,
    settings: {
      url: "https://git.example.org/team/shop.git",
      ref: null,
      path: "doc",
    },
    credential: { kind: "none", name: null },
    runner_id: null,
    interval_seconds: 300,
    ...overrides,
  } as ManagedSourceOut;
}

/**
 * Open *path* as *me*.
 *
 * :param path: The address, as in a link.
 * :param me: What `/me` answers; by default a manager of "platform".
 */
export async function openPage(
  path: string,
  me: MeOut = meGranted(["read", "review", "manage"], "platform"),
) {
  const served = globalThis.fetch;
  globalThis.fetch = async () => new Response(JSON.stringify(me));
  await useMe().load();
  globalThis.fetch = served;
  await router.push(path);
  const wrapper = mount(
    { components: { VApp }, template: "<v-app><router-view /></v-app>" },
    {
      // Real transitions: a dialog drops its secret when it has closed.
      global: { plugins: [vuetify, router], stubs: { transition: false } },
      attachTo: document.body,
    },
  );
  await settle();
  return wrapper;
}

/** Wait until the answers have arrived and are shown. */
export async function settle(): Promise<void> {
  await flushPromises();
  await vi.dynamicImportSettled();
  await flushPromises();
}

/** Everything the page shows, dialogs included. */
export function shown(): string {
  return document.body.textContent!.replace(/\s+/g, " ");
}

/** The buttons, links and tabs that can be used, by their name. */
export function controls(name: string): HTMLElement[] {
  return [...document.querySelectorAll<HTMLElement>("button, a")].filter(
    (element) =>
      (element.getAttribute("aria-label") ?? element.textContent!.trim()) ===
      name,
  );
}

/** Click the control *name*; the last one, which is in the dialog. */
export async function click(name: string): Promise<void> {
  const control = controls(name).at(-1);
  if (!control) {
    throw new Error(`There is no control "${name}"`);
  }
  control.click();
  await settle();
}

/** The field labelled *label*, in the topmost place that has one. */
export function field(label: string): HTMLInputElement {
  const id = [...document.querySelectorAll("label")]
    .filter(
      ({ htmlFor, textContent }) =>
        htmlFor && textContent!.trim().startsWith(label),
    )
    .at(-1)?.htmlFor;
  if (!id) {
    throw new Error(`There is no field "${label}"`);
  }
  return document.getElementById(id) as HTMLInputElement;
}

/** Type *text* into the field labelled *label*. */
export async function fill(label: string, text: string): Promise<void> {
  const input = field(label);
  input.value = text;
  input.dispatchEvent(new Event("input", { bubbles: true }));
  await flushPromises();
}

/** The message next to the field labelled *label*. */
export function messageAt(label: string): string {
  return field(label).closest(".v-input")!.querySelector(".v-messages")!
    .textContent!;
}

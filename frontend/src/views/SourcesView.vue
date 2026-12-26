<script setup lang="ts">
/**
 * Source registration status page: per-registration configuration,
 * freshness, and recovery hints, plus operator-triggered polling.
 *
 * "Poll all" is shown to callers with the `operate` permission on
 * some namespace (`canAnywhere("operate")`); per-row "Poll now" only
 * on rows of a namespace they operate (`can("operate", namespace)`).
 * Everyone else sees a short note, below the table, naming who can
 * poll instead of a disabled, unexplained control (module-ux-principles
 * "Write recovery messages for humans"). The per-row permission also
 * gates the problem/recovery sub-row's content (env-var names,
 * recovery steps -- `SourceProblemCell`'s `canOperate` prop): the
 * backend withholds `config_error` and `last_error` from callers who
 * do not operate the namespace, so they see status and dates only.
 */
import { computed, onMounted, ref, shallowRef } from "vue";
import { useDisplay } from "vuetify";

import { listRunners, listSources } from "@/api/sources";
import EmptyState from "@/components/EmptyState.vue";
import ErrorState from "@/components/ErrorState.vue";
import LoadingState from "@/components/LoadingState.vue";
import SourceNotIndexedCell from "@/components/SourceNotIndexedCell.vue";
import SourceProblemCell from "@/components/SourceProblemCell.vue";
import PollNowButton from "@/components/sources/PollNowButton.vue";
import RunnerStatus from "@/components/sources/RunnerStatus.vue";
import RunnerWaitingAlert from "@/components/sources/RunnerWaitingAlert.vue";
import StatusChip from "@/components/StatusChip.vue";
import { useAuth } from "@/composables/useAuth";
import { useDelayedIndicator } from "@/composables/useDelayedIndicator";
import { usePollJobs } from "@/composables/usePollJobs";
import { useSourceRows } from "@/composables/useSourceRows";
import { withLoading } from "@/composables/useLoading";
import type { NamespaceRunner, SourceOut } from "@/types/sources";
import { loadErrorText, loadErrorTitle } from "@/utils/apiErrors";

type LoadState = "loading" | "loaded" | "error";

const { canAnywhere, namespaceTitle } = useAuth();
const canOperateAny = computed(() => canAnywhere("operate"));

// Vuetify display breakpoints (step 4 of the "Vuetify first" ladder),
// not a custom media query: at `smAndDown` (<960px -- the 200%-zoom
// review viewport of 683 CSS px falls in `sm`) the Type/Intake/
// Published-ref columns fold into the Registration cell as secondary
// text instead of their own columns, so the row's remaining columns
// (Registration, Status, Last attempt, Last success, and an
// operator's Action) fit without the table ever needing to scroll
// horizontally to reach "Poll now".
const { smAndDown, xs } = useDisplay();

const loadState = ref<LoadState>("loading");
const errorText = ref<string | null>(null);
const errorTitle = ref("Couldn't load source status");
// `shallowRef`, not `ref`: the whole array is always replaced
// wholesale on load, never mutated in place, and `SourceOut.last_error`
// is the backend's recursive `JsonValue` type -- Vue's deep
// `UnwrapRef` mapped type recurses into it and TypeScript gives up
// with "Type instantiation is excessively deep" (TS2589).
const sources = shallowRef<SourceOut[]>([]);
const runners = shallowRef<NamespaceRunner[]>([]);

async function load(): Promise<void> {
  loadState.value = "loading";
  errorText.value = null;
  try {
    sources.value = await withLoading(() => listSources());
    loadState.value = "loaded";
  } catch (error) {
    errorTitle.value = loadErrorTitle(error, "source status");
    errorText.value = loadErrorText(error, "Source status could not be loaded");
    loadState.value = "error";
  }
}

onMounted(load);

// Re-read the registrations and the runners without the loading
// state, so a poll's outcome lands in the table without a flash.
async function refresh(): Promise<void> {
  try {
    sources.value = await listSources();
  } catch {
    // The table keeps what it shows; the next load reports a failure.
  }
  await loadRunners();
}

async function loadRunners(): Promise<void> {
  try {
    runners.value = await listRunners();
  } catch {
    // Runner chips are extra: without them the page still works.
  }
}

onMounted(loadRunners);

const {
  error: pollError,
  finished: finishedJob,
  requestingAll,
  isRequesting,
  jobFor,
  isFresh,
  pollNamespaces,
  poll,
} = usePollJobs({ refresh });

const showPollAllLoader = useDelayedIndicator(() => requestingAll.value);

// Not `disabled`, which would drop the keyboard focus (see
// `PollNowButton`).
const pollAllBlocked = computed(
  () =>
    requestingAll.value ||
    showPollAllLoader.value ||
    loadState.value !== "loaded",
);

/** Widest a message may be: it ends before the "Poll now" buttons at
 *  the end edge, so it covers none of them on a phone. */
const MESSAGE_MAX_WIDTH = "min(672px, calc(100vw - 156px))";

/** What the finished poll read: one registration or a namespace. */
const finishedText = computed(() => {
  const job = finishedJob.value;
  return job && `${job.source_id ?? namespaceTitle(job.namespace)}: poll finished.`;
});

// One whole-namespace request per namespace the caller operates and
// that has something to poll.
async function pollAll(): Promise<void> {
  if (pollAllBlocked.value) {
    return;
  }
  const namespaces = new Set(
    rows.value
      .filter((row) => row.canOperate && row.pollable)
      .map((row) => row.namespaceId),
  );
  await pollNamespaces([...namespaces]);
}

const { rows } = useSourceRows(sources);

// Registration, Status, Last attempt, Last success and Not indexed are
// always their
// own columns; Namespace/Type/Intake/Published ref fold into Registration below
// `sm`; Action is an operator's own column. Used as the
// problem sub-row's `colspan` so it always spans every visible column
//.
const columnCount = computed(
  () => 5 + (smAndDown.value ? 0 : 4) + (canOperateAny.value ? 1 : 0),
);
</script>

<template>
  <section aria-labelledby="sources-heading">
    <div class="d-flex flex-wrap align-center justify-space-between ga-3 mb-4">
      <h1 id="sources-heading" class="text-headline-medium font-weight-medium">
        Sources
      </h1>
      <v-btn
        v-if="canOperateAny"
        color="primary"
        variant="tonal"
        prepend-icon="mdi-cloud-sync-outline"
        :loading="showPollAllLoader"
        :readonly="pollAllBlocked"
        :aria-disabled="pollAllBlocked ? true : undefined"
        :class="{ 'opacity-30': pollAllBlocked && !showPollAllLoader }"
        @click="pollAll"
      >
        Poll all
      </v-btn>
    </div>

    <RunnerStatus :runners="runners" />

    <LoadingState v-if="loadState === 'loading'" text="Loading source status…" />

    <ErrorState
      v-else-if="loadState === 'error'"
      :title="errorTitle"
      :text="errorText ?? undefined"
      @retry="load"
    />

    <template v-else>
      <div v-if="rows.length > 0">
        <v-table>
          <thead>
            <tr>
              <th scope="col" class="text-label-large text-medium-emphasis">
                Registration
              </th>
              <th
                v-if="!smAndDown"
                scope="col"
                class="text-label-large text-medium-emphasis"
              >
                Namespace
              </th>
              <th
                v-if="!smAndDown"
                scope="col"
                class="text-label-large text-medium-emphasis"
              >
                Type
              </th>
              <th
                v-if="!smAndDown"
                scope="col"
                class="text-label-large text-medium-emphasis"
              >
                Intake
              </th>
              <th
                v-if="!smAndDown"
                scope="col"
                class="text-label-large text-medium-emphasis"
              >
                Published ref
              </th>
              <th scope="col" class="text-label-large text-medium-emphasis">
                Status
              </th>
              <th scope="col" class="text-label-large text-medium-emphasis">
                Last attempt
              </th>
              <th scope="col" class="text-label-large text-medium-emphasis">
                Last success
              </th>
              <th scope="col" class="text-label-large text-medium-emphasis">
                Not indexed
              </th>
              <!-- As narrow as its buttons, so they keep their place
                   when a poll changes the dates in other columns. -->
              <th
                v-if="canOperateAny"
                scope="col"
                width="1"
                class="text-label-large text-medium-emphasis"
              >
                Action
              </th>
            </tr>
          </thead>
          <tbody>
            <template v-for="row in rows" :key="row.id">
              <tr>
                <th scope="row">
                  {{ row.id }}
                  <div
                    v-if="smAndDown"
                    class="text-body-small text-medium-emphasis"
                  >
                    {{
                      [row.namespace, row.type, row.intake, row.publishedRef]
                        .filter((part) => part)
                        .join(" · ")
                    }}
                  </div>
                </th>
                <td v-if="!smAndDown">{{ row.namespace }}</td>
                <td v-if="!smAndDown">{{ row.type }}</td>
                <td v-if="!smAndDown">{{ row.intake }}</td>
                <td v-if="!smAndDown">{{ row.publishedRef }}</td>
                <td>
                  <StatusChip v-bind="row.statusLabel" />
                  <div
                    v-if="row.staleText"
                    class="text-body-small text-medium-emphasis mt-1"
                  >
                    {{ row.staleText }}
                  </div>
                </td>
                <td>
                  <!--
                    `d-inline-block py-1` so this focusable tooltip
                    trigger's own box is >=24px tall (it measured
                    82x16, as tall as its text line only).
                  -->
                  <span
                    v-if="row.lastAttempt"
                    tabindex="0"
                    class="tooltip-activator d-inline-block py-1"
                  >
                    {{ row.lastAttempt.relative }}
                    <span class="d-sr-only">
                      ({{ row.lastAttempt.absolute }})
                    </span>
                    <v-tooltip
                      activator="parent"
                      location="bottom"
                      :text="row.lastAttempt.absolute"
                    />
                  </span>
                  <span v-else>Never</span>
                </td>
                <td>
                  <span
                    v-if="row.lastSuccess"
                    tabindex="0"
                    class="tooltip-activator d-inline-block py-1"
                  >
                    {{ row.lastSuccess.relative }}
                    <span class="d-sr-only">
                      ({{ row.lastSuccess.absolute }})
                    </span>
                    <v-tooltip
                      activator="parent"
                      location="bottom"
                      :text="row.lastSuccess.absolute"
                    />
                  </span>
                  <span v-else>Never</span>
                </td>
                <td>
                  <SourceNotIndexedCell
                    :source-id="row.id"
                    :count="row.notIndexedCount"
                  />
                </td>
                <td v-if="canOperateAny" class="text-no-wrap">
                  <PollNowButton
                    v-if="row.canOperate && row.pollable"
                    :job="jobFor(row.namespaceId, row.id)"
                    :fresh="isFresh(jobFor(row.namespaceId, row.id))"
                    :namespace-title="row.namespace"
                    :disabled="isRequesting(row.namespaceId, row.id)"
                    @poll="poll(row.namespaceId, row.id)"
                  />
                  <span v-else class="text-body-small text-medium-emphasis">
                    {{ row.canOperate ? "Not pollable" : "—" }}
                  </span>
                </td>
              </tr>
              <!-- Problem & recovery as a full-width sub-row, not a
                   ninth column: at 200% zoom the
                   table does not have to grow a dedicated, far-right
                   column to show it -- the detail a failing source's
                   operator needs most sits directly under that row
                   instead, and healthy rows (the common case) add no
                   row at all. -->
              <tr v-if="row.hasProblemDetail">
                <td :colspan="columnCount" class="pt-0 pb-4">
                  <SourceProblemCell
                    :problem="row.problem"
                    :hint="row.hint"
                    :can-operate="row.canOperate"
                    :details-withheld="row.hasProblemDetail"
                  />
                </td>
              </tr>
            </template>
          </tbody>
        </v-table>
      </div>

      <EmptyState
        v-else
        icon="mdi-database-outline"
        title="No source registrations yet"
        text="No source registrations are configured yet."
      />
    </template>

    <p
      v-if="!canOperateAny"
      class="text-body-small text-medium-emphasis mt-4 d-flex align-center ga-1"
    >
      <v-icon icon="mdi-information-outline" size="16" aria-hidden="true" />
      Only operators can trigger polling. Ask an administrator for a role
      that grants the "operate" permission.
    </p>

    <RunnerWaitingAlert :runners="runners" />

    <!-- At the start edge, away from the Action column. A failure stays
         until it is dismissed: nothing else on the page may name it. -->
    <v-snackbar
      :model-value="pollError !== null"
      color="error"
      location="bottom start"
      timeout="-1"
      min-width="0"
      :max-width="MESSAGE_MAX_WIDTH"
      :vertical="xs"
      @update:model-value="(value: boolean) => { if (!value) pollError = null; }"
    >
      {{ pollError?.text }}
      <div v-if="pollError?.hint" class="text-body-medium mt-1">
        {{ pollError.hint }}
      </div>
      <template #actions>
        <v-btn variant="text" @click="pollError = null">Dismiss</v-btn>
      </template>
    </v-snackbar>
    <v-snackbar
      :model-value="finishedJob !== null && pollError === null"
      location="bottom start"
      timeout="4000"
      min-width="0"
      :max-width="MESSAGE_MAX_WIDTH"
      @update:model-value="(value: boolean) => { if (!value) finishedJob = null; }"
    >
      {{ finishedText }}
    </v-snackbar>
  </section>
</template>

<!-- No local <style> block: `v-table`'s own `.v-table__wrapper` already
     scrolls horizontally (`overflow: auto` in Vuetify's VTable.css), so
     an extra `.sources-table-scroll` wrapper would only duplicate
     that scroll container. The
     `smAndDown` column fold above keeps every column, including the
     operator's Action button, reachable without any horizontal scroll
     at the 200%-zoom width; the table's
     built-in scroll remains the fallback for any still-wider content. -->

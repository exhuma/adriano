<script setup lang="ts">
/**
 * The sources of every space the caller reads, and how they are doing.
 *
 * Managers of a space also see what is wrong, and start a sync. A sync
 * is done by a runner, so the button only asks for one; the page then
 * follows it (`useSources`). To add or change a source, they follow the
 * link to the space.
 */
import { computed } from "vue";
import { useDisplay } from "vuetify";

import EmptyState from "@/components/EmptyState.vue";
import ErrorState from "@/components/ErrorState.vue";
import LoadingState from "@/components/LoadingState.vue";
import SourceNotIndexedCell from "@/components/SourceNotIndexedCell.vue";
import SourceDate from "@/components/sources/SourceDate.vue";
import SourceProblems from "@/components/sources/SourceProblems.vue";
import SyncButton from "@/components/sources/SyncButton.vue";
import StatusChip from "@/components/StatusChip.vue";
import { useAuth } from "@/composables/useAuth";
import { useSources } from "@/composables/useSources";
import {
  adapterLabel,
  sourceActivityText,
  sourceStatusLabel,
} from "@/utils/labels";
import { spacePath } from "@/utils/spacePaths";

const { can, canAnywhere, spaceName } = useAuth();
const { state, loadError, syncError, sources, load, sync } = useSources();

const managesAny = computed(() => canAnywhere("manage"));

// On a narrow screen (also: 200% zoom) space and kind move below the
// name, so that the button stays in view without scrolling.
const { smAndDown, xs } = useDisplay();

/** Widest a message may be: it ends before the buttons at the end edge,
 *  so it covers none of them on a phone. */
const MESSAGE_MAX_WIDTH = "min(672px, calc(100vw - 156px))";

const headings = computed(() => [
  "Source",
  ...(smAndDown.value ? [] : ["Space", "Kind"]),
  "Status",
  "Last sync",
  "Last success",
  "Not indexed",
]);

const rows = computed(() =>
  sources.value.map((source) => ({
    source,
    space: spaceName(source.space),
    kind: adapterLabel(source.adapter),
    managed: can("manage", source.space),
    status: sourceStatusLabel(source),
    activity: sourceActivityText(source),
    hasProblems: ["failed", "partial"].includes(source.last_status),
  })),
);
</script>

<template>
  <section aria-labelledby="sources-heading">
    <h1
      id="sources-heading"
      class="text-headline-medium font-weight-medium mb-4"
    >
      Sources
    </h1>

    <LoadingState v-if="state === 'loading'" text="Loading the sources…" />

    <ErrorState
      v-else-if="state === 'error'"
      :title="loadError.title"
      :text="loadError.text"
      @retry="load"
    />

    <EmptyState
      v-else-if="rows.length === 0"
      icon="mdi-database-outline"
      title="No sources yet"
      text="The managers of a space add the repositories and folders that
        hold its ADRs."
    >
      <template #actions>
        <v-btn color="primary" variant="tonal" to="/spaces">
          Go to the spaces
        </v-btn>
      </template>
    </EmptyState>

    <v-table v-else>
      <thead>
        <tr>
          <th
            v-for="heading in headings"
            :key="heading"
            scope="col"
            class="text-label-large text-medium-emphasis"
          >
            {{ heading }}
          </th>
          <!-- As narrow as its button, which so keeps its place when a
               sync changes the other columns. -->
          <th
            v-if="managesAny"
            scope="col"
            width="1"
            class="text-label-large text-medium-emphasis"
          >
            Action
          </th>
        </tr>
      </thead>
      <tbody>
        <template v-for="row in rows" :key="row.source.id">
          <tr>
            <th scope="row">
              {{ row.source.name }}
              <div v-if="smAndDown" class="text-body-small text-medium-emphasis">
                <router-link
                  :to="spacePath(row.source.space, 'sources')"
                  class="d-inline-block py-1 text-primary"
                >
                  {{ row.space }}
                </router-link>
                · {{ row.kind }}
              </div>
            </th>
            <template v-if="!smAndDown">
              <td>
                <router-link
                  :to="spacePath(row.source.space, 'sources')"
                  class="d-inline-block py-1 text-primary"
                >
                  {{ row.space }}
                </router-link>
              </td>
              <td>{{ row.kind }}</td>
            </template>
            <td>
              <StatusChip v-bind="row.status" />
              <div
                v-if="row.activity"
                class="text-body-small mt-1"
                :class="
                  row.source.waiting_for_runner
                    ? 'text-warning'
                    : 'text-medium-emphasis'
                "
              >
                {{ row.activity }}
              </div>
            </td>
            <td><SourceDate :value="row.source.last_attempt_at" /></td>
            <td><SourceDate :value="row.source.last_success_at" /></td>
            <td>
              <SourceNotIndexedCell
                :source-id="row.source.id"
                :count="row.source.not_indexed_count"
              />
            </td>
            <td v-if="managesAny" class="text-no-wrap">
              <SyncButton
                v-if="row.managed"
                :source="row.source"
                @sync="sync(row.source)"
              />
            </td>
          </tr>
          <!-- Below the source, so the table needs no wide column. -->
          <tr v-if="row.hasProblems">
            <td
              :colspan="headings.length + (managesAny ? 1 : 0)"
              class="pt-0 pb-4"
            >
              <SourceProblems :problems="row.source.problems" />
            </td>
          </tr>
        </template>
      </tbody>
    </v-table>

    <!-- A failure stays until it is dismissed: nothing else on the page
         names it. -->
    <v-snackbar
      :model-value="syncError !== null"
      color="error"
      location="bottom start"
      timeout="-1"
      min-width="0"
      :max-width="MESSAGE_MAX_WIDTH"
      :vertical="xs"
      @update:model-value="syncError = null"
    >
      {{ syncError }}
      <template #actions>
        <v-btn variant="text" @click="syncError = null">Dismiss</v-btn>
      </template>
    </v-snackbar>
  </section>
</template>

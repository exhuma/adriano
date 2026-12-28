<script setup lang="ts">
/**
 * The sources of a space and how they are doing. Managers add, change,
 * remove and reorder them, start a sync and get to the push tokens.
 */
import { computed, nextTick, ref } from "vue";

import {
  listSources,
  listSpaceSources,
  removeSource,
  reorderSources,
} from "@/api/sources";
import AsyncSection from "@/components/AsyncSection.vue";
import ConfirmDialog from "@/components/dialogs/ConfirmDialog.vue";
import EmptyState from "@/components/EmptyState.vue";
import SourceCard from "@/components/spaces/SourceCard.vue";
import SourceDialog from "@/components/spaces/SourceDialog.vue";
import { useDialogFor } from "@/composables/useDialogFor";
import { useSources } from "@/composables/useSources";
import type { ManagedSourceOut, SourceOut } from "@/types/sources";
import type { SpaceOut } from "@/types/spaces";
import { refusalText } from "@/utils/apiErrors";

const props = defineProps<{
  /** The space. */
  space: SpaceOut;
}>();

const manages = computed(() => props.space.permissions.includes("manage"));

/** Only a manager gets the settings of the sources. */
type Shown = SourceOut & Partial<ManagedSourceOut>;

const { state, loadError, syncError, sources, load, refresh, sync } =
  useSources<Shown>(async () =>
    manages.value
      ? listSpaceSources(props.space.slug)
      : (await listSources()).filter(({ space }) => space === props.space.slug),
  );

const saving = useDialogFor<ManagedSourceOut | null>();
const removing = useDialogFor<Shown>();
const orderError = ref<string | null>(null);
const failure = computed({
  get: () => syncError.value ?? orderError.value,
  set: () => {
    syncError.value = orderError.value = null;
  },
});

async function remove(): Promise<void> {
  await removeSource(props.space.slug, removing.item.value!.id);
  await refresh();
}

/** Swap a source with its neighbour, then show the server's order. */
async function move(index: number, by: 1 | -1): Promise<void> {
  const order = sources.value.map(({ id }) => id);
  [order[index], order[index + by]] = [order[index + by]!, order[index]!];
  orderError.value = null;
  const button = document.activeElement as HTMLElement | null;
  try {
    await reorderSources(props.space.slug, order);
  } catch (error) {
    orderError.value = refusalText(error);
  }
  await refresh();
  // Moving an element in the page takes the focus from it.
  await nextTick();
  button?.focus();
}
</script>

<template>
  <AsyncSection
    :state="state"
    :error="loadError"
    loading-text="Loading the sources…"
    @retry="load"
  >
    <EmptyState
      v-if="!sources.length"
      icon="mdi-database-outline"
      title="No sources yet"
      :text="
        manages
          ? 'Add the repository or folder that holds the ADRs of this space. Adriano then reads them every few minutes.'
          : 'The managers of this space have not added a repository or folder yet.'
      "
    >
      <template v-if="manages" #actions>
        <v-btn
          color="primary"
          variant="flat"
          prepend-icon="mdi-plus"
          @click="saving.show(null)"
        >
          Add a source
        </v-btn>
      </template>
    </EmptyState>

    <template v-else>
      <div v-if="manages" class="d-flex flex-wrap align-center ga-3 mb-4">
        <v-btn
          color="primary"
          variant="flat"
          prepend-icon="mdi-plus"
          @click="saving.show(null)"
        >
          Add a source
        </v-btn>
        <span
          v-if="sources.length > 1"
          class="text-body-medium text-medium-emphasis"
        >
          If two sources hold an ADR with the same UUID, the one indexed first
          is shown. When it goes away, this order decides which one follows.
        </span>
      </div>
      <SourceCard
        v-for="(source, index) in sources"
        :key="source.id"
        :source="source"
        :manages="manages"
        :first="index === 0"
        :last="index === sources.length - 1"
        class="mb-4"
        @sync="sync(source)"
        @edit="saving.show(source as ManagedSourceOut)"
        @remove="removing.show(source)"
        @move="(by) => move(index, by)"
      />
    </template>
  </AsyncSection>

  <SourceDialog
    v-if="manages"
    v-model="saving.open.value"
    :space="space"
    :source="saving.item.value ?? null"
    @saved="refresh"
  />
  <ConfirmDialog
    v-model="removing.open.value"
    :title="`Remove “${removing.item.value?.name}”?`"
    confirm-text="Remove source"
    :run="remove"
  >
    <p class="text-body-medium my-0">
      Its records leave the catalog and its push tokens stop working. The files
      stay where they are. Decisions about its ADRs are kept, and count again if
      a source brings the same ADRs back.
    </p>
  </ConfirmDialog>

  <!-- It stays until it is dismissed: nothing else names the failure. -->
  <v-snackbar
    :model-value="failure !== null"
    color="error"
    location="bottom start"
    timeout="-1"
    @update:model-value="failure = null"
  >
    {{ failure }}
    <template #actions>
      <v-btn variant="text" @click="failure = null">Dismiss</v-btn>
    </template>
  </v-snackbar>
</template>

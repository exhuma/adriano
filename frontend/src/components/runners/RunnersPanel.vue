<script setup lang="ts">
/**
 * The runners that may work for a space, or the shared ones of the
 * instance: whether they are there, what they can read, and creating
 * and deleting them.
 */
import { onUnmounted, ref } from "vue";

import { createRunner, deleteRunner, listRunners } from "@/api/runners";
import AsyncSection from "@/components/AsyncSection.vue";
import CopyBlock from "@/components/CopyBlock.vue";
import ConfirmDialog from "@/components/dialogs/ConfirmDialog.vue";
import SecretDialog from "@/components/dialogs/SecretDialog.vue";
import EmptyState from "@/components/EmptyState.vue";
import RunnerRow from "@/components/runners/RunnerRow.vue";
import { useDialogFor } from "@/composables/useDialogFor";
import { useLoaded } from "@/composables/useLoaded";
import type { RunnerOut } from "@/types/sources";
import { runnerCommand } from "@/utils/snippets";

const props = defineProps<{
  /** Short name of the space, `null` for the shared runners. */
  space: string | null;
  /** What it means that there is none. */
  emptyText: string;
}>();

const REFRESH_MS = 10_000;

const { state, error, data, load, refresh } = useLoaded(
  () => listRunners(props.space),
  "the runners",
);
// A new runner comes online while somebody watches.
const timer = setInterval(refresh, REFRESH_MS);
onUnmounted(() => clearInterval(timer));

const creating = ref(false);
const name = ref("");
const deleting = useDialogFor<RunnerOut>();

function start(): void {
  name.value = "";
  creating.value = true;
}

async function create(): Promise<string> {
  const { token } = await createRunner(props.space, name.value);
  void refresh();
  return token;
}

async function remove(): Promise<void> {
  await deleteRunner(props.space, deleting.item.value!.id);
  await refresh();
}

/** The shared runners belong to the admins of the instance. */
function mayDelete(runner: RunnerOut): boolean {
  return runner.shared === (props.space === null);
}
</script>

<template>
  <div>
    <AsyncSection
      :state="state"
      :error="error"
      loading-text="Loading the runners…"
      @retry="load"
    >
      <EmptyState
        v-if="!data?.length"
        icon="mdi-server-off"
        title="No runner"
        :text="emptyText"
      />
      <ul v-else class="results-list ma-0 pa-0 border-b mb-4">
        <RunnerRow
          v-for="runner in data"
          :key="runner.id"
          :runner="runner"
          :deletable="mayDelete(runner)"
          @delete="deleting.show(runner)"
        />
      </ul>
      <div :class="{ 'text-center': !data?.length }">
        <v-btn
          color="primary"
          variant="tonal"
          prepend-icon="mdi-plus"
          @click="start"
        >
          New runner
        </v-btn>
      </div>
    </AsyncSection>

    <SecretDialog
      v-model="creating"
      :title="space === null ? 'New shared runner' : 'New runner'"
      submit-text="Create runner"
      created-title="Start the runner"
      secret-label="token"
      :fields="['name']"
      :create="create"
    >
      <template #default="{ errors }">
        <v-text-field
          v-model="name"
          label="Name"
          hint="For example the machine it will run on."
          :error-messages="errors.name"
          autocomplete="off"
          autofocus
        />
      </template>
      <template #created="{ secret }">
        <p class="text-body-medium mt-4 mb-2">
          Write a
          <a
            href="https://github.com/exhuma/purveyor/blob/v0.4.0/docs/runner.md#configuration"
            target="_blank"
            rel="noopener"
            class="text-primary"
          >configuration file</a>
          with the name <code>runner.toml</code>. The runner reads only from
          the servers and folders that it lists.
        </p>
        <p class="text-body-medium mt-4 mb-2">
          In the same folder, start the runner with this command, which
          contains the token. The machine must reach Adriano at this address:
        </p>
        <CopyBlock :text="runnerCommand(secret)" label="command" />
      </template>
    </SecretDialog>
    <ConfirmDialog
      v-model="deleting.open.value"
      :title="`Delete the runner “${deleting.item.value?.name}”?`"
      confirm-text="Delete runner"
      :run="remove"
    >
      <p class="text-body-medium my-0">
        Its token stops working at once. Sources that only this runner can
        read stay as they are, but are not read any more.
        <template v-if="deleting.item.value?.built_in">
          This is the built-in runner: it comes back when Adriano restarts,
          unless it is switched off in the settings of the server.
        </template>
      </p>
    </ConfirmDialog>
  </div>
</template>

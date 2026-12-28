<script setup lang="ts">
/**
 * The push tokens of one source, and the script with which a CI job
 * pushes a candidate.
 */
import { ref } from "vue";

import {
  createPushToken,
  deletePushToken,
  listPushTokens,
  listSpaceSources,
} from "@/api/sources";
import AsyncSection from "@/components/AsyncSection.vue";
import CopyBlock from "@/components/CopyBlock.vue";
import ConfirmDialog from "@/components/dialogs/ConfirmDialog.vue";
import SecretDialog from "@/components/dialogs/SecretDialog.vue";
import NotFoundState from "@/components/NotFoundState.vue";
import SourceDate from "@/components/sources/SourceDate.vue";
import { useDialogFor } from "@/composables/useDialogFor";
import { useLoaded } from "@/composables/useLoaded";
import type { PushTokenOut } from "@/types/sources";
import { formatDateTime } from "@/utils/dates";
import { pushCommand } from "@/utils/snippets";
import { spacePath } from "@/utils/spacePaths";

const props = defineProps<{
  /** Short name of the space. */
  slug: string;
  /** Id of the source. */
  sourceId: string;
}>();

const { state, error, data, load, refresh } = useLoaded(async () => {
  const [tokens, sources] = await Promise.all([
    listPushTokens(props.slug, props.sourceId),
    listSpaceSources(props.slug),
  ]);
  return { tokens, source: sources.find(({ id }) => id === props.sourceId)! };
}, "the push tokens");

const creating = ref(false);
const name = ref("");
const deleting = useDialogFor<PushTokenOut>();

function start(): void {
  name.value = "";
  creating.value = true;
}

async function create(): Promise<string> {
  const { token } = await createPushToken(
    props.slug,
    props.sourceId,
    name.value,
  );
  void refresh();
  return token;
}

async function remove(): Promise<void> {
  await deletePushToken(
    props.slug,
    props.sourceId,
    deleting.item.value!.id,
  );
  await refresh();
}
</script>

<template>
  <NotFoundState
    v-if="state === 'error' && error.status === 404"
    heading="Source not found"
    heading-id="tokens-heading"
    text="The space has no such source, or you are not one of its people."
    icon="mdi-database-outline"
  />
  <section v-else :aria-labelledby="data ? 'tokens-heading' : undefined">
    <v-btn
      :to="spacePath(slug, 'sources')"
      variant="text"
      color="primary"
      prepend-icon="mdi-arrow-left"
      class="mb-2"
    >
      Sources of the space
    </v-btn>

    <AsyncSection
      :state="state"
      :error="error"
      loading-text="Loading the push tokens…"
      @retry="load"
    >
      <template v-if="data">
        <h1
          id="tokens-heading"
          class="text-headline-medium font-weight-medium text-break mt-0 mb-2"
        >
          Push tokens of {{ data.source.name }}
        </h1>
        <p class="text-body-medium text-medium-emphasis mb-6">
          With a push token, a CI job shows an ADR here while it is still
          being reviewed on a branch. The token can only add candidates to
          this source, and reads nothing.
        </p>

        <v-card class="mb-6">
          <v-card-title tag="h2" class="text-title-large">Tokens</v-card-title>
          <v-card-text>
            <p v-if="!data.tokens.length" class="text-body-medium my-0">
              No push tokens yet.
            </p>
            <ul v-else class="results-list ma-0 pa-0">
              <li
                v-for="token in data.tokens"
                :key="token.id"
                class="d-flex flex-wrap align-center ga-2 py-3 border-t"
              >
                <div class="flex-1-1 text-break">
                  <div class="text-title-medium">{{ token.name }}</div>
                  <div class="text-body-medium text-medium-emphasis">
                    Created {{ formatDateTime(token.created_at) }} · last used:
                    <SourceDate :value="token.last_used_at" />
                  </div>
                </div>
                <v-btn
                  variant="text"
                  color="error"
                  :aria-label="`Delete the push token ${token.name}`"
                  @click="deleting.show(token)"
                >
                  Delete
                </v-btn>
              </li>
            </ul>
          </v-card-text>
          <v-card-actions class="px-4 pb-4">
            <v-btn
              color="primary"
              variant="tonal"
              prepend-icon="mdi-plus"
              @click="start"
            >
              New push token
            </v-btn>
          </v-card-actions>
        </v-card>

        <v-card>
          <v-card-title tag="h2" class="text-title-large">
            Push from a CI job
          </v-card-title>
          <v-card-text>
            <p class="text-body-medium mt-0 mb-3">
              Store the token as the secret variable
              <code>ADRIANO_PUSH_TOKEN</code> of the job, and set
              <code>file</code> to the changed ADR. The job needs curl, git
              and jq, and must not run on the branch that the source reads.
            </p>
            <CopyBlock :text="pushCommand(data.source)" label="script" />
          </v-card-text>
        </v-card>
      </template>
    </AsyncSection>

    <SecretDialog
      v-model="creating"
      title="New push token"
      submit-text="Create token"
      created-title="Store this token in your CI"
      secret-label="push token"
      :fields="['name']"
      :create="create"
    >
      <template #default="{ errors }">
        <v-text-field
          v-model="name"
          label="Name"
          hint="Who uses it, for example “GitLab CI of shop”."
          :error-messages="errors.name"
          autocomplete="off"
          autofocus
        />
      </template>
    </SecretDialog>
    <ConfirmDialog
      v-model="deleting.open.value"
      :title="`Delete the push token “${deleting.item.value?.name}”?`"
      confirm-text="Delete token"
      :run="remove"
    >
      <p class="text-body-medium my-0">
        CI jobs that use it can't push any more. What they pushed stays.
      </p>
    </ConfirmDialog>
  </section>
</template>

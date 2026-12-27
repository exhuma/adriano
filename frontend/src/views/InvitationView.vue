<script setup lang="ts">
/**
 * Shows what an invitation offers, and accepts it. The token comes from
 * `useInvitation`; it is dropped as soon as it is of no more use.
 */
import { computed, ref, watch } from "vue";
import { useRouter } from "vue-router";

import { ApiError } from "@/api";
import {
  acceptInvitation,
  listMembers,
  lookUpInvitation,
} from "@/api/spaces";
import EmptyState from "@/components/EmptyState.vue";
import ErrorState from "@/components/ErrorState.vue";
import LoadingState from "@/components/LoadingState.vue";
import { useInvitation } from "@/composables/useInvitation";
import { useMe } from "@/composables/useMe";
import { useSubmit } from "@/composables/useSubmit";
import type { Permission } from "@/types/auth";
import type { InvitedToOut } from "@/types/spaces";
import { loadErrorText, refusalText } from "@/utils/apiErrors";
import { formatDateTime, formatRelativeTime } from "@/utils/dates";
import { permissionText } from "@/utils/labels";
import { spacePath } from "@/utils/spacePaths";

const { token, drop } = useInvitation();
const { me, load: reloadMe } = useMe();
const router = useRouter();
const { busy, error: acceptError, submit } = useSubmit();

type State = "none" | "loading" | "open" | "invalid" | "declined" | "error";
const state = ref<State>("none");
const errorText = ref("");
const offer = ref<InvitedToOut>();
/** What the user may do as a member already; empty for a newcomer. */
const held = ref<Permission[]>([]);

const addsNothing = computed(
  () =>
    held.value.length > 0 &&
    offer.value!.permissions.every(
      (permission) => permission === "read" || held.value.includes(permission),
    ),
);

/** The server knows no such invitation: used, withdrawn or expired. */
function refuse(error: unknown): boolean {
  const unknown = error instanceof ApiError && error.status === 404;
  if (unknown) {
    drop();
    errorText.value = refusalText(error);
    state.value = "invalid";
  }
  return unknown;
}

async function look(value: string): Promise<void> {
  state.value = "loading";
  try {
    offer.value = await lookUpInvitation(value);
    // Refused to everybody who isn't in the space yet.
    const members = await listMembers(offer.value.slug).catch(() => []);
    held.value =
      members.find(({ user_id }) => user_id === me.value?.id)?.permissions ??
      [];
    state.value = "open";
  } catch (error) {
    if (!refuse(error)) {
      errorText.value = loadErrorText(
        error,
        "The invitation could not be loaded",
      );
      state.value = "error";
    }
  }
}

// Another link can be opened while the page is shown.
watch(
  token,
  (value) => {
    if (value) {
      void look(value);
    }
  },
  { immediate: true },
);

async function accept(): Promise<void> {
  await submit(async () => {
    try {
      const space = await acceptInvitation(token.value!);
      drop();
      await reloadMe();
      await router.push(spacePath(space.slug));
    } catch (error) {
      if (!refuse(error)) {
        throw error;
      }
    }
  });
}

function decline(): void {
  drop();
  state.value = "declined";
}

/** Nothing to gain here: go to the space instead. */
async function openSpace(): Promise<void> {
  drop();
  await router.push(spacePath(offer.value!.slug));
}
</script>

<template>
  <EmptyState
    v-if="state === 'none'"
    icon="mdi-email-open-outline"
    title="No invitation here"
    text="Open the link that you received once more. If it is lost, ask for
      a new one."
  />
  <LoadingState
    v-else-if="state === 'loading'"
    text="Looking at your invitation…"
  />
  <EmptyState
    v-else-if="state === 'invalid'"
    icon="mdi-email-off-outline"
    title="This invitation doesn't work any more"
    :text="`${errorText} Ask the person who sent it for a new one.`"
  />
  <EmptyState
    v-else-if="state === 'declined'"
    icon="mdi-email-remove-outline"
    title="You haven't joined the space"
    :text="`The link still works until ${formatDateTime(offer!.expires_at)}, if you change your mind.`"
  >
    <template #actions>
      <v-btn color="primary" variant="tonal" to="/">Go to the catalog</v-btn>
    </template>
  </EmptyState>
  <ErrorState
    v-else-if="state === 'error'"
    title="Couldn't load the invitation"
    :text="errorText"
    @retry="look(token!)"
  />

  <section
    v-else-if="offer"
    aria-labelledby="invitation-heading"
    class="d-flex justify-center pt-sm-8"
  >
    <v-card width="100%" max-width="560">
      <v-card-title
        id="invitation-heading"
        tag="h1"
        class="text-headline-small text-wrap pt-5 px-6"
      >
        Join “{{ offer.name }}”?
      </v-card-title>
      <v-card-text class="px-6">
        <p v-if="offer.description" class="text-body-large text-pre-wrap mt-0">
          {{ offer.description }}
        </p>
        <template v-if="held.length">
          <p class="text-body-large mb-0">
            You are already a member with the permissions
            <strong>{{ permissionText(held) }}</strong>.
            <template v-if="addsNothing">
              This invitation adds nothing to that, and still works for
              somebody else.
            </template>
            <template v-else>
              This invitation adds
              <strong>{{ permissionText(offer.permissions) }}</strong>.
            </template>
          </p>
        </template>
        <dl v-else class="my-0">
          <dt class="text-label-large">What you may do</dt>
          <dd class="text-body-large ms-0 mb-3">
            {{ permissionText(offer.permissions) }}
          </dd>
          <dt class="text-label-large">Who sees that you joined</dt>
          <dd class="text-body-large ms-0">
            The people of the space see your name in its list of members.
          </dd>
        </dl>
        <p class="text-body-medium text-medium-emphasis mt-4 mb-0">
          The invitation works once, until
          {{ formatDateTime(offer.expires_at) }}
          ({{ formatRelativeTime(offer.expires_at) }}).
        </p>
      </v-card-text>
      <v-alert
        v-if="acceptError"
        type="error"
        variant="tonal"
        role="alert"
        class="mx-6 mb-2"
      >
        {{ acceptError }}
      </v-alert>
      <v-card-actions class="px-6 pb-5">
        <v-btn
          v-if="addsNothing"
          color="primary"
          variant="flat"
          @click="openSpace"
        >
          Open the space
        </v-btn>
        <template v-else>
          <v-btn
            color="primary"
            variant="flat"
            :loading="busy"
            @click="accept"
          >
            Accept
          </v-btn>
          <v-btn variant="text" @click="decline">Decline</v-btn>
        </template>
      </v-card-actions>
    </v-card>
  </section>
</template>

<script setup lang="ts">
/**
 * The open invitations of a space, and the way to a new one. Whoever
 * has its link gets in, once.
 */
import { ref } from "vue";

import { invite, listInvitations, withdrawInvitation } from "@/api/spaces";
import AsyncSection from "@/components/AsyncSection.vue";
import ConfirmDialog from "@/components/dialogs/ConfirmDialog.vue";
import SecretDialog from "@/components/dialogs/SecretDialog.vue";
import AccessRow from "@/components/spaces/AccessRow.vue";
import PermissionPicker from "@/components/spaces/PermissionPicker.vue";
import { useDialogFor } from "@/composables/useDialogFor";
import { useLoaded } from "@/composables/useLoaded";
import type { Permission } from "@/types/auth";
import type { InvitationOut, SpaceOut } from "@/types/spaces";
import { formatDateTime } from "@/utils/dates";

const props = defineProps<{
  /** The space, which the caller manages. */
  space: SpaceOut;
}>();

const { state, error, data, load, refresh } = useLoaded(
  () => listInvitations(props.space.slug),
  "the invitations",
);

const inviting = ref(false);
const permissions = ref<Permission[]>(["read"]);
const note = ref("");
const expiresAt = ref("");
const withdrawing = useDialogFor<InvitationOut>();

function start(): void {
  permissions.value = ["read"];
  note.value = "";
  inviting.value = true;
}

async function create(): Promise<string> {
  const created = await invite(props.space.slug, permissions.value, note.value);
  expiresAt.value = created.expires_at;
  void refresh();
  return window.location.origin + created.path;
}

async function withdraw(): Promise<void> {
  await withdrawInvitation(props.space.slug, withdrawing.item.value!.id);
  await refresh();
}
</script>

<template>
  <v-card>
    <v-card-title tag="h2" class="text-title-large">Invitations</v-card-title>
    <v-card-text>
      <AsyncSection
        :state="state"
        :error="error"
        loading-text="Loading the invitations…"
        @retry="load"
      >
        <p v-if="!data?.length" class="text-body-medium my-0">
          No open invitations. An invitation is a link that lets one person
          into the space.
        </p>
        <ul v-else class="results-list ma-0 pa-0">
          <AccessRow
            v-for="invitation in data"
            :key="invitation.id"
            :name="invitation.note || 'Without a note'"
            :permissions="invitation.permissions"
            :note="`works until ${formatDateTime(invitation.expires_at)}`"
          >
            <v-btn
              variant="text"
              color="error"
              :aria-label="`Withdraw the invitation ${invitation.note}`"
              @click="withdrawing.show(invitation)"
            >
              Withdraw
            </v-btn>
          </AccessRow>
        </ul>
      </AsyncSection>
    </v-card-text>
    <v-card-actions class="px-4 pb-4">
      <v-btn
        color="primary"
        variant="tonal"
        prepend-icon="mdi-account-plus-outline"
        @click="start"
      >
        Invite somebody
      </v-btn>
    </v-card-actions>
  </v-card>

  <SecretDialog
    v-model="inviting"
    title="Invite somebody"
    submit-text="Create link"
    created-title="Send this link"
    secret-label="invitation link"
    :fields="['note']"
    :create="create"
  >
    <template #default="{ errors }">
      <PermissionPicker v-model="permissions" />
      <v-text-field
        v-model="note"
        label="Note (optional)"
        hint="Only managers see it, for example “Alice, new in the team”."
        :error-messages="errors.note"
        autocomplete="off"
      />
    </template>
    <template #created>
      <p class="text-body-medium mt-4 mb-0">
        It works once, for whoever opens it first, until
        {{ formatDateTime(expiresAt) }}. Send it to one person, not to a
        group.
      </p>
    </template>
  </SecretDialog>
  <ConfirmDialog
    v-model="withdrawing.open.value"
    title="Withdraw this invitation?"
    confirm-text="Withdraw"
    :run="withdraw"
  >
    <p class="text-body-medium my-0">
      Its link stops working at once. Who has accepted it already stays a
      member.
    </p>
  </ConfirmDialog>
</template>

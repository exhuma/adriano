<script setup lang="ts">
/**
 * The members of a space. Managers change and remove them; everybody
 * may leave.
 */
import { computed, ref } from "vue";

import { changeMember, removeMember } from "@/api/spaces";
import ConfirmDialog from "@/components/dialogs/ConfirmDialog.vue";
import AccessRow from "@/components/spaces/AccessRow.vue";
import EditPermissionsDialog from "@/components/spaces/EditPermissionsDialog.vue";
import { useDialogFor } from "@/composables/useDialogFor";
import { useMe } from "@/composables/useMe";
import type { Permission } from "@/types/auth";
import type { MemberOut, SpaceOut } from "@/types/spaces";
import { formatDateTime } from "@/utils/dates";

const props = defineProps<{
  /** The space. */
  space: SpaceOut;
  /** Its members by name. */
  members: MemberOut[];
  /** Whether the caller manages the space. */
  manages: boolean;
}>();

const emit = defineEmits<{
  /** This member was changed or removed. */
  changed: [userId: string];
  /** The caller has left the space. */
  left: [];
}>();

const { me } = useMe();
const editing = useDialogFor<MemberOut>();
const removing = useDialogFor<MemberOut>();
const leaving = ref(false);

const isMember = computed(() =>
  props.members.some((member) => member.user_id === me.value?.id),
);

async function save(permissions: Permission[]): Promise<void> {
  const { user_id } = editing.item.value!;
  await changeMember(props.space.slug, user_id, permissions);
  emit("changed", user_id);
}

async function remove(): Promise<void> {
  const { user_id } = removing.item.value!;
  await removeMember(props.space.slug, user_id);
  emit("changed", user_id);
}

async function leave(): Promise<void> {
  await removeMember(props.space.slug, me.value!.id!);
  emit("left");
}
</script>

<template>
  <v-card>
    <v-card-title tag="h2" class="text-title-large">Members</v-card-title>
    <v-card-text>
      <p v-if="!members.length" class="text-body-medium my-0">
        Nobody is a member; people have access through a role only.
      </p>
      <ul v-else class="results-list ma-0 pa-0">
        <AccessRow
          v-for="member in members"
          :key="member.user_id"
          :name="
            member.display_name + (member.user_id === me?.id ? ' (you)' : '')
          "
          :permissions="member.permissions"
          :note="`since ${formatDateTime(member.joined_at)}`"
        >
          <template v-if="manages" #default>
            <v-btn
              variant="text"
              color="primary"
              :aria-label="`Change what ${member.display_name} may do`"
              @click="editing.show(member)"
            >
              Change
            </v-btn>
            <v-btn
              v-if="member.user_id !== me?.id"
              variant="text"
              color="error"
              :aria-label="`Remove ${member.display_name}`"
              @click="removing.show(member)"
            >
              Remove
            </v-btn>
          </template>
        </AccessRow>
      </ul>
    </v-card-text>
    <v-card-actions v-if="isMember" class="px-4 pb-4">
      <v-btn
        variant="outlined"
        prepend-icon="mdi-logout"
        @click="leaving = true"
      >
        Leave space
      </v-btn>
    </v-card-actions>
  </v-card>

  <EditPermissionsDialog
    v-model="editing.open.value"
    :title="`What ${editing.item.value?.display_name} may do`"
    :permissions="editing.item.value?.permissions ?? []"
    :save="save"
  >
    <p v-if="editing.item.value?.user_id === me?.id" class="text-body-medium">
      This is you. Without “Manage” you can't undo the change yourself.
    </p>
  </EditPermissionsDialog>
  <ConfirmDialog
    v-model="removing.open.value"
    :title="`Remove ${removing.item.value?.display_name}?`"
    confirm-text="Remove"
    :run="remove"
  >
    <p class="text-body-medium my-0">
      They lose what they may do as a member of “{{ space.name }}”, but keep
      what a role gives them. Invitations they created stop working.
    </p>
  </ConfirmDialog>
  <ConfirmDialog
    v-model="leaving"
    :title="`Leave “${space.name}”?`"
    confirm-text="Leave space"
    :run="leave"
  >
    <p class="text-body-medium my-0">
      You lose what you may do as a member. To come back, you need a new
      invitation from a manager.
    </p>
  </ConfirmDialog>
</template>

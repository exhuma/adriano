<script setup lang="ts">
/**
 * The roles of the identity provider that give access to a space.
 */
import { ref, watch } from "vue";

import { linkRole, unlinkRole } from "@/api/spaces";
import ConfirmDialog from "@/components/dialogs/ConfirmDialog.vue";
import FormDialog from "@/components/dialogs/FormDialog.vue";
import AccessRow from "@/components/spaces/AccessRow.vue";
import EditPermissionsDialog from "@/components/spaces/EditPermissionsDialog.vue";
import PermissionPicker from "@/components/spaces/PermissionPicker.vue";
import { useDialogFor } from "@/composables/useDialogFor";
import { useSubmit } from "@/composables/useSubmit";
import type { Permission } from "@/types/auth";
import type { RoleOut, SpaceOut } from "@/types/spaces";

const props = defineProps<{
  /** The space. */
  space: SpaceOut;
  /** The linked roles by name. */
  roles: RoleOut[];
  /** Whether the caller may link roles. */
  linkable: boolean;
}>();

const emit = defineEmits<{
  /** This role was linked, changed or unlinked. */
  changed: [role: string];
}>();

const linking = ref(false);
const role = ref("");
const permissions = ref<Permission[]>(["read"]);
const { busy, error, errors, reset, submit } = useSubmit(["role"]);
const editing = useDialogFor<RoleOut>();
const unlinking = useDialogFor<RoleOut>();

watch(linking, (open) => {
  if (open) {
    reset();
    role.value = "";
    permissions.value = ["read"];
  }
});

async function link(): Promise<void> {
  const linked = await submit(async () => {
    const created = await linkRole(
      props.space.slug,
      role.value,
      permissions.value,
    );
    emit("changed", created.role);
  });
  if (linked) {
    linking.value = false;
  }
}

async function save(chosen: Permission[]): Promise<void> {
  const changed = editing.item.value!.role;
  await linkRole(props.space.slug, changed, chosen);
  emit("changed", changed);
}

async function unlink(): Promise<void> {
  const removed = unlinking.item.value!.role;
  await unlinkRole(props.space.slug, removed);
  emit("changed", removed);
}
</script>

<template>
  <v-card>
    <v-card-title tag="h2" class="text-title-large">Linked roles</v-card-title>
    <v-card-text>
      <p class="text-body-medium mt-0" :class="roles.length ? 'mb-3' : 'mb-0'">
        <template v-if="!roles.length">No role is linked. </template>
        Everybody who has a linked role in your organisation's sign-in gets
        its permissions here, without an invitation. Only administrators who
        manage the space can change this.
      </p>
      <ul v-if="roles.length" class="results-list ma-0 pa-0">
        <AccessRow
          v-for="grant in roles"
          :key="grant.role"
          :name="grant.role"
          :permissions="grant.permissions"
        >
          <template v-if="linkable" #default>
            <v-btn
              variant="text"
              color="primary"
              :aria-label="`Change what the role ${grant.role} may do`"
              @click="editing.show(grant)"
            >
              Change
            </v-btn>
            <v-btn
              variant="text"
              color="error"
              :aria-label="`Unlink the role ${grant.role}`"
              @click="unlinking.show(grant)"
            >
              Unlink
            </v-btn>
          </template>
        </AccessRow>
      </ul>
    </v-card-text>
    <v-card-actions v-if="linkable" class="px-4 pb-4">
      <v-btn
        color="primary"
        variant="tonal"
        prepend-icon="mdi-link-variant"
        @click="linking = true"
      >
        Link a role
      </v-btn>
    </v-card-actions>
  </v-card>

  <FormDialog
    v-model="linking"
    title="Link a role"
    submit-text="Link role"
    :busy="busy"
    :error="error"
    @submit="link"
  >
    <v-text-field
      v-model="role"
      label="Role"
      hint="The name exactly as your identity provider sends it, for example
        “adr-reviewer”. Adriano can't check whether it exists."
      :error-messages="errors.role"
      autocomplete="off"
      autocapitalize="off"
      spellcheck="false"
      autofocus
      class="pt-2 mb-4"
    />
    <PermissionPicker v-model="permissions" />
  </FormDialog>
  <EditPermissionsDialog
    v-model="editing.open.value"
    :title="`What the role “${editing.item.value?.role}” may do`"
    :permissions="editing.item.value?.permissions ?? []"
    :save="save"
  />
  <ConfirmDialog
    v-model="unlinking.open.value"
    :title="`Unlink the role “${unlinking.item.value?.role}”?`"
    confirm-text="Unlink"
    :run="unlink"
  >
    <p class="text-body-medium my-0">
      Everybody who is in the space only through this role loses access at
      once.
    </p>
  </ConfirmDialog>
</template>

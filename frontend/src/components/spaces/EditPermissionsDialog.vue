<script setup lang="ts">
/**
 * Asks what somebody may do in a space: a member, or everybody with a
 * role.
 */
import { ref, watch } from "vue";

import FormDialog from "@/components/dialogs/FormDialog.vue";
import PermissionPicker from "@/components/spaces/PermissionPicker.vue";
import { useSubmit } from "@/composables/useSubmit";
import type { Permission } from "@/types/auth";

const props = defineProps<{
  /** Heading of the dialog. */
  title: string;
  /** What they may do now. */
  permissions: readonly Permission[];
  /** Saves the choice; an error it throws is shown. */
  save: (permissions: Permission[]) => Promise<void>;
}>();

const open = defineModel<boolean>({ required: true });
const { busy, error, reset, submit } = useSubmit();
const chosen = ref<Permission[]>(["read"]);

watch(open, (isOpen) => {
  if (isOpen) {
    reset();
    chosen.value = [...props.permissions];
  }
});

async function send(): Promise<void> {
  if (await submit(() => props.save(chosen.value))) {
    open.value = false;
  }
}
</script>

<template>
  <FormDialog
    v-model="open"
    :title="title"
    submit-text="Save"
    :busy="busy"
    :error="error"
    @submit="send"
  >
    <PermissionPicker v-model="chosen" />
    <slot />
  </FormDialog>
</template>

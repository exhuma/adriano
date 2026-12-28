<script setup lang="ts">
/**
 * Creates something with a secret that the server shows only once: a
 * form first, then the secret with a copy button. The secret lives in
 * this component only and is dropped when the dialog closes.
 */
import { ref, watch } from "vue";

import CopyBlock from "@/components/CopyBlock.vue";
import FormDialog from "@/components/dialogs/FormDialog.vue";
import { useSubmit } from "@/composables/useSubmit";

const props = defineProps<{
  /** Whether the dialog is open (`v-model`). */
  modelValue: boolean;
  /** Heading while the form is shown. */
  title: string;
  /** Text of the button that creates it. */
  submitText: string;
  /** Heading once it exists. */
  createdTitle: string;
  /** What the secret is, such as "invitation link". */
  secretLabel: string;
  /** Names of the form's fields at the server. */
  fields: string[];
  /** Creates it, and answers with the secret. */
  create: () => Promise<string>;
}>();

const emit = defineEmits<{
  /** Open/closed state changed. */
  "update:modelValue": [value: boolean];
}>();

defineSlots<{
  /** The fields of the form, with the messages by field. */
  default(props: { errors: Record<string, string> }): unknown;
  /** More about the new thing, below its secret. */
  created?(props: { secret: string }): unknown;
}>();

const { busy, error, errors, reset, submit } = useSubmit(props.fields);
const secret = ref("");

function startOver(): void {
  secret.value = "";
  reset();
}

watch(
  () => props.modelValue,
  (open) => {
    if (open) {
      startOver();
    }
  },
);

async function next(): Promise<void> {
  if (secret.value) {
    emit("update:modelValue", false);
    return;
  }
  await submit(async () => {
    secret.value = await props.create();
  });
}
</script>

<template>
  <FormDialog
    :model-value="modelValue"
    :title="secret ? createdTitle : title"
    :submit-text="secret ? 'Done' : submitText"
    :busy="busy"
    :error="error"
    :cancellable="!secret"
    @update:model-value="(value) => emit('update:modelValue', value)"
    @submit="next"
    @closed="startOver"
  >
    <template v-if="secret">
      <p class="text-body-medium mt-0 mb-3" role="status">
        Copy the {{ secretLabel }} now.
        <strong>It is shown only this once</strong>; if it gets lost, create
        a new one.
      </p>
      <CopyBlock :text="secret" :label="secretLabel" wrap />
      <slot name="created" :secret="secret" />
    </template>
    <div v-else class="d-flex flex-column ga-4 pt-2">
      <slot :errors="errors" />
    </div>
  </FormDialog>
</template>

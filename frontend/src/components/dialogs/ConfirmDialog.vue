<script setup lang="ts">
/**
 * Asks before something is deleted or taken away, then does it. It
 * stays open with the reason when the server refuses.
 */
import { ref, watch } from "vue";

import FormDialog from "@/components/dialogs/FormDialog.vue";
import { useSubmit } from "@/composables/useSubmit";

const props = withDefaults(
  defineProps<{
    /** Whether the dialog is open (`v-model`). */
    modelValue: boolean;
    /** The question. */
    title: string;
    /** What the button does, such as "Remove". */
    confirmText: string;
    /** Does it; an error it throws is shown. */
    run: () => Promise<void>;
    /** Text to type first, for what can't be undone. */
    typed?: string | null;
  }>(),
  { typed: null },
);

const emit = defineEmits<{
  /** Open/closed state changed. */
  "update:modelValue": [value: boolean];
}>();

const { busy, error, errors, reset, submit } = useSubmit();
const entered = ref("");

watch(
  () => props.modelValue,
  (open) => {
    if (open) {
      reset();
      entered.value = "";
    }
  },
);

async function confirm(): Promise<void> {
  if (props.typed !== null && entered.value.trim() !== props.typed) {
    errors.value = { typed: `Type ${props.typed} to go on.` };
    return;
  }
  if (await submit(props.run)) {
    emit("update:modelValue", false);
  }
}
</script>

<template>
  <FormDialog
    :model-value="modelValue"
    :title="title"
    :submit-text="confirmText"
    :busy="busy"
    :error="error"
    color="error"
    @update:model-value="(value) => emit('update:modelValue', value)"
    @submit="confirm"
  >
    <slot />
    <v-text-field
      v-if="typed !== null"
      v-model="entered"
      :label="`Type ${typed} to confirm`"
      :error-messages="errors.typed"
      autocomplete="off"
      autocapitalize="off"
      spellcheck="false"
      autofocus
      class="mt-4"
    />
    <template #refused>
      <slot name="refused" />
    </template>
  </FormDialog>
</template>

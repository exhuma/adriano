<script setup lang="ts">
/**
 * A dialog with a form: title, fields, what the server said when it
 * refused, and the two buttons.
 *
 * A click outside does not close it, because that would lose what was
 * entered; Cancel and Escape do. After a refusal the first field with a
 * message gets the focus, and after closing the element that opened the
 * dialog.
 */
import { nextTick, onBeforeUnmount, useId, useTemplateRef, watch } from "vue";
import type { ComponentPublicInstance } from "vue";

const props = withDefaults(
  defineProps<{
    /** Whether the dialog is open (`v-model`). */
    modelValue: boolean;
    /** Heading of the dialog. */
    title: string;
    /** Text of the button that sends the form. */
    submitText: string;
    /** A request is under way. */
    busy?: boolean;
    /** Why the last attempt was refused. */
    error?: string | null;
    /** Colour of the submit button; `error` for what destroys. */
    color?: string;
    /** Whether the dialog can be closed without the submit button. */
    cancellable?: boolean;
    /** Largest width in pixels. */
    maxWidth?: number;
  }>(),
  {
    busy: false,
    error: null,
    color: "primary",
    cancellable: true,
    maxWidth: 560,
  },
);

const emit = defineEmits<{
  /** Open/closed state changed. */
  "update:modelValue": [value: boolean];
  /** The form was sent, with the button or with Enter. */
  submit: [];
  /** The closing animation is over. */
  closed: [];
}>();

const titleId = useId();
const form = useTemplateRef<ComponentPublicInstance>("form");
let opener: HTMLElement | null = null;

function close(): void {
  if (props.cancellable && !props.busy) {
    emit("update:modelValue", false);
  }
}

/** Close the dialog, unless Escape is meant for an open list in it. */
function onEscape(): void {
  const list = (form.value?.$el as HTMLElement | undefined)?.querySelector(
    ".v-select--active-menu, .v-combobox--active-menu",
  );
  if (!list) {
    close();
  }
}

/** Give the focus back, or keep the place on the page if the element
 *  is gone, such as the button of a removed row. */
async function returnFocus(): Promise<void> {
  await nextTick();
  const target = opener?.isConnected
    ? opener
    : document.getElementById("main-content");
  opener = null;
  target?.focus({ preventScroll: true });
}

watch(
  () => props.modelValue,
  (open) => {
    if (open) {
      opener = document.activeElement as HTMLElement | null;
    } else {
      void returnFocus();
    }
  },
);
onBeforeUnmount(() => {
  if (props.modelValue) {
    void returnFocus();
  }
});

watch(
  () => props.busy,
  async (busy) => {
    if (!busy) {
      await nextTick();
      (form.value?.$el as HTMLElement | undefined)
        ?.querySelector<HTMLElement>(
          ".v-input--error input, .v-input--error textarea",
        )
        ?.focus();
    }
  },
);
</script>

<template>
  <v-dialog
    :model-value="modelValue"
    :aria-labelledby="titleId"
    :max-width="maxWidth"
    persistent
    scrollable
    @keydown.esc="onEscape"
    @update:model-value="(value: boolean) => emit('update:modelValue', value)"
    @after-leave="emit('closed')"
  >
    <v-form ref="form" novalidate @submit.prevent="emit('submit')">
      <v-card>
        <v-card-title :id="titleId" tag="h2" class="text-title-large pt-5">
          {{ title }}
        </v-card-title>
        <v-card-text>
          <slot />
        </v-card-text>
        <v-alert
          v-if="error"
          type="error"
          variant="tonal"
          role="alert"
          class="mx-6 mb-2 flex-0-0"
        >
          {{ error }}
          <slot name="refused" />
        </v-alert>
        <v-card-actions class="px-6 pb-4">
          <v-spacer />
          <v-btn v-if="cancellable" variant="text" @click="close">Cancel</v-btn>
          <v-btn type="submit" :color="color" variant="flat" :loading="busy">
            {{ submitText }}
          </v-btn>
        </v-card-actions>
      </v-card>
    </v-form>
  </v-dialog>
</template>

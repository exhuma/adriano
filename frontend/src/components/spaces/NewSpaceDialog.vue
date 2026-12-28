<script setup lang="ts">
/**
 * Creates a space. The short name follows the name until somebody
 * changes it.
 */
import { ref, watch } from "vue";

import { createSpace } from "@/api/spaces";
import FormDialog from "@/components/dialogs/FormDialog.vue";
import { useSubmit } from "@/composables/useSubmit";
import type { SpaceOut } from "@/types/spaces";
import { shortNameOf } from "@/utils/shortName";

const open = defineModel<boolean>({ required: true });
const emit = defineEmits<{
  /** The space exists now. */
  created: [space: SpaceOut];
}>();

const { busy, error, errors, reset, submit } = useSubmit(
  ["name", "description"],
  { about: { slug: /short name/i } },
);
const name = ref("");
const slug = ref("");
const description = ref("");
const slugEdited = ref(false);

watch(open, (isOpen) => {
  if (isOpen) {
    reset();
    name.value = slug.value = description.value = "";
    slugEdited.value = false;
  }
});
watch(name, (text) => {
  if (!slugEdited.value) {
    slug.value = shortNameOf(text);
  }
});

function create(): Promise<boolean> {
  return submit(async () => {
    const space = await createSpace({
      name: name.value,
      slug: slug.value.trim(),
      description: description.value,
    });
    open.value = false;
    emit("created", space);
  });
}
</script>

<template>
  <FormDialog
    v-model="open"
    title="New space"
    submit-text="Create space"
    :busy="busy"
    :error="error"
    @submit="create"
  >
    <div class="d-flex flex-column ga-4 pt-2">
      <v-text-field
        v-model="name"
        label="Name"
        hint="For example “Platform engineering”."
        :error-messages="errors.name"
        autocomplete="off"
        autofocus
      />
      <v-text-field
        v-model="slug"
        label="Short name"
        hint="Part of every address, for example “platform”: lower-case
          letters, digits and hyphens. It can never be changed or used
          again."
        :error-messages="errors.slug"
        autocomplete="off"
        autocapitalize="off"
        spellcheck="false"
        @update:model-value="slugEdited = true"
      />
      <v-textarea
        v-model="description"
        label="Description (optional)"
        hint="Whose decisions these are, and what they are about."
        :error-messages="errors.description"
        rows="2"
        auto-grow
      />
    </div>
  </FormDialog>
</template>

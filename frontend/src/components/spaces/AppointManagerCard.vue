<script setup lang="ts">
/**
 * Gives a space a new manager, for a space that has lost its last one.
 */
import { ref } from "vue";

import { appointManager } from "@/api/spaces";
import { useMe } from "@/composables/useMe";
import { useSubmit } from "@/composables/useSubmit";

const { load: reloadMe } = useMe();
const { busy, error, errors, submit } = useSubmit(
  ["user_id", "user id", "display_name"],
  {
    hints: {
      user_id: "Enter the id of a user.",
      display_name: "Enter a name.",
    },
    about: { space: /space/i },
  },
);
const space = ref("");
const userId = ref("");
const displayName = ref("");
const done = ref("");

async function appoint(): Promise<void> {
  done.value = "";
  if (!space.value.trim()) {
    errors.value = { space: "Enter the short name of a space." };
    return;
  }
  await submit(async () => {
    const slug = space.value.trim();
    const name = displayName.value.trim();
    await appointManager(slug, userId.value.trim(), name);
    done.value = `${name} is now a manager of ${slug}.`;
    space.value = userId.value = displayName.value = "";
    // The caller may have appointed themselves.
    await reloadMe();
  });
}
</script>

<template>
  <v-form novalidate @submit.prevent="appoint">
    <v-card>
      <v-card-title tag="h2" class="text-title-large">
        Appoint a manager
      </v-card-title>
      <v-card-text class="d-flex flex-column ga-4">
        <p class="text-body-medium my-0">
          For a space that has nobody left to manage it.
        </p>
        <v-alert type="warning" variant="tonal" density="compact">
          Whoever you appoint, also yourself, can read everything in the
          space and change it. The people of the space see the new manager in
          their list of members.
        </v-alert>
        <v-text-field
          v-model="space"
          label="Short name of the space"
          hint="As in its address, for example “platform”."
          :error-messages="errors.space"
          autocomplete="off"
          autocapitalize="off"
          spellcheck="false"
          max-width="560"
        />
        <v-text-field
          v-model="userId"
          label="User id"
          hint="People find and copy their own id in the menu with their
            name."
          :error-messages="errors.user_id ?? errors['user id']"
          autocomplete="off"
          autocapitalize="off"
          spellcheck="false"
          max-width="560"
        />
        <v-text-field
          v-model="displayName"
          label="Name"
          hint="Shown in the list of members."
          :error-messages="errors.display_name"
          autocomplete="off"
          max-width="560"
        />
      </v-card-text>
      <v-alert
        v-if="error"
        type="error"
        variant="tonal"
        role="alert"
        class="mx-4 mb-2"
      >
        {{ error }}
      </v-alert>
      <v-card-actions class="px-4 pb-4">
        <v-btn type="submit" color="primary" variant="flat" :loading="busy">
          Appoint
        </v-btn>
        <span class="text-body-medium" role="status" aria-live="polite">
          {{ done }}
        </span>
      </v-card-actions>
    </v-card>
  </v-form>
</template>

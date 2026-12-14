<script setup lang="ts">
/**
 * "Not found" placeholder shared by the record page and the 404
 * route. When the server's 404 body carries a `hint` (for a
 * signed-out visitor: "sign in to see more", the same for an unknown
 * and a hidden object), it is shown under the text, with the Sign in
 * button next to it; the button renders for signed-out visitors only.
 */
import SignInButtons from "@/components/SignInButtons.vue";
import { capitalizeHint } from "@/utils/hints";

defineProps<{
  /** The `h1` text. */
  heading: string;
  /** Element id of the heading, which labels the section. */
  headingId: string;
  /** What was not found, in a sentence. */
  text: string;
  /** Icon shown above the heading. */
  icon: string;
  /** The `hint` of the 404 body, when it carried one. */
  hint?: string | null;
}>();
</script>

<template>
  <section
    :aria-labelledby="headingId"
    class="d-flex flex-column align-center text-center py-12 px-4"
  >
    <v-icon :icon="icon" size="48" color="medium-emphasis" aria-hidden="true" />
    <h1 :id="headingId" class="text-headline-medium font-weight-medium mt-2">
      {{ heading }}
    </h1>
    <p class="text-body-medium text-medium-emphasis">{{ text }}</p>
    <div v-if="hint" class="d-flex flex-wrap align-center justify-center ga-2 mt-2">
      <p class="text-body-medium">{{ capitalizeHint(hint) }}</p>
      <SignInButtons variant="tonal" />
    </div>
    <v-btn class="mt-4" color="primary" variant="tonal" to="/">
      Back to search
    </v-btn>
  </section>
</template>

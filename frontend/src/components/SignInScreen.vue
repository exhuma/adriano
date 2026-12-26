<script setup lang="ts">
/**
 * Signed-out landing screen, shown instead of a broken/empty page
 * whenever there is no authenticated session yet
 * (module-ux-principles "Show explicit state"). It also stands in for
 * a page that needs a session (`meta.requiresSession`) when a
 * signed-out visitor opens it: the app shell passes a heading and a
 * sentence saying why.
 */
import SignInButtons from "@/components/SignInButtons.vue";
import { useAuth } from "@/composables/useAuth";

withDefaults(
defineProps<{
  /** Heading; the default invites browsing the whole catalog. */
  heading?: string;
  /** The sentence under the heading, saying why a sign-in is needed. */
  text?: string;
}>(),
{
  heading: "Sign in to browse the decision catalog",
  text:
    "This catalog requires an authenticated identity to view decision " +
    "records, trigger polling, or record approvals.",
},
);

const { oidcEnabled, devAuthEnabled } = useAuth();
</script>

<template>
  <v-container
    tag="section"
    :max-width="640"
    aria-labelledby="sign-in-heading"
    class="d-flex flex-column align-center text-center py-14 px-4"
  >
    <v-icon
      icon="mdi-shield-lock-outline"
      size="48"
      color="medium-emphasis"
      aria-hidden="true"
    />
    <h1
      id="sign-in-heading"
      class="text-headline-medium font-weight-medium mt-2"
    >
      {{ heading }}
    </h1>
    <p class="text-body-medium text-medium-emphasis">{{ text }}</p>

    <SignInButtons class="mt-4 justify-center" variant="flat" />

    <p v-if="!oidcEnabled && !devAuthEnabled" class="text-body-medium mt-4">
      No sign-in method is available in this build. Contact an
      administrator to configure an identity provider.
    </p>
  </v-container>
</template>

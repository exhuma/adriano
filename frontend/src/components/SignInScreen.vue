<script setup lang="ts">
/**
 * Signed-out landing screen, shown instead of a broken/empty page
 * whenever there is no authenticated session yet
 * (module-ux-principles "Show explicit state"). It also stands in for
 * a page that needs a session (`meta.requiresSession`) when a
 * signed-out visitor opens it: the app shell passes a heading and a
 * sentence saying why.
 */
withDefaults(
defineProps<{
  /** Heading; the default invites browsing the whole catalog. */
  heading?: string;
  /** The sentence under the heading, saying why a sign-in is needed. */
  text?: string;
  /** Whether OIDC sign-in can be offered. */
  oidcAvailable: boolean;
  /** Whether the gated dev-login entry point can be offered (always
   *  `false` in a production build; see `src/config.ts`). */
  devAuthAvailable: boolean;
}>(),
{
  heading: "Sign in to browse the decision catalog",
  text:
    "This catalog requires an authenticated identity to view decision " +
    "records, trigger polling, or record approvals.",
},
);

defineEmits<{
  /** User chose to sign in with the configured identity provider. */
  "sign-in-oidc": [];
  /** User chose to open the dev-login dialog. */
  "open-dev-login": [];
}>();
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

    <div class="sign-in-actions mt-4 d-flex flex-wrap ga-3 justify-center">
      <v-btn
        v-if="oidcAvailable"
        color="primary"
        variant="flat"
        prepend-icon="mdi-login"
        @click="$emit('sign-in-oidc')"
      >
        Sign in
      </v-btn>
      <v-btn
        v-if="devAuthAvailable"
        color="primary"
        variant="tonal"
        prepend-icon="mdi-flask-outline"
        @click="$emit('open-dev-login')"
      >
        Dev sign-in
      </v-btn>
    </div>

    <p v-if="!oidcAvailable && !devAuthAvailable" class="text-body-medium mt-4">
      No sign-in method is available in this build. Contact an
      administrator to configure an identity provider.
    </p>
  </v-container>
</template>

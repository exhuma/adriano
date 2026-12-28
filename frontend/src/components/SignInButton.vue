<script setup lang="ts">
/**
 * The sign-in entry point of the signed-out app bar, the sign-in
 * screen and the places in a page that tell a visitor to sign in.
 * Renders nothing for a signed-in user.
 */
import { useAuth } from "@/composables/useAuth";

withDefaults(
  defineProps<{
    /** Vuetify button variant. */
    variant?: "flat" | "tonal" | "text";
  }>(),
  { variant: "tonal" },
);

const { signedIn, signIn } = useAuth();
</script>

<template>
  <v-btn
    v-if="!signedIn"
    color="primary"
    :variant="variant"
    prepend-icon="mdi-login"
    @click="signIn"
  >
    Sign in
  </v-btn>
</template>

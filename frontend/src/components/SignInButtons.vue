<script setup lang="ts">
/**
 * The sign-in entry points of the signed-out app bar and of the
 * places in a page that tell a visitor to sign in: "Sign in" when
 * OIDC is available and "Dev sign-in" when the gated dev login is
 * (the same two choices `SignInScreen` offers). Renders nothing for a
 * signed-in user, or when the build offers neither.
 */
import { useAuth } from "@/composables/useAuth";

withDefaults(
  defineProps<{
    /** Vuetify button variant. */
    variant?: "flat" | "tonal" | "text";
  }>(),
  { variant: "tonal" },
);

const {
  signedIn,
  oidcEnabled,
  devAuthEnabled,
  signInWithOidc,
  openDevLogin,
} = useAuth();
</script>

<template>
  <span
    v-if="!signedIn && (oidcEnabled || devAuthEnabled)"
    class="d-inline-flex flex-wrap ga-2"
  >
    <v-btn
      v-if="oidcEnabled"
      color="primary"
      :variant="variant"
      prepend-icon="mdi-login"
      @click="signInWithOidc"
    >
      Sign in
    </v-btn>
    <v-btn
      v-if="devAuthEnabled"
      color="primary"
      :variant="variant"
      prepend-icon="mdi-flask-outline"
      @click="openDevLogin"
    >
      Dev sign-in
    </v-btn>
  </span>
</template>

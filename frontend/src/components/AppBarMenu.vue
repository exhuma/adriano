<script setup lang="ts">
/**
 * Collapsed app-bar contents for narrow viewports (xs/sm): the
 * backend status, configuration-issue warning, the theme choice, and
 * the signed-in user's identity/sign-out action, all reachable from
 * one "Open menu" button instead of overflowing the toolbar
 * (module-ux-principles "Fitt's law & Hick's law": one large,
 * edge-anchored target instead of several cramped ones). The pages
 * are not in here: `MainNav` shows them on every width.
 * Mirrors the desktop app bar's `UserMenu` contents (theme choice +
 * sign-out) so the two never drift into duplicate or conflicting
 * controls.
 *
 * Everything it shows comes from props, and the only side effect it
 * causes is emitting `signOut` for the parent to handle, apart from
 * the two signed-out entries: like `SignInButtons`, they read their
 * availability and actions from `useAuth` (and the theme choice goes
 * through the shared `useThemePreference` singleton `ThemeMenuItems`
 * calls directly). `v-menu`/`v-overlay` already
 * close on Escape and return focus to the activator button, so no
 * extra focus-management code is needed here.
 */
import ThemeMenuItems from "@/components/ThemeMenuItems.vue";
import { useAuth } from "@/composables/useAuth";

defineProps<{
  /** Whether to offer signing in: a signed-out visitor who browses
   *  the public catalog. */
  canSignIn: boolean;
  /** Whether `/healthz` reports a configuration problem. */
  hasConfigProblem: boolean;
  /** Backend status row to render (icon, label, theme colour), or
   *  `null` to omit it -- the backend is healthy, which is the
   *  default state and carries no information worth a row. */
  health: { icon: string; text: string; color?: string } | null;
  /** Signed-in user's display name, or `null` when signed out. */
  userDisplay: string | null;
}>();

defineEmits<{
  /** The user chose "Sign out" from the menu. */
  signOut: [];
}>();

const { oidcEnabled, devAuthEnabled, signInWithOidc, openDevLogin } =
  useAuth();
</script>

<template>
  <v-menu location="bottom end">
    <template #activator="{ props: activatorProps }">
      <v-btn
        v-bind="activatorProps"
        icon="mdi-menu"
        aria-label="Open menu"
        variant="text"
      />
    </template>

    <v-list density="comfortable" nav>
      <v-list-item
        v-if="hasConfigProblem"
        to="/sources"
        aria-label="Configuration issue detected; go to Sources for details"
      >
        <template #prepend>
          <v-icon icon="mdi-cog-outline" color="warning" aria-hidden="true" />
        </template>
        <v-list-item-title>Configuration issue</v-list-item-title>
      </v-list-item>

      <v-list-item v-if="health">
        <template #prepend>
          <v-icon :icon="health.icon" :color="health.color" aria-hidden="true" />
        </template>
        <v-list-item-title>{{ health.text }}</v-list-item-title>
      </v-list-item>

      <template v-if="canSignIn">
        <v-list-item
          v-if="oidcEnabled"
          prepend-icon="mdi-login"
          title="Sign in"
          @click="signInWithOidc"
        />
        <v-list-item
          v-if="devAuthEnabled"
          prepend-icon="mdi-flask-outline"
          title="Dev sign-in"
          @click="openDevLogin"
        />
      </template>
      <template v-if="userDisplay !== null">
        <v-divider v-if="hasConfigProblem || health" class="my-1" />
        <v-list-item :title="userDisplay" subtitle="Signed in" />
        <ThemeMenuItems />
        <v-divider class="my-1" />
        <v-list-item
          prepend-icon="mdi-logout"
          title="Sign out"
          @click="$emit('signOut')"
        />
      </template>
    </v-list>
  </v-menu>
</template>

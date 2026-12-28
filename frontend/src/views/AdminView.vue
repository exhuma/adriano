<script setup lang="ts">
/**
 * What the admins of the instance look after: the shared runners, and
 * spaces that have lost their manager. They read no space because of
 * it, unless they appoint themselves, and the page says so.
 */
import EmptyState from "@/components/EmptyState.vue";
import RunnersPanel from "@/components/runners/RunnersPanel.vue";
import AppointManagerCard from "@/components/spaces/AppointManagerCard.vue";
import { useMe } from "@/composables/useMe";

const { me } = useMe();
</script>

<template>
  <EmptyState
    v-if="!me?.is_admin"
    icon="mdi-shield-lock-outline"
    title="Only for admins"
    text="Your sign-in has no role that makes you an admin of this Adriano."
  />
  <section v-else aria-labelledby="admin-heading">
    <h1
      id="admin-heading"
      class="text-headline-medium font-weight-medium mb-2"
    >
      Administration
    </h1>
    <p class="text-body-medium text-medium-emphasis mb-6">
      Being an admin gives you no access to the content of any space.
    </p>

    <v-card class="mb-6">
      <v-card-title tag="h2" class="text-title-large">
        Shared runners
      </v-card-title>
      <v-card-text>
        <p class="text-body-medium mt-0 mb-4">
          They read the sources of every space that accepts shared runners.
        </p>
        <RunnersPanel
          :space="null"
          empty-text="Spaces that have no runner of their own can't read any
            source."
        />
      </v-card-text>
    </v-card>

    <AppointManagerCard />
  </section>
</template>

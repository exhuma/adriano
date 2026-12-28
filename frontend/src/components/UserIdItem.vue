<script setup lang="ts">
/**
 * The signed-in user's own id in the user menu, to copy. An admin needs
 * it to appoint somebody as the manager of a space.
 */
import CopyValueButton from "@/components/CopyValueButton.vue";

defineProps<{
  /** Id of the user in this Adriano. */
  userId: string;
}>();
</script>

<template>
  <!-- A click must not close the menu before the copy is confirmed. -->
  <v-list-item title="Your user id" @click.stop.prevent>
    <template #subtitle>
      <span class="text-break">{{ userId }}</span>
    </template>
    <template #append>
      <CopyValueButton :value="userId" label="user id" />
    </template>
  </v-list-item>
</template>

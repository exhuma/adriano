<script setup lang="ts">
/**
 * One line of a list of people, roles or invitations: who it is, what
 * they may do, and buttons for it at the end (below on a phone).
 */
import type { Permission } from "@/types/auth";
import { permissionText } from "@/utils/labels";

defineProps<{
  /** Who has the permissions. */
  name: string;
  /** What they may do. */
  permissions: readonly Permission[];
  /** More about it, after the permissions. */
  note?: string;
}>();
</script>

<template>
  <li class="d-flex flex-wrap align-center ga-2 py-3 border-t">
    <div class="flex-1-1 text-break">
      <div class="text-title-medium"><slot name="name">{{ name }}</slot></div>
      <div class="text-body-medium text-medium-emphasis">
        {{ permissionText(permissions) }}<template v-if="note"> · {{ note }}</template>
      </div>
    </div>
    <div v-if="$slots.default" class="d-flex flex-wrap ga-2">
      <slot />
    </div>
  </li>
</template>

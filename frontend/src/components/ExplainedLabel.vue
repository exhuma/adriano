<script setup lang="ts">
/**
 * The label of a radio button or checkbox with a sentence on what the
 * choice means, so that both are read out together.
 */
defineProps<{
  /** The choice. */
  text: string;
  /** What it means. */
  explanation: string;
}>();
</script>

<template>
  <span>
    {{ text }}
    <span class="d-block text-body-small">{{ explanation }}</span>
  </span>
</template>

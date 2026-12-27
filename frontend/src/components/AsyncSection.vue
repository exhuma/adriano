<script setup lang="ts">
/**
 * A part of a page that is read from the server (`useLoaded`): the
 * loading state, the reason why it failed with a way to try again, or
 * its content.
 */
import ErrorState from "@/components/ErrorState.vue";
import LoadingState from "@/components/LoadingState.vue";

defineProps<{
  /** How far the loading is. */
  state: "loading" | "loaded" | "error";
  /** Heading and text of the failure. */
  error: { title: string; text: string };
  /** What is loading, for people. */
  loadingText: string;
}>();

defineEmits<{
  /** The user wants to try again. */
  retry: [];
}>();
</script>

<template>
  <LoadingState v-if="state === 'loading'" :text="loadingText" />
  <ErrorState
    v-else-if="state === 'error'"
    :title="error.title"
    :text="error.text"
    @retry="$emit('retry')"
  />
  <slot v-else />
</template>

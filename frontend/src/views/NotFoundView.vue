<script setup lang="ts">
/** 404 fallback for unmatched routes. */
import NotFoundState from "@/components/NotFoundState.vue";
</script>

<template>
  <NotFoundState
    heading="Page not found"
    heading-id="not-found-heading"
    text="The page you are looking for does not exist."
    icon="mdi-compass-off-outline"
  />
</template>

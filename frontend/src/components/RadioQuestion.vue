<script setup lang="ts" generic="T">
/**
 * Radio buttons under a heading of the form. The label of Vuetify's own
 * group is indented and cut off, so it can't line up with the others.
 */
import { useId } from "vue";

defineProps<{
  /** What is to be chosen. */
  label: string;
}>();

const chosen = defineModel<T>({ required: true });

const labelId = useId();
</script>

<template>
  <div>
    <h3 :id="labelId" class="text-label-large mb-1">{{ label }}</h3>
    <v-radio-group v-model="chosen" :aria-labelledby="labelId">
      <slot />
    </v-radio-group>
  </div>
</template>

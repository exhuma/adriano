<script setup lang="ts">
/**
 * The main pages in the app bar, on every screen width. Pages that do
 * not fit move into a "More" menu; the open page always stays
 * visible. The measuring lives in the shared `OverflowNav`
 * (`vendor/vue-trellis`); this component only gives it Vuetify's look.
 * The buttons are narrower on a phone, so that the open page and
 * "More" fit at 320 px.
 */
import { computed } from "vue";
import { useRoute } from "vue-router";

import OverflowNav from "@trellis/OverflowNav.vue";

/** One page of the main navigation. */
interface Page {
  /** Text of the link. */
  title: string;
  /** Path of the page. */
  to: string;
}

const props = defineProps<{
  /** The pages to link, the most important first: the last ones move
   *  into the menu first. */
  pages: Page[];
}>();

const route = useRoute();
/** The page that is open, or that the open one belongs to. A record
 *  has the address of its space in front, but belongs to the catalog. */
const current = computed(() =>
  props.pages.find(
    ({ to }) =>
      to === route.path ||
      (to !== "/" &&
        route.path.startsWith(`${to}/`) &&
        !route.path.includes("/records/")),
  ),
);
</script>

<template>
  <OverflowNav aria-label="Main" :entries="pages" :current="current">
    <template #entry="{ entry }">
      <v-btn
        :to="entry.to"
        :active="entry === current"
        class="px-2 px-md-4"
        variant="text"
      >
        {{ entry.title }}
      </v-btn>
    </template>
    <template #more="{ entries }">
      <v-menu>
        <template #activator="{ props: activatorProps }">
          <v-btn v-bind="activatorProps" class="px-2 px-md-4" variant="text">
            More
          </v-btn>
        </template>
        <v-list density="comfortable" nav>
          <v-list-item
            v-for="page in entries"
            :key="page.to"
            :title="page.title"
            :to="page.to"
          />
        </v-list>
      </v-menu>
    </template>
  </OverflowNav>
</template>

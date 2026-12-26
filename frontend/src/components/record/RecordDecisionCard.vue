<script setup lang="ts">
/**
 * Record detail page's rendered-document card: the main column's
 * document body for an ordinary decision. One of the few places in
 * the app that use `v-html` (the other is `ErratumTextBlocks.vue`),
 * because `renderedHtml` is sanitized server-side at ingest time with
 * `nh3` before storage. An erratum
 * uses the dedicated `ErratumBody.vue` instead of this card. No
 * separate card title: the page's own `h1`, in `RecordHeader`,
 * already carries the title, and a leading markdown `h1` that repeats
 * it is skipped as well.
 */
import { computed } from "vue";

import { stripLeadingTitleHeading } from "@/utils/renderedHtml";

const props = defineProps<{
  /** Server-sanitized HTML of the document's rendered body. */
  renderedHtml: string;
  /** The record's own title, used only to detect and drop a leading
   *  markdown `h1` that duplicates the page's own `h1`. */
  title: string;
}>();

/** `renderedHtml` with a leading title-duplicate `h1` removed, when
 *  present. */
const bodyHtml = computed(() => stripLeadingTitleHeading(props.renderedHtml, props.title));
</script>

<template>
  <v-card class="mb-4">
    <!-- `text-break` on the card text, not the inner div, so the
         `eslint-disable-next-line` comment stays adjacent to the
         `v-html` line (`overflow-wrap`/`word-break` are inherited,
         so this reaches the markdown body the same way). -->
    <v-card-text class="text-break">
      <!-- eslint-disable-next-line vue/no-v-html -->
      <div class="rendered-markdown text-body-large" v-html="bodyHtml" />
    </v-card-text>
  </v-card>
</template>

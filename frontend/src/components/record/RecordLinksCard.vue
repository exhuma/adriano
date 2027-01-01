<script setup lang="ts">
/**
 * Record detail page sidebar's relationship cards: outbound links
 * ("Related decisions") and inbound links ("Referenced by"). Errata
 * moved to the main column's errata section, since they are content
 * (not a sidebar-sized relationship list) -- see `RecordView`'s
 * `#errata` section. Heading level and list typography come from
 * `RecordSidebar`'s scoped defaults. The lists are not tab stops
 * themselves; their links are. A target's raw
 * UUID (an unresolved link has no record to show a title for) is
 * shown short with copy, never as full running text. The caller
 * (`useRecordDetailView`'s `sidebarInboundLinks`) already removes
 * whichever inbound link the page's lifecycle notice currently
 * states, so "Referenced by" never repeats that fact.
 * each link got `d-inline-block py-1` so its own
 * clickable box is >=24px tall -- `.v-list-item-subtitle`'s
 * `line-height: 1rem` left the link only as tall as its 16px text
 * line (measured 186x16). The link stays a real `<a>`/`router-link`
 * in the list's own tab order (only the `<v-list>` itself is
 * `tabindex="-1"`, G-10), so no accessible name or focus order
 * changed.
 * each link also
 * had no colour class, so it rendered in the browser's own link
 * colour instead of the theme (4.14:1 in dark). `text-primary` fixes
 * that, but `.v-list-item-subtitle` renders at
 * `--v-medium-emphasis-opacity` (an element-level CSS `opacity`,
 * which composites its *whole* subtree against the backdrop, not a
 * `color-mix` any one descendant's own `color` could simply
 * override) -- left alone, that would refade `text-primary` back
 * under 4.5:1 in light (measured 2.92:1). Vuetify's own
 * `--v-list-item-subtitle-opacity` CSS variable (read by that same
 * rule, see the `medium-emphasis-opacity` note in `plugins/vuetify.ts`) is the ladder's
 * hook for overriding it per-instance, set inline to `1` only on the
 * subtitle rows that actually hold this link -- the
 * missing-target rows keep the default fade, unchanged.
 *
 * A link made by a draft is listed like any other, with a
 * "Draft — no effect yet" chip: it changes the target's status only
 * once the draft flag is removed. That is every resolved outbound
 * link of a draft, and each inbound link whose source is a draft.
 *
 * A link to or from another space the reader can read names that
 * space after the title, with a chip that the status stays as it is. One into a space the reader cannot
 * read (`restricted`) is a placeholder: a lock icon, the space id
 * and nothing else, never a link -- the backend withholds the title,
 * the resolution and (inbound) the UUID, and the page must not hint
 * at more.
 */
import RestrictedLinkLabel from "@/components/record/RestrictedLinkLabel.vue";
import ShortIdCopy from "@/components/record/ShortIdCopy.vue";
import StatusChip from "@/components/StatusChip.vue";
import type { InboundLinkOut, OutboundLinkOut } from "@/types/records";
import { useMe } from "@/composables/useMe";
import {
  DRAFT_LINK_LABEL,
  linkTypeLabel,
  OTHER_SPACE_LINK_LABEL,
} from "@/utils/labels";
import { recordPath } from "@/utils/recordPaths";

defineProps<{
  /** The space of the record being viewed; links into another
   *  one name theirs. */
  space: string;
  /** Outbound `updates`/`obsoletes` links. An erratum's own
   *  `corrects` link is replaced by `erratum_for` and never appears
   *  here. */
  outboundLinks: OutboundLinkOut[];
  /** Other records linking to this one. */
  inboundLinks: InboundLinkOut[];
  /** Whether the viewed record is a draft, so its outbound links have
   *  no effect yet. */
  draft: boolean;
}>();

const { spaceName } = useMe();

/**
 * Inline style for a link row's subtitle: full opacity when the row
 * holds a live link, so `text-primary` is not refaded (see above).
 * Restricted rows and outbound links with a missing target are plain
 * labels and keep the default fade. Inbound links have no `resolved`
 * flag; they always resolve unless restricted.
 */
function linkSubtitleStyle(link: {
  restricted: boolean;
  resolved?: boolean;
}): string | undefined {
  return !link.restricted && link.resolved !== false
    ? "--v-list-item-subtitle-opacity: 1"
    : undefined;
}
</script>

<template>
  <v-card
    v-if="outboundLinks.length > 0"
    class="mb-3"
    density="compact"
  >
    <v-card-title>Related decisions</v-card-title>
    <v-list tabindex="-1">
      <v-list-item v-for="(link, index) in outboundLinks" :key="index">
        <v-list-item-title>
          {{ linkTypeLabel(link.link_type) }}
        </v-list-item-title>
        <v-list-item-subtitle
          :style="linkSubtitleStyle(link)"
        >
          <RestrictedLinkLabel
            v-if="link.restricted"
            :space="link.target_space"
          />
          <template v-else-if="link.resolved">
            <span class="d-inline-flex align-center flex-wrap ga-1">
              <router-link
                :to="recordPath(link.target_space, link.target_uuid)"
                class="d-inline-block py-1 text-primary"
              >
                {{ link.target_title ?? "Untitled" }}
              </router-link>
              <ShortIdCopy
                v-if="!link.target_title"
                :value="link.target_uuid"
                label="target UUID"
              />
              <span
                v-if="link.target_space !== space"
                class="text-medium-emphasis"
              >
                in {{ spaceName(link.target_space) }}
              </span>
              <StatusChip v-if="draft" v-bind="DRAFT_LINK_LABEL" />
              <StatusChip
                v-else-if="link.target_space !== space"
                v-bind="OTHER_SPACE_LINK_LABEL"
              />
            </span>
          </template>
          <span
            v-else
            class="text-medium-emphasis d-inline-flex align-center
              flex-wrap ga-1"
          >
            <v-icon icon="mdi-link-off" size="small" aria-hidden="true" />
            Missing target
            <ShortIdCopy :value="link.target_uuid" label="target UUID" />
          </span>
        </v-list-item-subtitle>
      </v-list-item>
    </v-list>
  </v-card>

  <v-card
    v-if="inboundLinks.length > 0"
    class="mb-3"
    density="compact"
  >
    <v-card-title>Referenced by</v-card-title>
    <v-list tabindex="-1">
      <v-list-item
        v-for="(link, index) in inboundLinks"
        :key="index"
      >
        <v-list-item-title>
          {{ linkTypeLabel(link.link_type) }}
        </v-list-item-title>
        <v-list-item-subtitle
          :style="linkSubtitleStyle(link)"
        >
          <RestrictedLinkLabel
            v-if="link.restricted"
            :space="link.source_space"
          />
          <span v-else-if="link.source_space && link.source_uuid" class="d-inline-flex align-center flex-wrap ga-1">
            <router-link
              :to="recordPath(link.source_space, link.source_uuid)"
              class="d-inline-block py-1 text-primary"
            >
              {{ link.source_title }}
            </router-link>
            <span
              v-if="link.source_space !== space"
              class="text-medium-emphasis"
            >
              in {{ spaceName(link.source_space) }}
            </span>
            <StatusChip v-if="link.draft" v-bind="DRAFT_LINK_LABEL" />
            <StatusChip
              v-else-if="link.source_space !== space"
              v-bind="OTHER_SPACE_LINK_LABEL"
            />
          </span>
        </v-list-item-subtitle>
      </v-list-item>
    </v-list>
  </v-card>
</template>

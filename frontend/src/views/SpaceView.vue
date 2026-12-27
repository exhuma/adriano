<script setup lang="ts">
/**
 * One space: what it is, and in tabs with an address of their own its
 * settings, people, sources and runners.
 *
 * Who doesn't manage the space sees the same tabs with less in them,
 * and no Runners tab. A visitor at the published level sees the
 * overview only.
 */
import { computed, watch } from "vue";
import { useRouter } from "vue-router";

import { getSpace } from "@/api/spaces";
import AsyncSection from "@/components/AsyncSection.vue";
import EmptyState from "@/components/EmptyState.vue";
import NotFoundState from "@/components/NotFoundState.vue";
import SpaceOverview from "@/components/spaces/SpaceOverview.vue";
import SpacePeople from "@/components/spaces/SpacePeople.vue";
import SpaceRunners from "@/components/spaces/SpaceRunners.vue";
import SpaceSources from "@/components/spaces/SpaceSources.vue";
import StatusChip from "@/components/StatusChip.vue";
import { useLoaded } from "@/composables/useLoaded";
import { useMe } from "@/composables/useMe";
import type { SpaceOut } from "@/types/spaces";
import { VISIBILITIES } from "@/utils/labels";
import type { SpaceSection } from "@/utils/spacePaths";
import { spacePath } from "@/utils/spacePaths";

const props = defineProps<{
  /** Short name of the space. */
  slug: string;
  /** The open tab; the overview without one. */
  section?: SpaceSection;
}>();

const { signedIn, load: reloadMe } = useMe();
const router = useRouter();
const {
  state,
  error,
  data: space,
  load,
  refresh,
} = useLoaded(() => getSpace(props.slug), "this space");

watch(() => props.slug, load);

const reads = computed(() => space.value?.permissions.includes("read"));
const manages = computed(
  () => space.value?.permissions.includes("manage") === true,
);

const tabs = computed(() => [
  { title: "Overview", to: spacePath(props.slug) },
  { title: "People", to: spacePath(props.slug, "people") },
  { title: "Sources", to: spacePath(props.slug, "sources") },
  ...(manages.value
    ? [{ title: "Runners", to: spacePath(props.slug, "runners") }]
    : []),
]);

/** Take over new settings; other pages show the name, too. */
async function onChanged(changed: SpaceOut): Promise<void> {
  space.value = changed;
  await reloadMe();
}

/** The caller changed what they may do here themselves. */
async function onOwnAccessChanged(): Promise<void> {
  await Promise.all([refresh(), reloadMe()]);
}

/** The space is gone, or the caller has left it. */
async function onLeft(): Promise<void> {
  await reloadMe();
  await router.push("/spaces");
}
</script>

<template>
  <NotFoundState
    v-if="state === 'error' && error.status === 404"
    heading="Space not found"
    heading-id="space-heading"
    text="There is no such space, or you are not one of its people. A
      manager of the space can send you an invitation."
    icon="mdi-shape-outline"
    :hint="signedIn ? null : 'Sign in to see more.'"
  />
  <section v-else :aria-labelledby="space ? 'space-heading' : undefined">
    <v-btn
      to="/spaces"
      :active="false"
      variant="text"
      color="primary"
      prepend-icon="mdi-arrow-left"
      class="mb-2"
    >
      All spaces
    </v-btn>

    <AsyncSection
      :state="state"
      :error="error"
      loading-text="Loading the space…"
      @retry="load"
    >
      <template v-if="space">
        <div class="d-flex flex-wrap align-center ga-3 mb-1">
          <h1
            id="space-heading"
            class="text-headline-medium font-weight-medium text-break my-0"
          >
            {{ space.name }}
          </h1>
          <StatusChip
            :icon="VISIBILITIES[space.visibility].icon"
            :text="VISIBILITIES[space.visibility].text"
          />
        </div>
        <p class="text-body-medium text-medium-emphasis mt-0 mb-4">
          Short name: {{ space.slug }}
        </p>

        <v-tabs v-if="reads" color="primary" class="border-b mb-6">
          <v-tab
            v-for="tab in tabs"
            :key="tab.to"
            :to="tab.to"
            exact
            min-width="0"
          >
            {{ tab.title }}
          </v-tab>
        </v-tabs>

        <SpaceOverview
          v-if="!section"
          :space="space"
          @changed="onChanged"
          @deleted="onLeft"
        />
        <SpacePeople
          v-else-if="section === 'people'"
          :key="`people ${space.slug} ${manages}`"
          :space="space"
          @own-access-changed="onOwnAccessChanged"
          @left="onLeft"
        />
        <SpaceSources
          v-else-if="section === 'sources'"
          :key="`sources ${space.slug} ${manages}`"
          :space="space"
        />
        <SpaceRunners
          v-else-if="manages"
          :key="`runners ${space.slug}`"
          :space="space"
        />
        <EmptyState
          v-else
          icon="mdi-lock-outline"
          title="Only for managers"
          text="The managers of this space look after its runners."
        />
      </template>
    </AsyncSection>
  </section>
</template>

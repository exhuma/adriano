<script setup lang="ts">
/**
 * The spaces the caller sees, and the way to a new one. A signed-out
 * visitor sees the public ones.
 */
import { computed, ref } from "vue";
import { useRouter } from "vue-router";
import { useDisplay } from "vuetify";

import { listSpaces } from "@/api/spaces";
import AsyncSection from "@/components/AsyncSection.vue";
import EmptyState from "@/components/EmptyState.vue";
import NewSpaceDialog from "@/components/spaces/NewSpaceDialog.vue";
import StatusChip from "@/components/StatusChip.vue";
import { useLoaded } from "@/composables/useLoaded";
import { useMe } from "@/composables/useMe";
import type { SpaceOut } from "@/types/spaces";
import { permissionText, VISIBILITIES } from "@/utils/labels";
import { spacePath } from "@/utils/spacePaths";

const { me, signedIn, load: reloadMe } = useMe();
const { state, error, data: spaces, load } = useLoaded(listSpaces, "the spaces");
const router = useRouter();
const { smAndDown } = useDisplay();

const creating = ref(false);
const mayCreate = computed(() => me.value?.may_create_spaces === true);

const emptyText = computed(() =>
  mayCreate.value
    ? "Create a space for your team's ADRs, or ask the managers of an " +
      "existing one for an invitation."
    : "Ask the managers of a space for an invitation. They send you a " +
      "link that lets you in.",
);

/** What the caller may do in a space, or what they see of it. */
function access(space: SpaceOut): string {
  return space.permissions.length
    ? permissionText(space.permissions)
    : "See published ADRs";
}

/** A new space has no source yet, so that is where to go on. */
async function goOn(space: SpaceOut): Promise<void> {
  await reloadMe();
  await router.push(spacePath(space.slug, "sources"));
}
</script>

<template>
  <section aria-labelledby="spaces-heading">
    <div class="d-flex flex-wrap align-center justify-space-between ga-3 mb-2">
      <h1
        id="spaces-heading"
        class="text-headline-medium font-weight-medium my-0"
      >
        Spaces
      </h1>
      <v-btn
        v-if="mayCreate"
        color="primary"
        variant="flat"
        prepend-icon="mdi-plus"
        @click="creating = true"
      >
        New space
      </v-btn>
    </div>
    <p class="text-body-medium text-medium-emphasis mb-4">
      A space holds the ADRs of one team, with the people who read and
      review them.
    </p>

    <AsyncSection
      :state="state"
      :error="error"
      loading-text="Loading the spaces…"
      @retry="load"
    >
      <EmptyState
        v-if="!spaces?.length"
        icon="mdi-shape-outline"
        title="You are not in a space yet"
        :text="emptyText"
      />

      <v-table v-else>
        <caption class="d-sr-only">The spaces you see</caption>
        <thead>
          <tr>
            <th scope="col" class="text-label-large text-medium-emphasis">
              Space
            </th>
            <template v-if="!smAndDown">
              <th scope="col" class="text-label-large text-medium-emphasis">
                Who sees it
              </th>
              <th
                v-if="signedIn"
                scope="col"
                class="text-label-large text-medium-emphasis"
              >
                What you may do
              </th>
            </template>
          </tr>
        </thead>
        <tbody>
          <tr v-for="space in spaces" :key="space.slug">
            <th scope="row" class="py-3">
              <router-link
                :to="spacePath(space.slug)"
                class="d-inline-block py-1 text-primary text-title-medium"
              >
                {{ space.name }}
              </router-link>
              <div class="text-body-small text-medium-emphasis">
                {{ space.slug }}
              </div>
              <div
                v-if="smAndDown"
                class="d-flex flex-wrap align-center ga-2 mt-2"
              >
                <StatusChip
                  :icon="VISIBILITIES[space.visibility].icon"
                  :text="VISIBILITIES[space.visibility].text"
                />
                <span v-if="signedIn" class="text-body-small">
                  {{ access(space) }}
                </span>
              </div>
            </th>
            <template v-if="!smAndDown">
              <td>
                <StatusChip
                  :icon="VISIBILITIES[space.visibility].icon"
                  :text="VISIBILITIES[space.visibility].text"
                />
              </td>
              <td v-if="signedIn">{{ access(space) }}</td>
            </template>
          </tr>
        </tbody>
      </v-table>
    </AsyncSection>

    <NewSpaceDialog v-if="mayCreate" v-model="creating" @created="goOn" />
  </section>
</template>

<script setup lang="ts">
/**
 * The first tab of a space: what it is for, who sees it and how ADRs
 * are approved. Managers get the form with these settings instead, and
 * are told what to do next when the space has no source yet.
 */
import { computed, onMounted, ref } from "vue";

import { listSpaceSources } from "@/api/sources";
import DeleteSpaceCard from "@/components/spaces/DeleteSpaceCard.vue";
import SpaceSettingsForm from "@/components/spaces/SpaceSettingsForm.vue";
import { useMe } from "@/composables/useMe";
import type { SpaceOut } from "@/types/spaces";
import { permissionText, VISIBILITIES } from "@/utils/labels";
import { spacePath } from "@/utils/spacePaths";

const props = defineProps<{
  /** The space. */
  space: SpaceOut;
}>();

defineEmits<{
  /** The settings were saved. */
  changed: [space: SpaceOut];
  /** The space was deleted. */
  deleted: [];
}>();

const { signedIn } = useMe();
const manages = computed(() => props.space.permissions.includes("manage"));

const access = computed(() => {
  if (props.space.permissions.length) {
    return permissionText(props.space.permissions);
  }
  return signedIn.value
    ? "See the published ADRs. Ask a manager of the space for an " +
        "invitation to see more."
    : "See the published ADRs. Sign in if you are one of its people.";
});

const facts = computed(() => [
  {
    label: "Who sees it",
    text: VISIBILITIES[props.space.visibility].explanation,
  },
  { label: "What you may do", text: access.value },
  {
    label: "Approval",
    text: !props.space.approval_required
      ? "ADRs count as soon as they are published; nobody has to accept them."
      : props.space.allow_self_approval
        ? "A reviewer accepts or rejects each ADR, also their own."
        : "A reviewer who is not the author accepts or rejects each ADR.",
  },
]);

// Only a hint: when it can't be loaded, the Sources tab says why.
const withoutSource = ref(false);
onMounted(async () => {
  if (manages.value) {
    const sources = await listSpaceSources(props.space.slug).catch(() => null);
    withoutSource.value = sources?.length === 0;
  }
});
</script>

<template>
  <template v-if="!manages">
    <p v-if="space.description" class="text-body-large text-pre-wrap mb-4">
      {{ space.description }}
    </p>
    <dl>
      <div v-for="fact in facts" :key="fact.label" class="mb-3">
        <dt class="text-label-large">{{ fact.label }}</dt>
        <dd class="text-body-medium text-medium-emphasis ms-0">
          {{ fact.text }}
        </dd>
      </div>
    </dl>
  </template>

  <div class="d-flex flex-wrap align-center ga-3 mb-6">
    <v-btn
      :to="{ path: '/', query: { space: space.slug } }"
      :active="false"
      color="primary"
      variant="tonal"
      prepend-icon="mdi-file-document-multiple-outline"
    >
      Show its ADRs
    </v-btn>
    <template v-if="withoutSource">
      <v-btn
        :to="spacePath(space.slug, 'sources')"
        color="primary"
        variant="flat"
        prepend-icon="mdi-plus"
      >
        Add a source
      </v-btn>
      <span class="text-body-medium">
        This space has no source yet, so it shows no ADRs.
      </span>
    </template>
  </div>

  <template v-if="manages">
    <SpaceSettingsForm
      :space="space"
      class="mb-6"
      @saved="(changed) => $emit('changed', changed)"
    />
    <DeleteSpaceCard :space="space" @deleted="$emit('deleted')" />
  </template>
</template>

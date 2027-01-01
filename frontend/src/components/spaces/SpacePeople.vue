<script setup lang="ts">
/**
 * Who has which permission in a space: the members, the roles of the
 * identity provider, and the open invitations. Managers change them, and
 * the roles only if they are administrators, too.
 */
import { computed } from "vue";

import { listMembers, listRoles } from "@/api/spaces";
import AsyncSection from "@/components/AsyncSection.vue";
import EmptyState from "@/components/EmptyState.vue";
import InvitationsCard from "@/components/spaces/InvitationsCard.vue";
import MembersCard from "@/components/spaces/MembersCard.vue";
import RolesCard from "@/components/spaces/RolesCard.vue";
import { useLoaded } from "@/composables/useLoaded";
import { useMe } from "@/composables/useMe";
import type { SpaceOut } from "@/types/spaces";

const props = defineProps<{
  /** The space. */
  space: SpaceOut;
}>();

const emit = defineEmits<{
  /** The caller may now do more or less here than before. */
  "own-access-changed": [];
  /** The caller has left the space. */
  left: [];
}>();

const { me } = useMe();
const manages = computed(() => props.space.permissions.includes("manage"));

const { state, error, data, load, refresh } = useLoaded(async () => {
  const [members, roles] = await Promise.all([
    listMembers(props.space.slug),
    listRoles(props.space.slug),
  ]);
  return { members, roles };
}, "the people of this space");

/** A linked role can change what the caller may do, too. */
async function onRolesChanged(role: string): Promise<void> {
  await refresh();
  if (me.value?.roles.includes(role)) {
    emit("own-access-changed");
  }
}

async function onMemberChanged(userId: string): Promise<void> {
  await refresh();
  if (userId === me.value?.id) {
    emit("own-access-changed");
  }
}
</script>

<template>
  <EmptyState
    v-if="state === 'error' && error.status === 404"
    icon="mdi-account-group-outline"
    title="Only for the people of this space"
    text="You read this space because it is open to everybody who is
      signed in. Its members see here who else is in it."
  />
  <AsyncSection
    v-else
    :state="state"
    :error="error"
    loading-text="Loading the people…"
    @retry="load"
  >
    <div v-if="data" class="d-flex flex-column ga-6">
      <MembersCard
        :space="space"
        :members="data.members"
        :manages="manages"
        @changed="onMemberChanged"
        @left="$emit('left')"
      />
      <InvitationsCard v-if="manages" :space="space" />
      <RolesCard
        :space="space"
        :roles="data.roles"
        :linkable="manages && !!me?.is_admin"
        @changed="onRolesChanged"
      />
    </div>
  </AsyncSection>
</template>

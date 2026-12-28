<script setup lang="ts">
/**
 * Deletes a space, after its short name was typed. The server refuses
 * once an ADR was accepted or rejected; then this says what to do
 * instead.
 */
import { ref } from "vue";

import { ApiError } from "@/api";
import { deleteSpace } from "@/api/spaces";
import ConfirmDialog from "@/components/dialogs/ConfirmDialog.vue";
import type { SpaceOut } from "@/types/spaces";
import { errorCode } from "@/utils/apiErrors";
import { VISIBILITIES } from "@/utils/labels";

const props = defineProps<{
  /** The space, which the caller manages. */
  space: SpaceOut;
}>();

const emit = defineEmits<{
  /** The space is gone. */
  deleted: [];
}>();

const asking = ref(false);
const hasVerdicts = ref(false);

function ask(): void {
  hasVerdicts.value = false;
  asking.value = true;
}

async function remove(): Promise<void> {
  try {
    await deleteSpace(props.space.slug);
  } catch (error) {
    hasVerdicts.value =
      error instanceof ApiError && errorCode(error) === "space_has_verdicts";
    throw error;
  }
  emit("deleted");
}
</script>

<template>
  <v-card>
    <v-card-title tag="h2" class="text-title-large">
      Delete this space
    </v-card-title>
    <v-card-text>
      Deletes its sources and records. A space can only be deleted as long
      as nobody has accepted or rejected an ADR in it, because these
      decisions are kept for good.
    </v-card-text>
    <v-card-actions class="px-4 pb-4">
      <v-btn
        color="error"
        variant="outlined"
        prepend-icon="mdi-delete-outline"
        @click="ask"
      >
        Delete space
      </v-btn>
    </v-card-actions>
  </v-card>

  <ConfirmDialog
    v-model="asking"
    :title="`Delete “${space.name}”?`"
    confirm-text="Delete space"
    :typed="space.slug"
    :run="remove"
  >
    <p class="text-body-medium my-0">
      Its sources, records, people and push tokens are deleted. This can't
      be undone, and the short name
      <strong>{{ space.slug }}</strong> can never be used again. The files
      in your repositories stay as they are.
    </p>
    <template #refused>
      <template v-if="hasVerdicts">
        To take the space out of use, set who sees it to “{{
          VISIBILITIES.members.text
        }}” and remove its sources. The decisions stay.
      </template>
    </template>
  </ConfirmDialog>
</template>

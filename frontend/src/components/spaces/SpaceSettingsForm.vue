<script setup lang="ts">
/**
 * Everything a manager can change about a space, saved at once.
 */
import { ref } from "vue";

import { changeSpace } from "@/api/spaces";
import ExplainedLabel from "@/components/ExplainedLabel.vue";
import RadioQuestion from "@/components/RadioQuestion.vue";
import { useMe } from "@/composables/useMe";
import { useSubmit } from "@/composables/useSubmit";
import type {
  SpaceChangeIn,
  SpaceOut,
  SpaceVisibility,
} from "@/types/spaces";
import { VISIBILITIES } from "@/utils/labels";

const props = defineProps<{
  /** The space, which the caller manages. */
  space: SpaceOut;
}>();

const emit = defineEmits<{
  /** The server took the settings over. */
  saved: [space: SpaceOut];
}>();

/** The settings as the form changes them. */
function settingsOf(space: SpaceOut): SpaceChangeIn {
  return {
    name: space.name,
    description: space.description,
    visibility: space.visibility,
    approval_required: space.approval_required,
    allow_self_approval: space.allow_self_approval,
    accepts_shared_runners: space.accepts_shared_runners ?? false,
  };
}

const { me } = useMe();
const { busy, error, errors, submit } = useSubmit(["name", "description"]);
const form = ref(settingsOf(props.space));
const saved = ref(false);

/** Whether the server lets the caller choose who sees the space like
 *  this: only an admin opens it to others than its people. */
function mayChoose(visibility: SpaceVisibility): boolean {
  return (
    !!me.value?.is_admin ||
    visibility === "members" ||
    visibility === props.space.visibility
  );
}

async function save(): Promise<void> {
  saved.value = false;
  saved.value = await submit(async () => {
    const space = await changeSpace(props.space.slug, form.value);
    form.value = settingsOf(space);
    emit("saved", space);
  });
}
</script>

<template>
  <v-form novalidate @submit.prevent="save" @input="saved = false">
    <v-card>
      <v-card-title tag="h2" class="text-title-large">Settings</v-card-title>
      <v-card-text class="d-flex flex-column ga-4 pt-2">
        <v-text-field
          v-model="form.name"
          label="Name"
          :error-messages="errors.name"
          autocomplete="off"
          max-width="720"
          class="flex-0-0"
        />
        <v-textarea
          v-model="form.description"
          label="Description"
          :error-messages="errors.description"
          rows="2"
          auto-grow
          max-width="720"
          class="flex-0-0"
        />

        <RadioQuestion v-model="form.visibility" label="Who sees the space">
          <v-radio
            v-for="(choice, value) in VISIBILITIES"
            :key="value"
            :value="value"
            :disabled="!mayChoose(value)"
            class="ms-n2 mb-1"
          >
            <template #label>
              <ExplainedLabel
                :text="choice.text"
                :explanation="choice.explanation"
              />
            </template>
          </v-radio>
        </RadioQuestion>
        <p
          v-if="!me?.is_admin"
          class="text-body-medium text-medium-emphasis mt-n4 mb-0"
        >
          Only an administrator who also manages the space can open it to
          others.
        </p>

        <div>
          <h3 class="text-label-large mb-1">Approval</h3>
          <v-checkbox v-model="form.approval_required">
            <template #label>
              <ExplainedLabel
                text="ADRs need approval"
                explanation="A reviewer accepts or rejects each ADR. Without this, an
                  ADR counts as soon as it is published."
              />
            </template>
          </v-checkbox>
          <v-checkbox v-model="form.allow_self_approval">
            <template #label>
              <ExplainedLabel
                text="Authors may approve their own work"
                explanation="Useful for a person alone or a very small team. Adriano
                  knows the author only of drafts that a CI job has sent with
                  an author."
              />
            </template>
          </v-checkbox>
        </div>
        <div>
          <h3 class="text-label-large mb-1">Runners</h3>
          <v-checkbox v-model="form.accepts_shared_runners">
            <template #label>
              <ExplainedLabel
                text="Accept shared runners"
                explanation="Runners of this Adriano, looked after by its admins, may
                  read the sources of the space. Without this, the space needs
                  a runner of its own."
              />
            </template>
          </v-checkbox>
        </div>
      </v-card-text>
      <v-alert
        v-if="error"
        type="error"
        variant="tonal"
        role="alert"
        class="mx-4 mb-2"
      >
        {{ error }}
      </v-alert>
      <v-card-actions class="px-4 pb-4">
        <v-btn type="submit" color="primary" variant="flat" :loading="busy">
          Save
        </v-btn>
        <span class="text-body-medium" role="status" aria-live="polite">
          {{ saved ? "Saved." : "" }}
        </span>
      </v-card-actions>
    </v-card>
  </v-form>
</template>

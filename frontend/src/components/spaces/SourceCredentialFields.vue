<script setup lang="ts">
/**
 * How a source is read: without an access token, with one that is
 * stored in Adriano, or with one that only a runner knows.
 */
import { computed } from "vue";

import ExplainedLabel from "@/components/ExplainedLabel.vue";
import RadioQuestion from "@/components/RadioQuestion.vue";
import type { CredentialChoice, SourceForm } from "@/utils/sourceForm";

const props = defineProps<{
  /** Names of the tokens that the usable runners offer. */
  tokenNames: string[];
  /** Messages by field. */
  errors: Record<string, string>;
  /** Whether a token is stored, which can be kept. */
  mayKeep: boolean;
}>();

const form = defineModel<SourceForm>({ required: true });

const choices = computed(() => {
  const all: { value: CredentialChoice; label: string; text: string }[] = [
    { value: "none", label: "None", text: "Anybody can read it." },
    {
      value: "keep",
      label: "Keep the stored one",
      text: "Not possible when the address moves to another server.",
    },
    {
      value: "stored",
      label: props.mayKeep ? "Store another one" : "Stored in Adriano",
      text:
        "Kept encrypted, and sent to the runner that reads the source. " +
        "Other managers can get at it by adding a runner.",
    },
    {
      value: "runner",
      label: "Held by a runner",
      text:
        "Only its name is stored here. The token stays in the " +
        "configuration of the runner.",
    },
  ];
  return all.filter(({ value }) => value !== "keep" || props.mayKeep);
});
</script>

<template>
  <div>
    <RadioQuestion v-model="form.credential" label="Access token">
      <v-radio
        v-for="choice in choices"
        :key="choice.value"
        :value="choice.value"
        class="ms-n2 mb-1"
      >
        <template #label>
          <ExplainedLabel :text="choice.label" :explanation="choice.text" />
        </template>
      </v-radio>
    </RadioQuestion>
    <v-text-field
      v-if="form.credential === 'stored'"
      v-model="form.token"
      type="password"
      autocomplete="new-password"
      label="Access token"
      hint="Read access is enough."
      :error-messages="errors.token"
      class="mt-3"
    />
    <v-combobox
      v-if="form.credential === 'runner'"
      v-model="form.tokenName"
      :items="tokenNames"
      label="Name of the token"
      hint="As in the configuration of the runner, for example gitlab-ro."
      :error-messages="errors['token name']"
      class="mt-3"
    />
  </div>
</template>

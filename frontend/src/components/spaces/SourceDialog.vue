<script setup lang="ts">
/**
 * Adds a source to a space or changes one. The fields depend on the
 * kind of source, which can't change later.
 *
 * What the usable runners offer is proposed, but any text goes: a
 * runner may start to offer something later.
 */
import { computed, ref, watch } from "vue";

import { listRunners } from "@/api/runners";
import { addSource, changeSource } from "@/api/sources";
import FormDialog from "@/components/dialogs/FormDialog.vue";
import RadioQuestion from "@/components/RadioQuestion.vue";
import SourceCredentialFields from "@/components/spaces/SourceCredentialFields.vue";
import { useSubmit } from "@/composables/useSubmit";
import type { ManagedSourceOut, RunnerOut } from "@/types/sources";
import type { SpaceOut } from "@/types/spaces";
import {
  newSourceForm,
  SOURCE_FIELDS,
  SOURCE_FORM_HINTS,
  sourceBody,
  sourceFormOf,
} from "@/utils/sourceForm";

const props = defineProps<{
  /** The space, which the caller manages. */
  space: SpaceOut;
  /** The source to change, `null` for a new one. */
  source: ManagedSourceOut | null;
}>();

const emit = defineEmits<{
  /** The source was saved; its sync is queued. */
  saved: [];
}>();

const KINDS = [
  { value: "git", label: "Git repository" },
  { value: "gitlab", label: "GitLab groups or projects" },
  { value: "folder", label: "Folder on a runner" },
];

const open = defineModel<boolean>({ required: true });
const { busy, error, errors, reset, submit } = useSubmit(
  SOURCE_FIELDS,
  { hints: SOURCE_FORM_HINTS, about: { token: /access token/i } },
);
const form = ref(newSourceForm());
const runners = ref<RunnerOut[]>([]);

watch(open, async (isOpen) => {
  if (!isOpen) {
    // Don't keep a token that was typed in.
    form.value.token = "";
    return;
  }
  reset();
  form.value = props.source ? sourceFormOf(props.source) : newSourceForm();
  // Without the list, the names can still be typed.
  runners.value = await listRunners(props.space.slug).catch(() => []);
});

const addressField = computed(() =>
  form.value.adapter === "gitlab"
    ? {
        label: "Address of GitLab",
        hint: "For example https://gitlab.example.org.",
      }
    : {
        label: "Address",
        hint:
          "For example https://git.example.org/team/shop.git. Starts with " +
          "https:// or ssh://.",
      },
);

const folders = computed(() => offered("folders"));
const tokenNames = computed(() => offered("credentials"));
function offered(what: "folders" | "credentials"): string[] {
  return [...new Set(runners.value.flatMap((runner) => runner[what]))].sort();
}

const runnerOptions = computed(() => {
  const options: { title: string; value: string | null }[] = [
    { title: "Any runner that can read it", value: null },
    ...runners.value.map(({ id, name }) => ({ title: name, value: id })),
  ];
  const { runnerId } = form.value;
  return options.some(({ value }) => value === runnerId)
    ? options
    : [
        ...options,
        { title: "The present one, no longer usable here", value: runnerId },
      ];
});

async function save(): Promise<void> {
  const saved = await submit(async () => {
    const { adapter, ...change } = sourceBody(form.value);
    if (props.source) {
      await changeSource(props.space.slug, props.source.id, change);
    } else {
      await addSource(props.space.slug, { adapter, ...change });
    }
  });
  if (saved) {
    open.value = false;
    emit("saved");
  }
}
</script>

<template>
  <FormDialog
    v-model="open"
    :title="source ? `Edit “${source.name}”` : 'Add a source'"
    :submit-text="source ? 'Save and sync' : 'Add source'"
    :busy="busy"
    :error="error"
    :max-width="640"
    @submit="save"
  >
    <div class="d-flex flex-column ga-4 pt-2">
      <RadioQuestion
        v-if="!source"
        v-model="form.adapter"
        label="What do you want to read?"
      >
        <v-radio
          v-for="kind in KINDS"
          :key="kind.value"
          :value="kind.value"
          :label="kind.label"
          class="ms-n2"
        />
      </RadioQuestion>

      <v-text-field
        v-model="form.name"
        label="Name"
        hint="How people see it in the catalog, for example “shop”."
        :error-messages="errors.name"
        autocomplete="off"
      />

      <template v-if="form.adapter === 'folder'">
        <v-alert
          v-if="!folders.length"
          type="info"
          variant="tonal"
          density="compact"
        >
          No runner offers a folder to this space yet. Whoever looks after a
          runner names the folders in its configuration file.
        </v-alert>
        <v-combobox
          v-model="form.folder"
          :items="folders"
          label="Folder"
          hint="The name from the configuration of the runner, not a path."
          :error-messages="errors.folder"
        />
      </template>
      <v-text-field
        v-else
        v-model="form.url"
        v-bind="addressField"
        type="url"
        :error-messages="errors.url"
        autocomplete="off"
        spellcheck="false"
      />
      <template v-if="form.adapter === 'gitlab'">
        <v-textarea
          v-model="form.groups"
          label="Groups"
          hint="One per line, for example team/apps. All projects in a
            group and its subgroups are read."
          :error-messages="errors.groups"
          rows="2"
          auto-grow
          spellcheck="false"
        />
        <v-textarea
          v-model="form.projects"
          label="Single projects"
          hint="One per line, for example team/shop. Name at least one group
            or project."
          :error-messages="errors.projects ?? errors.source"
          rows="2"
          auto-grow
          spellcheck="false"
        />
      </template>
      <v-text-field
        v-if="form.adapter !== 'folder'"
        v-model="form.ref"
        label="Branch or tag (optional)"
        hint="Empty: the default branch."
        :error-messages="errors.ref"
        autocomplete="off"
        spellcheck="false"
      />
      <v-text-field
        v-model="form.path"
        label="Subfolder (optional)"
        hint="Where the ADRs are, for example doc/decisions. Empty:
          everywhere."
        :error-messages="errors.path"
        autocomplete="off"
        spellcheck="false"
      />

      <SourceCredentialFields
        v-if="form.adapter !== 'folder'"
        v-model="form"
        :token-names="tokenNames"
        :errors="errors"
        :may-keep="source?.credential.kind === 'stored'"
      />

      <v-select
        v-model="form.runnerId"
        :items="runnerOptions"
        label="Runner"
        hint="The program that reads the source."
      />
      <v-text-field
        v-model.number="form.minutes"
        type="number"
        min="1"
        label="Minutes between two syncs"
        :error-messages="errors.interval_seconds"
        max-width="240"
      />
    </div>
  </FormDialog>
</template>

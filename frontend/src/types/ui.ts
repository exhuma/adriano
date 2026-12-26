/** One labelled option for a `v-select`. */
export interface SelectOption<T> {
  title: string;
  value: T;
  /** Vuetify list-item props of this option (`subtitle` marks it). */
  props?: { subtitle?: string };
}

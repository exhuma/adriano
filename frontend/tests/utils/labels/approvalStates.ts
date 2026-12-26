/**
 * Every approval state the backend can send, for tests that check a
 * label map covers all of them. Typed as a record of every
 * `ApprovalStateCode`, so the typecheck fails when the OpenAPI types
 * gain a state this list lacks.
 */
import type { ApprovalStateCode } from "@/types/records";

const STATES = {
  draft: true,
  policy_missing: true,
  not_required: true,
  accepted: true,
  rejected: true,
  changed_since_acceptance: true,
  pending: true,
} satisfies Record<ApprovalStateCode, true>;

export const ALL_APPROVAL_STATES = Object.keys(STATES) as ApprovalStateCode[];

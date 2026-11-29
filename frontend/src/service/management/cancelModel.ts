// The pure model of the staff cancellation of a ticket (task 30.24; R13.11 to R13.15, R14.4, R23.12).
// No React, no DOM, no i18n instance: components translate the keys and codes this module returns, so the
// decisions are testable without a renderer.
import { isStaffApiError } from '../api/staff';
import type { StaffHistoryEntry, StatusChangeBody, TicketStatus } from '../api/staffTypes';
import { codeOf, errorKeyOf } from './ticketDetailModel';

/** The longest reason, in characters after trimming (R13.11). */
export const CANCEL_REASON_MAX = 1000;

/** The only field of the cancellation, which is also the key of a 422 `fields` map. */
export const CANCEL_REASON_FIELD = 'reason';

/** The code the server answers a missing, blank or too long reason with. */
export const CANCEL_REASON_CODE = 'invalid_history_text';

/** The locale key of the failed action, for the message the status section shows when the ticket changed meanwhile. */
export const CANCEL_ACTION_KEY = 'management.ticket.cancel.action';

/**
 * True when the "Cancel ticket…" control is offered: every staff role, only while the displayed status is
 * Received or In Progress (R13.15). A resolved or cancelled ticket has none. The role is not an input on
 * purpose: the technician is no exception.
 */
export function canStaffCancel(status: TicketStatus): boolean {
  return status === 'received' || status === 'in_progress';
}

/** The reason is valid when it has 1 to 1000 characters after trimming. */
export function isValidReason(reason: string): boolean {
  const length = reason.trim().length;
  return length >= 1 && length <= CANCEL_REASON_MAX;
}

/** The code of a reason that cannot be sent, found before any request; null when it can be sent. Same limits as the server. */
export function validateReason(reason: string): string | null {
  return isValidReason(reason) ? null : CANCEL_REASON_CODE;
}

/** The body of the status change to Cancelled: the status the page displays, and the trimmed reason (R13.11). */
export function cancelStatusBody(from: TicketStatus, reason: string): StatusChangeBody {
  return { expected_status: from, target_status: 'cancelled', cancellation: { reason: reason.trim() } };
}

/** The characters typed, for the counter. The raw length: it is what the textarea limit counts. */
export function reasonLength(reason: string): number {
  return reason.length;
}

/**
 * The locale key of the text shown by a failing reason field. `invalid_history_text` has its own text here,
 * because the catalogue text of that code talks about the treatment description.
 */
export function reasonErrorKey(code: string): string {
  return code === CANCEL_REASON_CODE ? 'management.ticket.cancel.reasonError' : errorKeyOf(code);
}

// --- failures --------------------------------------------------------------------------------------

/** Codes that say the ticket is no longer what the page showed: the page reloads it and closes the dialog (R13.9, R14.8). */
const STATE_CODES: readonly string[] = ['ticket_status_changed', 'invalid_transition', 'ticket_not_found'];

export interface CancelFailure {
  /** The code of the failing reason field, or null. */
  readonly reason: string | null;
  /** The code to show above the field when the reason is not the problem, or null. */
  readonly code: string | null;
  /**
   * True when the ticket changed meanwhile or is gone: the page closes the dialog, shows the message beside the
   * status and reloads the ticket, which then shows its current status.
   */
  readonly stale: boolean;
}

/** A failure found by `validateReason` before any request. */
export function localFailure(code: string): CancelFailure {
  return { reason: code, code: null, stale: false };
}

/**
 * Splits a failed cancellation (R13.13, R14.4):
 *
 *   422 invalid_history_text on `reason`   field error
 *   409 ticket_status_changed / invalid_transition, 404   stale: reload, message beside the status
 *   anything else (403, 401, 422 unknown_field, 5xx, network)   a message above the field, the dialog stays
 */
export function cancelFailureOf(error: unknown): CancelFailure {
  if (isStaffApiError(error)) {
    const own = Object.prototype.hasOwnProperty.call(error.fields, CANCEL_REASON_FIELD)
      ? error.fields[CANCEL_REASON_FIELD]
      : undefined;
    if (own !== undefined) return { reason: own, code: null, stale: false };
    if (error.code === CANCEL_REASON_CODE) return { reason: CANCEL_REASON_CODE, code: null, stale: false };
  }
  const code = codeOf(error);
  return { reason: null, code, stale: STATE_CODES.includes(code) };
}

// --- the history -----------------------------------------------------------------------------------

/** True for the entry that holds the reason of a staff cancel. An entry with no `kind` is a note. */
export function isCancellationEntry(entry: Pick<StaffHistoryEntry, 'kind'>): boolean {
  return entry.kind === 'cancellation';
}

/** The locale key of the line that names the author of an entry: "Cancelled by {{name}}" or "Technician: {{name}}". */
export function entryAuthorKey(entry: Pick<StaffHistoryEntry, 'kind'>): string {
  return isCancellationEntry(entry) ? 'management.ticket.history.cancelledBy' : 'management.ticket.history.by';
}

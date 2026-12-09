// View model of the Notifications screen (tasks 30.28 and 30.33; R32.1 to R32.3, R32.10 to R32.12, R23.12): up to
// three recipient e-mail addresses, up to three Telegram chat ids and the one mode shared by e-mail, Telegram and
// browser alerts. Pure: no React, no DOM, no i18n instance, no network.
//
// The server stays the authority for every rule: the address grammar, trimming, lower-casing, de-duplication, the
// limit of three distinct addresses and the two modes. What lives here is the draft the three inputs hold, the
// body one Save sends (each address trimmed, blank ones dropped, so an emptied input removes the address), which
// part of the form a refusal belongs to, and the keys of the messages. The browser never judges an address.
import { errorTextKey, type ErrorTextKey } from './configModel';
import type { NotificationSettings, NotifyMode } from '../api/staffListsTypes';

export type { ErrorTextKey } from './configModel';

/** The number of address inputs (R32.1: 0 to 3 addresses). */
export const NOTIFY_SLOTS = 3;

/** The number of Telegram chat id inputs (R32.10: 0 to 3 chats). */
export const TELEGRAM_SLOTS = 3;

/** The longest chat id the server accepts, and the `maxLength` of every chat input (R32.11). */
export const TELEGRAM_CHAT_MAX_LENGTH = 20;

/** The longest address the server accepts, and the `maxLength` of every input (R32.3). */
export const NOTIFY_EMAIL_MAX_LENGTH = 254;

/** The two modes in the order they are shown. */
export const NOTIFY_MODES: readonly NotifyMode[] = ['all', 'urgent'];

export const DEFAULT_NOTIFY_MODE: NotifyMode = 'all';

/** True for a value that is one of the two modes. */
export function isNotifyMode(value: unknown): value is NotifyMode {
  return value === 'all' || value === 'urgent';
}

// --- the draft -----------------------------------------------------------------------------------------

/** What the form holds: the text of each of the three inputs, as typed, and the chosen mode. */
export interface NotificationsDraft {
  /** Always `NOTIFY_SLOTS` entries. An empty text is an unused slot. */
  readonly emails: readonly string[];
  /** Always `TELEGRAM_SLOTS` entries. An empty text is an unused slot. */
  readonly chats: readonly string[];
  readonly mode: NotifyMode;
}

/** The draft of the settings the server holds: the stored addresses fill the first inputs, the rest stay empty. */
export function draftFromSettings(settings: NotificationSettings): NotificationsDraft {
  const emails = Array.from({ length: NOTIFY_SLOTS }, (_, index) => settings.notify_emails[index] ?? '');
  const chats = Array.from({ length: TELEGRAM_SLOTS }, (_, index) => settings.telegram_chat_ids[index] ?? '');
  return { emails, chats, mode: isNotifyMode(settings.notify_mode) ? settings.notify_mode : DEFAULT_NOTIFY_MODE };
}

/** The user typed in input `index` (0 to 2). An index outside the inputs changes nothing. */
export function draftWithEmail(draft: NotificationsDraft, index: number, value: string): NotificationsDraft {
  if (!Number.isInteger(index) || index < 0 || index >= draft.emails.length) return draft;
  return { ...draft, emails: draft.emails.map((email, at) => (at === index ? value : email)) };
}

/** The user typed in chat input `index` (0 to 2). An index outside the inputs changes nothing. */
export function draftWithChat(draft: NotificationsDraft, index: number, value: string): NotificationsDraft {
  if (!Number.isInteger(index) || index < 0 || index >= draft.chats.length) return draft;
  return { ...draft, chats: draft.chats.map((chat, at) => (at === index ? value : chat)) };
}

/** The user chose a mode. */
export function draftWithMode(draft: NotificationsDraft, mode: NotifyMode): NotificationsDraft {
  return { ...draft, mode };
}

/**
 * The body of one Save (all three members, as the server requires): every address and chat id trimmed and blank
 * ones left out, in the order of the inputs. Lower-casing, duplicates and the limit of three are the server's to decide.
 */
export function notificationsBody(draft: NotificationsDraft): NotificationSettings {
  return {
    notify_emails: draft.emails.map((email) => email.trim()).filter((email) => email !== ''),
    notify_mode: draft.mode,
    telegram_chat_ids: draft.chats.map((chat) => chat.trim()).filter((chat) => chat !== ''),
  };
}

// --- errors --------------------------------------------------------------------------------------------

/** The three parts of the form a refusal can belong to, in the order the screen shows them. */
export type NotificationsFieldName = 'notify_emails' | 'telegram_chat_ids' | 'notify_mode';

export const NOTIFICATIONS_FIELD_ORDER: readonly NotificationsFieldName[] = [
  'notify_emails',
  'telegram_chat_ids',
  'notify_mode',
];

export interface NotificationsFormErrors {
  /** The text key of each failing part. `notify_emails` belongs to the whole group of addresses. */
  readonly fields: Readonly<Partial<Record<NotificationsFieldName, ErrorTextKey>>>;
  /** A refusal that belongs to no part (a server error, the network, a role). Null when none. */
  readonly form: ErrorTextKey | null;
}

export const NO_NOTIFICATIONS_ERRORS: NotificationsFormErrors = { fields: {}, form: null };

function isNotificationsField(name: string): name is NotificationsFieldName {
  return (NOTIFICATIONS_FIELD_ORDER as readonly string[]).includes(name);
}

/** The field a code of the settings belongs to when the server names none. */
function fieldOfCode(code: string): NotificationsFieldName | null {
  if (code === 'invalid_notify_email' || code === 'too_many_notify_emails') return 'notify_emails';
  if (code === 'invalid_telegram_chat' || code === 'too_many_telegram_chats') return 'telegram_chat_ids';
  if (code === 'invalid_notify_mode') return 'notify_mode';
  return null;
}

/**
 * The messages of a refused save. A 422 names every failing part (`fields`: `notify_emails`, `notify_mode`) and
 * each becomes the message of that part; the message of `notify_emails` cannot say which entry failed, so it is
 * shown for the whole group of addresses. A refusal that names a code of the settings but no field is read the
 * same way. Anything else (a server error, the network, the role) is a message for the whole form.
 */
export function notificationsFormErrors(
  code: string,
  fields: Readonly<Record<string, string>> = {},
): NotificationsFormErrors {
  const byField: Partial<Record<NotificationsFieldName, ErrorTextKey>> = {};
  for (const [name, fieldCode] of Object.entries(fields)) {
    if (isNotificationsField(name)) byField[name] = errorTextKey(fieldCode);
  }
  if (Object.keys(byField).length > 0) return { fields: byField, form: null };
  const field = fieldOfCode(code);
  if (field !== null) return { fields: { [field]: errorTextKey(code) }, form: null };
  return { fields: {}, form: errorTextKey(code) };
}

/** The first failing part in screen order, to take keyboard focus after a refusal (R23.12). */
export function firstFailingNotificationsField(errors: NotificationsFormErrors): NotificationsFieldName | null {
  return NOTIFICATIONS_FIELD_ORDER.find((name) => errors.fields[name] !== undefined) ?? null;
}

/**
 * The inputs the group error of the addresses marks as invalid: those that hold an address, since the message
 * cannot say which one failed. When none holds text, all of them.
 */
export function markedEmailIndexes(draft: NotificationsDraft, errors: NotificationsFormErrors): readonly number[] {
  if (errors.fields.notify_emails === undefined) return [];
  const filled = draft.emails.flatMap((email, index) => (email.trim() === '' ? [] : [index]));
  return filled.length > 0 ? filled : draft.emails.map((_, index) => index);
}

/** The chat inputs the group error of the Telegram chats marks as invalid: those that hold an id, else all. */
export function markedChatIndexes(draft: NotificationsDraft, errors: NotificationsFormErrors): readonly number[] {
  if (errors.fields.telegram_chat_ids === undefined) return [];
  const filled = draft.chats.flatMap((chat, index) => (chat.trim() === '' ? [] : [index]));
  return filled.length > 0 ? filled : draft.chats.map((_, index) => index);
}

/** An edited part is no longer the refused value, so its message goes away. */
export function withoutNotificationsError(
  errors: NotificationsFormErrors,
  field: NotificationsFieldName,
): NotificationsFormErrors {
  if (errors.fields[field] === undefined) return errors;
  const rest = { ...errors.fields };
  delete rest[field];
  return { fields: rest, form: errors.form };
}

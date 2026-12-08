// The markup of the Notifications form (task 30.28; R32.1 to R32.3, R23.12). Props in, markup out: no query, no
// timers, so a static render can test it. `NotificationsPage` owns the data and the handlers.
//
// Three groups (the Telegram chats came with task 30.33). The addresses: three inputs, each with its own visible label ("E-mail address 1" to "3"), typed left
// to right in both languages, with the hint "up to three, leave a field empty to remove one". The Telegram chats:
// three text inputs (a group's id is negative) with their own help text. The mode, shared by e-mail, Telegram and
// browser alerts: two radio buttons in a fieldset whose legend is "Send a notification for". A help line says that nothing is sent while no
// address is entered and that the residents' phone numbers and names are never in the e-mail.
//
// The refusal of the addresses cannot say which entry failed, so its message stands under the group, the group's
// `aria-describedby` points at it, and every input that holds an address carries `aria-invalid`.
import type { FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import {
  NOTIFY_EMAIL_MAX_LENGTH,
  NOTIFY_MODES,
  TELEGRAM_CHAT_MAX_LENGTH,
  firstFailingNotificationsField,
  markedChatIndexes,
  markedEmailIndexes,
  type NotificationsDraft,
  type NotificationsFieldName,
  type NotificationsFormErrors,
} from './notificationsModel';
import type { NotifyMode } from '../api/staffListsTypes';
import { SERVICE_NAMESPACE } from './namespace';
import './config.css';

export const NOTIFICATIONS_FORM_ID = 'config-notifications-form';
export const NOTIFICATIONS_FORM_ERROR_ID = 'config-notifications-form-error';

const EMAILS_HINT_ID = 'config-notifications-emails-hint';
const EMAILS_ERROR_ID = 'config-notifications-emails-error';
const CHATS_HINT_ID = 'config-notifications-chats-hint';
const CHATS_ERROR_ID = 'config-notifications-chats-error';
const CHATS_HELP_ID = 'config-notifications-chats-help';
const MODE_ERROR_ID = 'config-notifications-mode-error';
const HELP_ID = 'config-notifications-help';

/** The element id of an address input (0 to 2), also the target of its label. */
export function notificationsEmailId(index: number): string {
  return `config-notifications-email-${index + 1}`;
}

/** The element id of a Telegram chat input (0 to 2), also the target of its label. */
export function notificationsChatId(index: number): string {
  return `config-notifications-chat-${index + 1}`;
}

/** The element id of a mode's radio button. */
export function notificationsModeId(mode: NotifyMode): string {
  return `config-notifications-mode-${mode}`;
}

/**
 * The element that takes keyboard focus after a refusal: the first address that is marked for the addresses, the
 * chosen radio button for the mode. Null when nothing failed in a field.
 */
export function notificationsFocusId(draft: NotificationsDraft, errors: NotificationsFormErrors): string | null {
  const field: NotificationsFieldName | null = firstFailingNotificationsField(errors);
  if (field === 'notify_emails') return notificationsEmailId(markedEmailIndexes(draft, errors)[0] ?? 0);
  if (field === 'telegram_chat_ids') return notificationsChatId(markedChatIndexes(draft, errors)[0] ?? 0);
  if (field === 'notify_mode') return notificationsModeId(draft.mode);
  return null;
}

const MODE_TEXT_KEYS: Readonly<Record<NotifyMode, string>> = {
  all: 'management.settings.notifications.modeAll',
  urgent: 'management.settings.notifications.modeUrgent',
};

export interface NotificationsFormViewProps {
  readonly draft: NotificationsDraft;
  readonly errors: NotificationsFormErrors;
  readonly pending: boolean;
  readonly onEmailChange: (index: number, value: string) => void;
  readonly onChatChange: (index: number, value: string) => void;
  readonly onModeChange: (mode: NotifyMode) => void;
  readonly onSubmit: (event: FormEvent) => void;
}

export function NotificationsFormView({
  draft,
  errors,
  pending,
  onEmailChange,
  onChatChange,
  onModeChange,
  onSubmit,
}: NotificationsFormViewProps) {
  const { t } = useTranslation(SERVICE_NAMESPACE);
  const errorText = (key: string | undefined): string | null =>
    key === undefined ? null : `${t('a11y.errorPrefix')} ${t(key)}`;
  const emailsMessage = errorText(errors.fields.notify_emails);
  const chatsMessage = errorText(errors.fields.telegram_chat_ids);
  const modeMessage = errorText(errors.fields.notify_mode);
  const formMessage = errorText(errors.form ?? undefined);
  const marked = markedEmailIndexes(draft, errors);
  const markedChats = markedChatIndexes(draft, errors);

  return (
    <form id={NOTIFICATIONS_FORM_ID} className="form config-form config-notifications" noValidate onSubmit={onSubmit}>
      <fieldset
        className="config-label-group"
        aria-describedby={emailsMessage === null ? EMAILS_HINT_ID : `${EMAILS_HINT_ID} ${EMAILS_ERROR_ID}`}
      >
        <legend>{t('management.settings.notifications.emailsLegend')}</legend>
        <p id={EMAILS_HINT_ID} className="field__hint">
          {t('management.settings.notifications.emailsHint')}
        </p>
        <div className="config-notifications__emails">
          {draft.emails.map((email, index) => (
            <div className="field" key={notificationsEmailId(index)}>
              <label className="field__label" htmlFor={notificationsEmailId(index)}>
                {t('management.settings.notifications.emailLabel', { number: index + 1 })}
              </label>
              <input
                id={notificationsEmailId(index)}
                name={`notify_email_${index + 1}`}
                className="input config-notifications__input"
                type="email"
                dir="ltr"
                autoComplete="off"
                inputMode="email"
                spellCheck={false}
                maxLength={NOTIFY_EMAIL_MAX_LENGTH}
                value={email}
                aria-invalid={marked.includes(index)}
                {...(emailsMessage !== null && marked.includes(index) ? { 'aria-describedby': EMAILS_ERROR_ID } : {})}
                disabled={pending}
                onChange={(event) => onEmailChange(index, event.target.value)}
              />
            </div>
          ))}
        </div>
        {emailsMessage === null ? null : (
          <p id={EMAILS_ERROR_ID} className="form__error">
            {emailsMessage}
          </p>
        )}
      </fieldset>

      <fieldset
        className="config-label-group"
        aria-describedby={
          chatsMessage === null
            ? `${CHATS_HINT_ID} ${CHATS_HELP_ID}`
            : `${CHATS_HINT_ID} ${CHATS_HELP_ID} ${CHATS_ERROR_ID}`
        }
      >
        <legend>{t('management.settings.notifications.chatsLegend')}</legend>
        <p id={CHATS_HINT_ID} className="field__hint">
          {t('management.settings.notifications.chatsHint')}
        </p>
        <div className="config-notifications__emails">
          {draft.chats.map((chat, index) => (
            <div className="field" key={notificationsChatId(index)}>
              <label className="field__label" htmlFor={notificationsChatId(index)}>
                {t('management.settings.notifications.chatLabel', { number: index + 1 })}
              </label>
              <input
                id={notificationsChatId(index)}
                name={`telegram_chat_${index + 1}`}
                className="input config-notifications__input"
                type="text"
                dir="ltr"
                autoComplete="off"
                inputMode="text"
                pattern="-?[1-9][0-9]*"
                spellCheck={false}
                maxLength={TELEGRAM_CHAT_MAX_LENGTH}
                value={chat}
                aria-invalid={markedChats.includes(index)}
                {...(chatsMessage !== null && markedChats.includes(index) ? { 'aria-describedby': CHATS_ERROR_ID } : {})}
                disabled={pending}
                onChange={(event) => onChatChange(index, event.target.value)}
              />
            </div>
          ))}
        </div>
        <p id={CHATS_HELP_ID} className="field__hint">
          {t('management.settings.notifications.chatsHelp')}
        </p>
        {chatsMessage === null ? null : (
          <p id={CHATS_ERROR_ID} className="form__error">
            {chatsMessage}
          </p>
        )}
      </fieldset>

      <fieldset
        className="config-label-group"
        aria-describedby={modeMessage === null ? undefined : MODE_ERROR_ID}
      >
        <legend>{t('management.settings.notifications.modeLegend')}</legend>
        <div className="config-notifications__modes">
          {NOTIFY_MODES.map((mode) => (
            <label className="checkbox-field config-notifications__mode" key={mode}>
              <input
                id={notificationsModeId(mode)}
                type="radio"
                name="notify_mode"
                value={mode}
                checked={draft.mode === mode}
                disabled={pending}
                onChange={() => onModeChange(mode)}
              />
              <span>{t(MODE_TEXT_KEYS[mode])}</span>
            </label>
          ))}
        </div>
        {modeMessage === null ? null : (
          <p id={MODE_ERROR_ID} className="form__error">
            {modeMessage}
          </p>
        )}
      </fieldset>

      <p id={HELP_ID} className="field__hint">
        {t('management.settings.notifications.help')}
      </p>

      {formMessage === null ? null : (
        <p id={NOTIFICATIONS_FORM_ERROR_ID} className="feedback feedback--error" role="alert">
          {formMessage}
        </p>
      )}
      <div className="form__actions">
        <button type="submit" className="button button--primary" aria-describedby={HELP_ID} disabled={pending}>
          {pending ? t('management.common.saving') : t('management.common.save')}
        </button>
      </div>
    </form>
  );
}

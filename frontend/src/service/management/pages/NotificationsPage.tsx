// The Notifications screen of the Management_Interface (task 30.28; R32.1 to R32.3, R23.12). Config staff only:
// `RequireConfigStaff` in the route tree keeps a technician from ever mounting it.
//
// Up to three recipient addresses and the mode of the e-mail sent when a resident opens a ticket. Save sends both
// together, one request per press; the answer is what the server stored (trimmed, lower-cased, without
// duplicates) and the form shows it. The query is not cached after the page closes and is not refetched on focus,
// so the form always starts from the values the server holds. A refused save keeps the inputs as the user left
// them, marks the failing part and moves focus to it.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { isStaffApiError } from '../../api/staff';
import { getNotificationSettings, staffListKeys, updateNotificationSettings } from '../../api/staffLists';
import type { NotificationSettings } from '../../api/staffListsTypes';
import { SERVICE_NAMESPACE } from '../namespace';
import {
  NO_NOTIFICATIONS_ERRORS,
  draftFromSettings,
  draftWithEmail,
  draftWithMode,
  notificationsBody,
  notificationsFormErrors,
  withoutNotificationsError,
  type NotificationsDraft,
  type NotificationsFormErrors,
} from '../notificationsModel';
import { NotificationsFormView, notificationsFocusId } from '../notificationsView';
import '../config.css';

interface NotificationsEditorProps {
  readonly initial: NotificationSettings;
}

function NotificationsEditor({ initial }: NotificationsEditorProps) {
  const { t } = useTranslation(SERVICE_NAMESPACE);
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<NotificationsDraft>(() => draftFromSettings(initial));
  const [errors, setErrors] = useState<NotificationsFormErrors>(NO_NOTIFICATIONS_ERRORS);
  const [notice, setNotice] = useState<string | null>(null);
  const [focusRequest, setFocusRequest] = useState<{ readonly id: string | null }>({ id: null });

  const mutation = useMutation({
    mutationFn: (body: NotificationSettings) => updateNotificationSettings(body),
    onSuccess: (saved) => {
      queryClient.setQueryData(staffListKeys.notifications, saved);
      setDraft(draftFromSettings(saved));
      setErrors(NO_NOTIFICATIONS_ERRORS);
      setFocusRequest({ id: null });
      setNotice('management.settings.notifications.saved');
    },
    onError: (caught) => {
      setNotice(null);
      const refused = isStaffApiError(caught)
        ? notificationsFormErrors(caught.code, caught.fields)
        : notificationsFormErrors('generic');
      setErrors(refused);
      setFocusRequest({ id: notificationsFocusId(draft, refused) });
    },
  });

  // Focus moves to the first failing part after every refusal (R23.12). The request is cleared on every Save, so
  // typing in the failing input does not pull focus back. The inputs are disabled while the request is pending, so focus waits until they are enabled again.
  const pending = mutation.isPending;
  useEffect(() => {
    if (!pending && focusRequest.id !== null) document.getElementById(focusRequest.id)?.focus();
  }, [focusRequest, pending]);

  const onSubmit = (event: { preventDefault: () => void }): void => {
    event.preventDefault();
    if (mutation.isPending) return;
    setErrors(NO_NOTIFICATIONS_ERRORS);
    setFocusRequest({ id: null });
    setNotice(null);
    mutation.mutate(notificationsBody(draft));
  };

  return (
    <>
      <div role="status" aria-live="polite" className="config-notice">
        {notice === null ? null : <p className="feedback feedback--success">{t(notice)}</p>}
      </div>
      <NotificationsFormView
        draft={draft}
        errors={errors}
        pending={mutation.isPending}
        onEmailChange={(index, value) => {
          setDraft((previous) => draftWithEmail(previous, index, value));
          setErrors((previous) => withoutNotificationsError(previous, 'notify_emails'));
          setNotice(null);
        }}
        onModeChange={(mode) => {
          setDraft((previous) => draftWithMode(previous, mode));
          setErrors((previous) => withoutNotificationsError(previous, 'notify_mode'));
          setNotice(null);
        }}
        onSubmit={onSubmit}
      />
    </>
  );
}

export function NotificationsPage() {
  const { t } = useTranslation(SERVICE_NAMESPACE);
  const query = useQuery({
    queryKey: staffListKeys.notifications,
    queryFn: ({ signal }) => getNotificationSettings(signal),
    gcTime: 0,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  });

  return (
    <section className="page-body">
      <h1>{t('management.settings.notifications.title')}</h1>
      <p className="subtitle">{t('management.settings.notifications.subtitle')}</p>

      {query.isError ? (
        <div className="feedback feedback--error config-load-error" role="alert">
          <p>{t('management.settings.notifications.loadError')}</p>
          <button type="button" className="button button--small" onClick={() => void query.refetch()}>
            {t('management.common.retry')}
          </button>
        </div>
      ) : null}

      {query.data === undefined && !query.isError ? (
        <p className="state" aria-busy="true">
          {t('management.common.loading')}
        </p>
      ) : null}

      {query.data === undefined ? null : <NotificationsEditor initial={query.data} />}
    </section>
  );
}

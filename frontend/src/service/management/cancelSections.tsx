/**
 * The cancel dialog of the management ticket detail page (task 30.24; R13.11 to R13.15, R23.12). The view takes
 * everything as props and fetches nothing, so a markup test can render every state; `CancelTicketDialog` holds the
 * typed reason, the pending flag and the last failure, and `TicketDetailPage` owns the request and the cache.
 *
 * The dialog is `ConfigDialog` (role dialog, aria-modal, labelled, focus trap, Escape unless pending). The reason
 * field has a visible label tied to it with `htmlFor`, is required, and a failure is tied to it with
 * `aria-describedby`. Focus starts in the reason field. Back and Escape send nothing. While the request is
 * pending both buttons are disabled, so one press of Confirm sends one request.
 */
import { useEffect, useId, useRef, useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { ConfigDialog } from './configDialog';
import {
  CANCEL_REASON_MAX,
  cancelFailureOf,
  localFailure,
  reasonErrorKey,
  reasonLength,
  validateReason,
  type CancelFailure,
} from './cancelModel';
import { SERVICE_NAMESPACE } from './namespace';
import { errorKeyOf, ltrIsolate } from './ticketDetailModel';
import './ticketDetail.css';

export interface CancelDialogIds {
  readonly title: string;
  readonly reason: string;
  readonly hint: string;
  readonly error: string;
  readonly alert: string;
}

/** The ids of the elements of one dialog, from a unique prefix. */
export function cancelDialogIds(idPrefix: string): CancelDialogIds {
  return {
    title: `${idPrefix}-title`,
    reason: `${idPrefix}-reason`,
    hint: `${idPrefix}-hint`,
    error: `${idPrefix}-reason-error`,
    alert: `${idPrefix}-alert`,
  };
}

export interface CancelDialogViewProps {
  /** Distinguishes the ids of this dialog on the page. */
  idPrefix: string;
  ticketNumber: number;
  reason: string;
  failure: CancelFailure | null;
  pending: boolean;
  onReason: (value: string) => void;
  onConfirm: () => void;
  onBack: () => void;
}

/** The dialog with its state in props. Presentational: no request, no cache. */
export function CancelDialogView({
  idPrefix,
  ticketNumber,
  reason,
  failure,
  pending,
  onReason,
  onConfirm,
  onBack,
}: CancelDialogViewProps) {
  const { t } = useTranslation(SERVICE_NAMESPACE);
  const ids = cancelDialogIds(idPrefix);
  const reasonCode = failure?.reason ?? null;
  const describedBy = reasonCode === null ? ids.hint : `${ids.hint} ${ids.error}`;
  const submit = (event: FormEvent): void => {
    event.preventDefault();
    onConfirm();
  };
  return (
    <ConfigDialog
      titleId={ids.title}
      title={t('management.ticket.cancel.title')}
      initialFocusId={ids.reason}
      busy={pending}
      onClose={onBack}
    >
      <form className="form" onSubmit={submit} noValidate aria-labelledby={ids.title}>
        <p>{t('management.ticket.cancel.message', { number: ltrIsolate(String(ticketNumber)) })}</p>
        {failure !== null && failure.code !== null && (
          <div id={ids.alert} className="feedback feedback--error" role="alert" tabIndex={-1}>
            <p>{t('management.ticket.cancel.failed')}</p>
            <p>{t(errorKeyOf(failure.code))}</p>
          </div>
        )}
        <div className="field">
          <label className="field__label" htmlFor={ids.reason}>
            {t('management.ticket.cancel.reasonLabel')} {t('a11y.required')}
          </label>
          <textarea
            id={ids.reason}
            className="input ticket-detail-textarea"
            rows={5}
            maxLength={CANCEL_REASON_MAX}
            value={reason}
            required
            aria-required="true"
            aria-invalid={reasonCode !== null}
            aria-describedby={describedBy}
            disabled={pending}
            dir="auto"
            onChange={(event) => onReason(event.target.value)}
          />
          <span id={ids.hint} className="subtitle">
            {t('management.ticket.cancel.reasonHint', { max: CANCEL_REASON_MAX })}{' '}
            <bdi dir="ltr">{t('management.ticket.cancel.counter', { count: reasonLength(reason), max: CANCEL_REASON_MAX })}</bdi>
          </span>
          {reasonCode !== null && (
            <p id={ids.error} className="form__error">
              {t(reasonErrorKey(reasonCode))}
            </p>
          )}
        </div>
        <div className="form__actions">
          <button type="submit" className="button button--danger" disabled={pending}>
            {pending ? t('management.ticket.cancel.pending') : t('management.ticket.cancel.confirm')}
          </button>
          <button type="button" className="button" disabled={pending} onClick={onBack}>
            {t('management.ticket.cancel.back')}
          </button>
        </div>
      </form>
    </ConfigDialog>
  );
}

export interface CancelTicketDialogProps {
  ticketNumber: number;
  /**
   * Sends the cancellation with the reason. Resolves to null on success (the page then closes the dialog) or
   * to the failure to show. A failure that says the ticket changed meanwhile is handled by the page, which
   * closes the dialog.
   */
  onSubmit: (reason: string) => Promise<CancelFailure | null>;
  onBack: () => void;
}

/** Holds the typed reason, the pending flag and the last failure of one dialog. */
export function CancelTicketDialog({ ticketNumber, onSubmit, onBack }: CancelTicketDialogProps) {
  const idPrefix = useId();
  const [reason, setReason] = useState('');
  const [failure, setFailure] = useState<CancelFailure | null>(null);
  const [pending, setPending] = useState(false);
  const inFlight = useRef(false);
  const focusAfterFailure = useRef(false);

  // After a failure, focus the reason field when it failed, or the message when something else did (R23.12).
  useEffect(() => {
    if (failure === null || !focusAfterFailure.current) return;
    focusAfterFailure.current = false;
    const ids = cancelDialogIds(idPrefix);
    document.getElementById(failure.reason !== null ? ids.reason : ids.alert)?.focus();
  }, [failure, idPrefix]);

  const confirm = async (): Promise<void> => {
    // One press of Confirm sends one request, also when a second press lands before the re-render.
    if (inFlight.current) return;
    const code = validateReason(reason);
    if (code !== null) {
      focusAfterFailure.current = true;
      setFailure(localFailure(code));
      return;
    }
    inFlight.current = true;
    setPending(true);
    setFailure(null);
    try {
      const result = await onSubmit(reason);
      if (result !== null) {
        focusAfterFailure.current = true;
        setFailure(result);
        setPending(false);
      }
    } catch (error) {
      // `onSubmit` reports its failures as values. This only guards a bug there: the dialog never stays disabled.
      focusAfterFailure.current = true;
      setFailure(cancelFailureOf(error));
      setPending(false);
    } finally {
      inFlight.current = false;
    }
  };

  return (
    <CancelDialogView
      idPrefix={idPrefix}
      ticketNumber={ticketNumber}
      reason={reason}
      failure={failure}
      pending={pending}
      onReason={setReason}
      onConfirm={() => {
        void confirm();
      }}
      onBack={() => {
        if (!inFlight.current) onBack();
      }}
    />
  );
}

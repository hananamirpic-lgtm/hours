// The markup of the browser alerts control in the management top bar (task 30.34; R32.16 to R32.21). Props in,
// markup out: `PushToggle` owns the browser and the network. The actionable states (off, on) are a button with
// `aria-pressed`; the others are a short status line, and "not configured" is a disabled button that says why.
import { useTranslation } from 'react-i18next';
import { isPushActionable, type PushState } from './pushModel';
import { SERVICE_NAMESPACE } from './namespace';
import './push.css';

export const PUSH_STATUS_ID = 'management-push-status';
export const PUSH_ERROR_ID = 'management-push-error';

export interface PushToggleViewProps {
  /** Null while the state is being read (nothing is shown yet). */
  state: PushState | null;
  /** A change is in progress: the button is disabled. */
  busy: boolean;
  /** The translated text of the last failure, or null. */
  error: string | null;
  onToggle: () => void;
}

const STATUS_KEYS: Record<Exclude<PushState, 'on' | 'off'>, string> = {
  unsupported: 'management.push.unsupported',
  'needs-install': 'management.push.needsInstall',
  'not-configured': 'management.push.notConfigured',
  denied: 'management.push.denied',
};

export function PushToggleView({ state, busy, error, onToggle }: PushToggleViewProps) {
  const { t } = useTranslation(SERVICE_NAMESPACE);
  if (state === null) return null;
  const actionable = isPushActionable(state);
  const on = state === 'on';
  const statusKey = actionable ? null : STATUS_KEYS[state as Exclude<PushState, 'on' | 'off'>];
  const describedBy = [statusKey ? PUSH_STATUS_ID : null, error ? PUSH_ERROR_ID : null].filter(Boolean).join(' ');
  const label = actionable
    ? on
      ? t('management.push.on')
      : t('management.push.off')
    : t('management.push.label');
  return (
    <div className="shell__push">
      {actionable || state === 'not-configured' ? (
        <button
          type="button"
          className="button"
          aria-pressed={actionable ? on : undefined}
          aria-describedby={describedBy || undefined}
          disabled={busy || !actionable}
          onClick={onToggle}
        >
          {label}
        </button>
      ) : (
        <span className="subtitle">{t('management.push.label')}</span>
      )}
      {statusKey ? (
        <p id={PUSH_STATUS_ID} className="subtitle">
          {t(statusKey)}
        </p>
      ) : null}
      {error ? (
        <p id={PUSH_ERROR_ID} className="form__error" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}

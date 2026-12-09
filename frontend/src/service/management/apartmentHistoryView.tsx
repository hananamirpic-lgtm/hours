/**
 * The markup of the apartment issue history (task 30.39, R33): the table shared by the Reports search and the
 * ticket's Issue history dialog, the search section, and the dialog. Props in, markup out: no query, no timers,
 * so a static render can test every state. The pages own the data and the handlers.
 *
 * The table shows no resident data (the server sends none). The urgent marker is text, never colour alone.
 */
import { useId } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import type { FormLocality } from '../api/staffFormConfig';
import type { ApartmentHistoryPage, ApartmentHistoryRow } from '../api/staffApartmentHistory';
import {
  APARTMENT_SEARCH_MAX,
  apartmentSearchErrorKey,
  historyPartsText,
  historySettlementText,
  isApartmentFieldError,
  issueHistoryErrorKey,
  type ApartmentSearchDraft,
} from './apartmentHistoryModel';
import { ConfigDialog } from './configDialog';
import { SERVICE_NAMESPACE } from './namespace';
import { categoryName, formatJerusalemMinute, pageInfo, statusBadgeClass, statusTextKey, ticketDetailPath, type ListLanguage } from './ticketListModel';
import './reports.css';

/** A calendar date `YYYY-MM-DD` as it is; a full instant (should the server ever send one) as Jerusalem time. */
export function historyDateText(value: string): string {
  return /^\d{4}-\d{2}-\d{2}$/.test(value) ? value : formatJerusalemMinute(value);
}

export interface ApartmentHistoryTableProps {
  readonly rows: readonly ApartmentHistoryRow[];
  readonly language: ListLanguage;
  /** The accessible name of the table. */
  readonly caption: string;
  /** Called when a ticket link is followed (the dialog closes itself then). */
  readonly onNavigate?: () => void;
}

export function ApartmentHistoryTable({ rows, language, caption, onNavigate }: ApartmentHistoryTableProps) {
  const { t } = useTranslation(SERVICE_NAMESPACE);
  return (
    <div className="table-wrap">
      <table className="table">
        <caption className="reports__sr-only">{caption}</caption>
        <thead>
          <tr>
            <th scope="col">{t('management.tickets.columns.number')}</th>
            <th scope="col">{t('management.tickets.columns.created')}</th>
            <th scope="col">{t('management.tickets.columns.category')}</th>
            <th scope="col">{t('management.tickets.columns.status')}</th>
            <th scope="col">{t('management.tickets.columns.sos')}</th>
            <th scope="col">{t('management.reports.columns.parts')}</th>
            <th scope="col">{t('management.tickets.columns.city')}</th>
            <th scope="col">{t('management.tickets.columns.apartment')}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.ticket_number}>
              <th scope="row">
                <Link
                  className="reports__link"
                  to={ticketDetailPath(row.ticket_number)}
                  aria-label={t('management.tickets.openTicket', { number: row.ticket_number })}
                  {...(onNavigate === undefined ? {} : { onClick: onNavigate })}
                >
                  <bdi dir="ltr">{row.ticket_number}</bdi>
                </Link>
              </th>
              <td>
                <bdi dir="ltr">{historyDateText(row.created_date)}</bdi>
              </td>
              <td>
                <bdi>{categoryName(row.category, language)}</bdi>
              </td>
              <td>
                <span className={statusBadgeClass(row.status)}>{t(statusTextKey(row.status))}</span>
              </td>
              <td>{row.urgent ? <span>{t('management.tickets.sos')}</span> : null}</td>
              <td>
                <bdi>{historyPartsText(row, language)}</bdi>
              </td>
              <td>
                <bdi>{historySettlementText(row, language)}</bdi>
              </td>
              <td>
                <bdi>{row.apartment}</bdi>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// --- the Reports section ---------------------------------------------------------------------------

export interface ApartmentSearchViewProps {
  readonly language: ListLanguage;
  /** The active settlements. While there are some, the settlement is a select; else a text input. */
  readonly settlements: readonly FormLocality[];
  readonly draft: ApartmentSearchDraft;
  readonly onDraftChange: (next: ApartmentSearchDraft) => void;
  readonly onSubmit: () => void;
  /** True once a search was sent (the empty-result message and the table only show after one). */
  readonly searched: boolean;
  /** The page to show, or null while loading, after a failure and before the first search. */
  readonly result: ApartmentHistoryPage | null;
  readonly busy: boolean;
  readonly errorCode: string | null;
  readonly onRetry: () => void;
  readonly onPageChange: (page: number) => void;
}

export function ApartmentSearchView(props: ApartmentSearchViewProps) {
  const { t } = useTranslation(SERVICE_NAMESPACE);
  const { language, settlements, draft, onDraftChange, onSubmit, searched, result, busy, errorCode, onRetry, onPageChange } = props;
  const uid = useId();
  const id = (name: string): string => `${uid}-${name}`;
  const fieldError = errorCode !== null && isApartmentFieldError(errorCode);
  const errorId = id('error');
  const describedBy = fieldError ? errorId : undefined;
  const set = (patch: Partial<ApartmentSearchDraft>): void => onDraftChange({ ...draft, ...patch });
  const info = result === null ? null : pageInfo(result.page, result.total);

  return (
    <section className="page-body reports" aria-labelledby={id('title')}>
      <header className="page-header">
        <div>
          <h1 id={id('title')}>{t('management.reports.apartment.title')}</h1>
          <p className="subtitle">{t('management.reports.apartment.subtitle')}</p>
        </div>
      </header>

      <form
        className="reports__filters"
        role="search"
        aria-label={t('management.reports.apartment.formLabel')}
        onSubmit={(event) => {
          event.preventDefault();
          onSubmit();
        }}
      >
        <div className="reports__grid">
          {settlements.length > 0 ? (
            <div className="field">
              <label className="field__label" htmlFor={id('settlement')}>
                {t('management.reports.apartment.settlement')}
              </label>
              <select
                id={id('settlement')}
                className="select"
                value={draft.localityId}
                aria-invalid={fieldError ? true : undefined}
                aria-describedby={describedBy}
                onChange={(event) => set({ localityId: event.target.value })}
              >
                <option value="">{t('management.reports.apartment.settlementChoose')}</option>
                {settlements.map((settlement) => (
                  <option key={settlement.id} value={settlement.id}>
                    {categoryName(settlement, language)}
                  </option>
                ))}
              </select>
            </div>
          ) : (
            <div className="field">
              <label className="field__label" htmlFor={id('city')}>
                {t('management.reports.apartment.city')}
              </label>
              <input
                id={id('city')}
                className="input"
                type="text"
                dir="auto"
                autoComplete="off"
                value={draft.city}
                aria-invalid={fieldError ? true : undefined}
                aria-describedby={describedBy}
                onChange={(event) => set({ city: event.target.value })}
              />
            </div>
          )}
          <div className="field">
            <label className="field__label" htmlFor={id('apartment')}>
              {t('management.reports.apartment.apartment')}
            </label>
            <input
              id={id('apartment')}
              className="input"
              type="text"
              dir="auto"
              autoComplete="off"
              maxLength={APARTMENT_SEARCH_MAX}
              value={draft.apartment}
              aria-invalid={fieldError ? true : undefined}
              aria-describedby={describedBy}
              onChange={(event) => set({ apartment: event.target.value })}
            />
          </div>
        </div>
        {fieldError && errorCode !== null && (
          <p id={errorId} className="form__error" role="alert">
            {t(apartmentSearchErrorKey(errorCode))}
          </p>
        )}
        <div className="reports__buttons">
          <button type="submit" className="button button--primary">
            {t('management.reports.apartment.search')}
          </button>
        </div>
      </form>

      {errorCode !== null && !fieldError && (
        <div className="feedback feedback--error reports__alert" role="alert">
          <p>{t(apartmentSearchErrorKey(errorCode))}</p>
          <button type="button" className="button" onClick={onRetry}>
            {t('management.common.retry')}
          </button>
        </div>
      )}

      {searched && busy && result === null && errorCode === null && <p role="status">{t('management.common.loading')}</p>}

      {result !== null && (
        <div className="reports__results" aria-busy={busy}>
          {result.items.length === 0 ? (
            <p className="table__empty">{t('management.reports.apartment.empty')}</p>
          ) : (
            <ApartmentHistoryTable
              rows={result.items}
              language={language}
              caption={t('management.reports.apartment.title')}
            />
          )}
          {info !== null && result.total > 0 && (
            <nav className="pagination" aria-label={t('management.common.paginationLabel')}>
              <span className="pagination__info">
                {t('management.common.range', {
                  first: info.first,
                  last: Math.min(info.last, info.first + result.items.length - 1),
                  total: result.total,
                })}
              </span>
              <button type="button" className="button" disabled={!info.hasPrevious} onClick={() => onPageChange(result.page - 1)}>
                {t('management.common.previous')}
              </button>
              <button type="button" className="button" disabled={!info.hasNext} onClick={() => onPageChange(result.page + 1)}>
                {t('management.common.next')}
              </button>
            </nav>
          )}
        </div>
      )}
    </section>
  );
}

// --- the ticket's Issue history dialog -------------------------------------------------------------

export type IssueHistoryState =
  | { readonly kind: 'loading' }
  | { readonly kind: 'error'; readonly code: string }
  | { readonly kind: 'ready'; readonly rows: readonly ApartmentHistoryRow[] };

export interface IssueHistoryDialogViewProps {
  readonly idPrefix: string;
  readonly language: ListLanguage;
  readonly state: IssueHistoryState;
  readonly onRetry: () => void;
  readonly onClose: () => void;
}

export function issueHistoryIds(idPrefix: string): { title: string; close: string } {
  return { title: `${idPrefix}-title`, close: `${idPrefix}-close` };
}

export function IssueHistoryDialogView({ idPrefix, language, state, onRetry, onClose }: IssueHistoryDialogViewProps) {
  const { t } = useTranslation(SERVICE_NAMESPACE);
  const ids = issueHistoryIds(idPrefix);
  return (
    <ConfigDialog titleId={ids.title} title={t('management.ticket.issueHistory.title')} initialFocusId={ids.close} busy={false} onClose={onClose}>
      <div className="issue-history">
        <p className="subtitle">{t('management.ticket.issueHistory.intro')}</p>
        {state.kind === 'loading' && <p role="status">{t('management.common.loading')}</p>}
        {state.kind === 'error' && (
          <div className="feedback feedback--error" role="alert">
            <p>{t(issueHistoryErrorKey(state.code))}</p>
            <button type="button" className="button" onClick={onRetry}>
              {t('management.common.retry')}
            </button>
          </div>
        )}
        {state.kind === 'ready' &&
          (state.rows.length === 0 ? (
            <p className="table__empty">{t('management.ticket.issueHistory.empty')}</p>
          ) : (
            <ApartmentHistoryTable
              rows={state.rows}
              language={language}
              caption={t('management.ticket.issueHistory.title')}
              onNavigate={onClose}
            />
          ))}
        <div className="form__actions">
          <button id={ids.close} type="button" className="button" onClick={onClose}>
            {t('management.ticket.issueHistory.close')}
          </button>
        </div>
      </div>
    </ConfigDialog>
  );
}

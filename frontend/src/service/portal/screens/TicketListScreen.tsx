// The customer's ticket list (task 23.2; R12.1, R12.5-R12.10, R23.5, R23.14, R23.15) with the search and
// status filters of task 30.23 (R12.12): the filters live in the URL search params next to `page`.
//
//   TicketListScreen  container: page from the URL, the query, polling, announcements, redirects.
//   TicketListView    presentational: props in, markup out. No query, no router state, no timers.
//
// The 30-second reload only updates query data. Row keys are ticket numbers, no element changes key
// between loads, the loading text shows only while nothing has been loaded, and nothing here calls
// `focus()` or `scrollTo()` after a reload, so keyboard focus, scroll and typed values stay put (R23.15).
// Focus moves only when the customer changes page: to the heading, so a screen reader starts at the top.
// A search or Clear goes back to page 1 and does not move focus; the result count is announced politely.
import { useQuery } from '@tanstack/react-query';
import { useEffect, useId, useMemo, useRef, useState, type Ref } from 'react';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { listTickets, ticketKeys } from '../../api/tickets';
import { useAnnouncer } from '../Announcer';
import { errorTextKey } from '../formErrors';
import { PageHeading } from '../PageHeading';
import { useFormConfig } from '../PortalBranding';
import { directionOf, getLanguage, usePortalTranslation } from '../portalI18n';
import { TicketFilterForm } from './TicketFilterForm';
import {
  APARTMENT_LABEL_KEY,
  EMPTY_FILTERS,
  TICKET_LIST_QUERY_OPTIONS,
  announcementTexts,
  apartmentText,
  categoryName,
  categoryOptions,
  filterErrorCode,
  filterQuery,
  filtersFromParams,
  formatCreatedDate,
  hasActiveFilters,
  initialSearchOpen,
  listQuery,
  listViewState,
  pageSearch,
  pastTheEndPage,
  paginationState,
  parsePageParam,
  pollAnnouncements,
  pollInterval,
  resultAnnouncement,
  sameFilters,
  scheduleAnnouncements,
  searchToggleState,
  shouldFallBackToFirstPage,
  statusTextKey,
  ticketPath,
  trimFilters,
  urgentMarkerKey,
  type CategoryOption,
  type FilterErrorCode,
  type ListViewState,
  type PaginationState,
  type StatusSnapshot,
  type TicketFilters,
} from './ticketListModel';
import './ticketList.css';

// --- presentational --------------------------------------------------------------------------------

export interface TicketListViewProps {
  readonly state: ListViewState;
  readonly pagination: PaginationState;
  /** The page now shown after the address named a page that is not available; null when there was no fallback. */
  readonly fallbackPage: number | null;
  /** The filters the list is showing (from the address). Page links keep them. */
  readonly filters: TicketFilters;
  /** The values in the filter controls, not applied until Search. */
  readonly draft: TicketFilters;
  readonly onDraftChange: (next: TicketFilters) => void;
  readonly onSearch: () => void;
  readonly onClear: () => void;
  /** The categories of the form configuration, named in the current language; empty until loaded. */
  readonly categories: readonly CategoryOption[];
  /** Whether the search section is open (closed by default; open when the address carries filters). */
  readonly searchOpen: boolean;
  readonly onToggleSearch: () => void;
  /** Receives the first filter field, which takes focus when the customer opens the section. */
  readonly firstFieldRef?: Ref<HTMLInputElement>;
  /** The code of the filter the server rejected (422), or null. */
  readonly filterError: FilterErrorCode | null;
  readonly onRetry: () => void;
  readonly onRefresh: () => void;
  /** Receives the `<h1>`, which takes focus when the customer changes page. */
  readonly headingRef: Ref<HTMLHeadingElement> | null;
}

/** The urgent marker: an icon that assistive technology skips, and the text. */
function UrgentMarker({ text }: { text: string }) {
  return (
    <span className="portal-urgent">
      <svg className="portal-urgent-icon" viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" focusable="false">
        <path d="M12 2 1 21h22L12 2Zm1 14h-2v-5h2v5Zm0 3h-2v-2h2v2Z" fill="currentColor" />
      </svg>
      <span>{text}</span>
    </span>
  );
}

export function TicketListView({
  state,
  pagination,
  fallbackPage,
  filters,
  draft,
  onDraftChange,
  onSearch,
  onClear,
  categories,
  searchOpen,
  onToggleSearch,
  firstFieldRef,
  filterError,
  onRetry,
  onRefresh,
  headingRef,
}: TicketListViewProps) {
  const { t, i18n } = usePortalTranslation();
  const language = getLanguage(i18n);
  const filtered = hasActiveFilters(filters);
  const searchId = `${useId()}-search`;
  const toggle = searchToggleState(searchOpen, filters);

  return (
    <section className="portal-ticket-list" dir={directionOf(language)} lang={language}>
      <PageHeading pageKey="list" headingRef={headingRef}>
        {t('portal.list.title')}
      </PageHeading>

      <div className="portal-list-actions">
        <Link to="/new" className="portal-button">
          {t('portal.list.newTicket')}
        </Link>
        <button type="button" className="portal-button portal-button--quiet" onClick={onRefresh}>
          {t('portal.list.refresh')}
        </button>
        <button
          type="button"
          className="portal-button portal-button--quiet"
          aria-expanded={toggle.expanded}
          aria-controls={searchId}
          onClick={onToggleSearch}
        >
          {toggle.showMarker ? t('portal.list.filters.toggleActive') : t('portal.list.filters.toggle')}
        </button>
      </div>

      <div id={searchId}>
        {searchOpen && (
          <TicketFilterForm
            draft={draft}
            onDraftChange={onDraftChange}
            onSubmit={onSearch}
            onClear={onClear}
            categories={categories}
            errorCode={filterError}
            firstFieldRef={firstFieldRef}
          />
        )}
      </div>

      {fallbackPage !== null && (
        <p className="portal-notice" role="status">
          {t('portal.list.pageFallback', { page: fallbackPage })}
        </p>
      )}

      {state.showError && (
        <div className="portal-notice portal-notice--error portal-list-error">
          <p>{t('portal.list.loadError')}</p>
          <button type="button" onClick={onRetry}>
            {t('portal.list.retry')}
          </button>
        </div>
      )}

      {state.content === 'loading' && <p>{t('portal.loading')}</p>}

      {state.content === 'empty' && filtered && (
        <div className="portal-list-empty">
          <p>{t('portal.list.filters.noMatches')}</p>
        </div>
      )}

      {state.content === 'empty' && !filtered && (
        <div className="portal-list-empty">
          <p>{t('portal.list.empty')}</p>
          <Link to="/new" className="portal-button">
            {t('portal.list.emptyAction')}
          </Link>
        </div>
      )}

      {state.content === 'rows' && (
        <table className="portal-ticket-table" role="table">
          <caption className="portal-visually-hidden">{t('portal.list.tableLabel')}</caption>
          <thead role="rowgroup">
            <tr role="row">
              <th scope="col" role="columnheader">
                {t('portal.list.number')}
              </th>
              <th scope="col" role="columnheader">
                {t('portal.list.category')}
              </th>
              <th scope="col" role="columnheader">
                {t('portal.list.created')}
              </th>
              <th scope="col" role="columnheader">
                {t(APARTMENT_LABEL_KEY)}
              </th>
              <th scope="col" role="columnheader">
                {t('portal.list.status')}
              </th>
            </tr>
          </thead>
          <tbody role="rowgroup">
            {state.rows.map((row) => {
              const urgentKey = urgentMarkerKey(row);
              return (
                <tr key={row.ticket_number} role="row">
                  <th scope="row" role="rowheader" data-label={t('portal.list.number')}>
                    <Link
                      to={ticketPath(row.ticket_number)}
                      className="portal-ticket-link"
                      aria-label={t('portal.list.open', { number: row.ticket_number })}
                    >
                      <bdi dir="ltr">{row.ticket_number}</bdi>
                    </Link>
                  </th>
                  <td role="cell" data-label={t('portal.list.category')}>
                    {categoryName(row.category, language)}
                  </td>
                  <td role="cell" data-label={t('portal.list.created')}>
                    <bdi dir="ltr">{formatCreatedDate(row.created_date)}</bdi>
                  </td>
                  <td role="cell" data-label={t(APARTMENT_LABEL_KEY)}>
                    <bdi>{apartmentText(row)}</bdi>
                  </td>
                  <td role="cell" data-label={t('portal.list.status')}>
                    <span className={`portal-status portal-status--${row.status}`}>{t(statusTextKey(row.status))}</span>
                    {urgentKey !== null && <UrgentMarker text={t(urgentKey)} />}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}

      {pagination.showControls && (
        <nav className="portal-pagination" aria-label={t('portal.list.pagination.label')}>
          {pagination.previousPage !== null && (
            <Link
              to={{ search: pageSearch(pagination.previousPage, filters) }}
              className="portal-button portal-button--quiet"
              rel="prev"
            >
              {t('portal.list.pagination.previous')}
            </Link>
          )}
          <p className="portal-pagination-position">
            {t('portal.list.pagination.page', { page: pagination.page, pages: pagination.pages })}
          </p>
          {pagination.nextPage !== null && (
            <Link
              to={{ search: pageSearch(pagination.nextPage, filters) }}
              className="portal-button portal-button--quiet"
              rel="next"
            >
              {t('portal.list.pagination.next')}
            </Link>
          )}
        </nav>
      )}
    </section>
  );
}

// --- container -------------------------------------------------------------------------------------

export function TicketListScreen() {
  const { t, i18n } = usePortalTranslation();
  const language = getLanguage(i18n);
  const { announce, alert } = useAnnouncer();
  const navigate = useNavigate();
  const location = useLocation();
  const [searchParams] = useSearchParams();
  const parsed = parsePageParam(searchParams.get('page'));
  const page = parsed.page;

  // The filters live in the address, so back, forward and a reload keep them (R12.12).
  const filters = useMemo(() => filtersFromParams(searchParams), [searchParams]);
  const requestFilters = filterQuery(filters);
  const filtersKey = JSON.stringify(requestFilters);

  // The controls hold what the customer typed; the address changes only on Search and Clear. When the
  // address changes its filters (back, forward, Clear), the controls show them again.
  const [draft, setDraft] = useState<TicketFilters>(filters);
  const shownFilters = useRef(filtersKey);
  useEffect(() => {
    if (shownFilters.current !== filtersKey) {
      shownFilters.current = filtersKey;
      setDraft(filters);
    }
  }, [filtersKey, filters]);

  // The search section: closed on load unless the address already carries a filter. Search and Clear leave it
  // as it is; closing it keeps the filters. Focus moves to the first field only when the customer opens it.
  const [searchOpen, setSearchOpen] = useState(() => initialSearchOpen(filters));
  const firstFieldRef = useRef<HTMLInputElement>(null);
  const focusFirstField = useRef(false);
  useEffect(() => {
    if (searchOpen && focusFirstField.current) {
      focusFirstField.current = false;
      firstFieldRef.current?.focus();
    }
  }, [searchOpen]);
  const onToggleSearch = (): void => {
    focusFirstField.current = !searchOpen;
    setSearchOpen(!searchOpen);
  };

  const formConfig = useFormConfig();
  const configCategories = formConfig.data?.categories;
  const categories = useMemo(
    () => categoryOptions(configCategories ?? [], language),
    [configCategories, language],
  );

  // A completed load (success or failure) restarts the 30-second timer, so the next reload comes 30
  // seconds after the previous load ended, also after a manual refresh (R12.5, R12.10).
  const [completedLoads, setCompletedLoads] = useState(0);

  const query = useQuery({
    queryKey: ticketKeys.list(page, requestFilters),
    queryFn: ({ signal }) => listTickets(listQuery(page, filters), signal),
    ...TICKET_LIST_QUERY_OPTIONS,
    // A rejected filter would be rejected again: no reload until the filters change.
    refetchInterval: (current) =>
      filterErrorCode(current.state.error) === null ? pollInterval(completedLoads) : false,
  });
  const { data, isError, isFetching, isPlaceholderData, error, dataUpdatedAt, errorUpdatedAt } = query;
  const filterError = isError ? filterErrorCode(error) : null;

  useEffect(() => {
    if (dataUpdatedAt > 0 || errorUpdatedAt > 0) setCompletedLoads((count) => count + 1);
  }, [dataUpdatedAt, errorUpdatedAt]);

  // --- a page that is not available: say so and show another page -----------------------------------
  const [fallback, setFallback] = useState<{ shownOn: number } | null>(null);

  useEffect(() => {
    if (!parsed.valid) {
      setFallback({ shownOn: 1 });
      navigate({ search: pageSearch(1, filters) }, { replace: true });
    }
  }, [parsed.valid, filters, navigate]);

  useEffect(() => {
    if (shouldFallBackToFirstPage(error, page)) {
      setFallback({ shownOn: 1 });
      navigate({ search: pageSearch(1, filters) }, { replace: true });
    }
  }, [error, page, filters, navigate]);

  const loadedTotal = !isPlaceholderData && data !== undefined ? data.total : null;
  const lastPage = loadedTotal === null ? null : pastTheEndPage(page, loadedTotal);
  useEffect(() => {
    if (lastPage !== null) {
      setFallback({ shownOn: lastPage });
      navigate({ search: pageSearch(lastPage, filters) }, { replace: true });
    }
  }, [lastPage, filters, navigate]);

  // The notice stays while the page it explains is shown and goes when the customer moves on.
  useEffect(() => {
    setFallback((current) => (current !== null && current.shownOn !== page ? null : current));
  }, [page]);

  // --- focus moves only when the customer changes page ------------------------------------------------
  // A search or Clear also lands on page 1, but the customer asked for it with a control that keeps focus.
  const headingRef = useRef<HTMLHeadingElement>(null);
  const previousView = useRef({ page, filtersKey });
  useEffect(() => {
    const before = previousView.current;
    previousView.current = { page, filtersKey };
    if (before.page !== page && before.filtersKey === filtersKey) headingRef.current?.focus();
  }, [page, filtersKey]);

  // --- search and Clear (R12.12) ----------------------------------------------------------------------
  // Both go to page 1 with the new filters. When the address would not change, the list is loaded again,
  // so the customer still gets the result and the count.
  const pendingCount = useRef(false);
  const apply = (next: TicketFilters): void => {
    const target = pageSearch(1, next);
    pendingCount.current = true;
    if (page === 1 && sameFilters(next, filters)) {
      if (location.search !== target) navigate({ search: target }, { replace: true });
      void query.refetch({ cancelRefetch: false });
    } else {
      navigate({ search: target });
    }
  };

  const onSearch = (): void => {
    const next = trimFilters(draft);
    setDraft(next);
    apply(next);
  };

  const onClear = (): void => {
    setDraft(EMPTY_FILTERS);
    apply(EMPTY_FILTERS);
  };

  // --- announcements ---------------------------------------------------------------------------------
  const snapshot = useRef<StatusSnapshot | null>(null);
  const snapshotFilters = useRef(filtersKey);
  const timers = useRef<ReturnType<typeof setTimeout>[]>([]);
  const latest = useRef({ t, announce, alert });
  useEffect(() => {
    latest.current = { t, announce, alert };
  });

  // The result count of a search, said once when its answer is in (not for the 30-second reloads).
  useEffect(() => {
    if (!pendingCount.current) return;
    if (isError) {
      pendingCount.current = false;
      return;
    }
    if (data === undefined || isPlaceholderData || isFetching) return;
    pendingCount.current = false;
    const result = resultAnnouncement(data.total);
    latest.current.announce(
      result.key === 'portal.list.filters.found'
        ? latest.current.t(result.key, { count: result.count })
        : latest.current.t(result.key),
    );
  }, [data, dataUpdatedAt, isError, isFetching, isPlaceholderData]);

  // Statuses changed by staff (R23.15). A list under other filters starts a new snapshot.
  useEffect(() => {
    if (data === undefined || isPlaceholderData) return;
    if (snapshotFilters.current !== filtersKey) {
      snapshotFilters.current = filtersKey;
      snapshot.current = null;
    }
    const result = pollAnnouncements(snapshot.current, page, data.items);
    snapshot.current = result.snapshot;
    const texts = announcementTexts(result.announcements, (key, values) =>
      values === undefined ? latest.current.t(key) : latest.current.t(key, values),
    );
    for (const item of scheduleAnnouncements(texts)) {
      if (item.delayMs === 0) {
        latest.current.announce(item.text);
      } else {
        timers.current.push(setTimeout(() => latest.current.announce(item.text), item.delayMs));
      }
    }
  }, [data, isPlaceholderData, page, filtersKey]);

  useEffect(
    () => () => {
      for (const timer of timers.current) clearTimeout(timer);
    },
    [],
  );

  // A failed load is announced once when it appears, without moving focus (R23.14). A rejected filter says
  // which filter instead, next to the field and in the live region.
  useEffect(() => {
    if (isError && filterError === null) latest.current.alert(latest.current.t('portal.list.loadError'));
  }, [isError, filterError]);

  useEffect(() => {
    if (filterError !== null) {
      latest.current.alert(`${latest.current.t('a11y.errorPrefix')} ${latest.current.t(errorTextKey(filterError))}`);
    }
  }, [filterError]);

  const state = listViewState({ data, isError, filterError: filterError !== null });
  const pagination = paginationState(page, data?.total ?? 0);

  return (
    <TicketListView
      state={state}
      pagination={pagination}
      fallbackPage={fallback !== null && fallback.shownOn === page ? page : null}
      filters={filters}
      draft={draft}
      onDraftChange={setDraft}
      onSearch={onSearch}
      onClear={onClear}
      categories={categories}
      searchOpen={searchOpen}
      onToggleSearch={onToggleSearch}
      firstFieldRef={firstFieldRef}
      filterError={filterError}
      onRetry={() => {
        void query.refetch({ cancelRefetch: false });
      }}
      onRefresh={() => {
        void query.refetch({ cancelRefetch: false });
      }}
      headingRef={headingRef}
    />
  );
}
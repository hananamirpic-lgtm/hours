/**
 * The "Apartment history" section of the Reports screen (task 30.39, R33). The container: it owns the draft
 * controls and the query; `ApartmentSearchView` draws it.
 *
 *  - The search state (settlement, apartment, page) lives in the address query, so a refresh or a shared link
 *    shows the same result. Nothing is sent until the Search button is pressed (or the address already holds a
 *    complete search): one press, one request.
 *  - An incomplete entry (no settlement, no apartment) sends nothing and shows the `invalid_filter` message
 *    beside the fields, the text the server uses for the same mistake.
 *  - A page past the end goes back to the last page.
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useSearchParams } from 'react-router-dom';
import { isStaffApiError } from '../../api/staff';
import { apartmentHistoryKeys, getApartmentHistory } from '../../api/staffApartmentHistory';
import { useActiveSettlements } from '../../api/staffFormConfig';
import {
  canSearch,
  effectiveDraft,
  searchFromParams,
  searchToParams,
  toHistoryQuery,
  type ApartmentSearchDraft,
} from '../apartmentHistoryModel';
import { ApartmentSearchView } from '../apartmentHistoryView';
import { SERVICE_NAMESPACE } from '../namespace';
import { clampPage, listLanguage } from '../ticketListModel';

export function ApartmentSearchPage() {
  const { i18n } = useTranslation(SERVICE_NAMESPACE);
  const language = listLanguage(i18n.language);
  const [params, setParams] = useSearchParams();
  const { settlements } = useActiveSettlements();
  const settlementList = settlements.length > 0;

  const applied = useMemo(() => searchFromParams(params), [params]);
  const request = useMemo(() => toHistoryQuery(applied), [applied]);
  const [draft, setDraft] = useState<ApartmentSearchDraft>(() => {
    const { localityId, city, apartment } = searchFromParams(params);
    return { localityId, city, apartment };
  });
  const [localError, setLocalError] = useState(false);

  const query = useQuery({
    queryKey: request === null ? ['service-staff', 'apartment-history', 'idle'] : apartmentHistoryKeys.search(request),
    queryFn: ({ signal }) => getApartmentHistory(request!, signal),
    enabled: request !== null,
    placeholderData: keepPreviousData,
    retry: false,
  });

  const result = query.isError || request === null ? null : (query.data ?? null);
  const serverCode = query.isError && !query.isFetching ? (isStaffApiError(query.error) ? query.error.code : 'generic') : null;
  const errorCode = localError ? 'invalid_filter' : serverCode;

  // A page past the end (rows were removed since it was shown): go to the last page.
  useEffect(() => {
    const data = query.data;
    if (data === undefined || query.isPlaceholderData || data.items.length > 0 || data.total === 0) return;
    const target = clampPage(applied.page, data.total);
    if (target !== applied.page) setParams(searchToParams({ ...applied, page: target }));
  }, [query.data, query.isPlaceholderData, applied, setParams]);

  const submit = useCallback(() => {
    const next = effectiveDraft(draft, settlementList);
    if (!canSearch(next)) {
      setLocalError(true);
      return;
    }
    setLocalError(false);
    const nextParams = searchToParams({ ...next, page: 1 });
    if (nextParams.toString() === searchToParams(applied).toString()) void query.refetch();
    else setParams(nextParams);
  }, [applied, draft, query, setParams, settlementList]);

  const setPage = useCallback(
    (page: number) => setParams(searchToParams({ ...applied, page })),
    [applied, setParams],
  );

  return (
    <ApartmentSearchView
      language={language}
      settlements={settlements}
      draft={draft}
      onDraftChange={(next) => {
        setLocalError(false);
        setDraft(next);
      }}
      onSubmit={submit}
      searched={request !== null}
      result={result}
      busy={query.isFetching}
      errorCode={errorCode}
      onRetry={() => void query.refetch()}
      onPageChange={setPage}
    />
  );
}

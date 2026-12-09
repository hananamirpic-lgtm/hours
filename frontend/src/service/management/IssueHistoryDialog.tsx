/**
 * The Issue history dialog of the ticket detail page (task 30.39, R33): the other tickets of the same apartment,
 * newer ones included, read when the dialog opens. The container owns the query (keyed by the ticket number);
 * `IssueHistoryDialogView` draws it. Followed ticket links close the dialog and navigate.
 */
import { useQuery } from '@tanstack/react-query';
import { useId } from 'react';
import { useTranslation } from 'react-i18next';
import { isStaffApiError } from '../api/staff';
import { apartmentHistoryKeys, getTicketApartmentHistory, type ApartmentHistoryRow } from '../api/staffApartmentHistory';
import { IssueHistoryDialogView, type IssueHistoryState } from './apartmentHistoryView';
import { SERVICE_NAMESPACE } from './namespace';
import { listLanguage } from './ticketListModel';

/** The dialog state from the query facts: no data and no error is still loading. */
export function issueHistoryState(
  rows: readonly ApartmentHistoryRow[] | undefined,
  error: unknown,
  failed: boolean,
): IssueHistoryState {
  if (failed) return { kind: 'error', code: isStaffApiError(error) ? error.code : 'generic' };
  return rows === undefined ? { kind: 'loading' } : { kind: 'ready', rows };
}

export interface IssueHistoryDialogProps {
  readonly ticketNumber: number;
  readonly onClose: () => void;
}

export function IssueHistoryDialog({ ticketNumber, onClose }: IssueHistoryDialogProps) {
  const { i18n } = useTranslation(SERVICE_NAMESPACE);
  const idPrefix = useId();
  const query = useQuery({
    queryKey: apartmentHistoryKeys.ticket(ticketNumber),
    queryFn: ({ signal }) => getTicketApartmentHistory(ticketNumber, signal),
    // The dialog reads the current history each time it opens.
    staleTime: 0,
    gcTime: 0,
    retry: false,
    refetchOnWindowFocus: false,
  });
  return (
    <IssueHistoryDialogView
      idPrefix={idPrefix}
      language={listLanguage(i18n.language)}
      state={issueHistoryState(query.data?.items, query.error, query.isError && !query.isFetching)}
      onRetry={() => void query.refetch()}
      onClose={onClose}
    />
  );
}

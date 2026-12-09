// Pure logic of the apartment issue history (task 30.39, R33): the Reports search and the ticket's Issue history
// dialog. No React, no DOM, no i18n instance: the views turn the keys and values below into text.
import type { ApartmentHistoryQuery, ApartmentHistoryRow } from '../api/staffApartmentHistory';
import { EMPTY_CELL } from './reportsModel';
import { categoryName, type ListLanguage } from './ticketListModel';

/** The longest apartment text the search takes: legacy values (`12א`) of up to 20 characters stay searchable. */
export const APARTMENT_SEARCH_MAX = 20;

/** The two views of the Reports screen, kept in the address as `?view=`. */
export type ReportsViewName = 'report' | 'apartment';

export function reportsViewOf(params: URLSearchParams): ReportsViewName {
  return params.get('view') === 'apartment' ? 'apartment' : 'report';
}

/** The values of the search controls. Exactly one of `localityId` and `city` is in use, by the settlement list. */
export interface ApartmentSearchDraft {
  readonly localityId: string;
  readonly city: string;
  readonly apartment: string;
}

export const EMPTY_APARTMENT_DRAFT: ApartmentSearchDraft = { localityId: '', city: '', apartment: '' };

/** What the search shows: the submitted values and the page. */
export interface AppliedApartmentSearch extends ApartmentSearchDraft {
  readonly page: number;
}

/** The draft that applies for the current settlement list: a control that is not on screen restricts nothing. */
export function effectiveDraft(draft: ApartmentSearchDraft, settlementList: boolean): ApartmentSearchDraft {
  const apartment = draft.apartment.trim();
  return settlementList
    ? { localityId: draft.localityId, city: '', apartment }
    : { localityId: '', city: draft.city.trim(), apartment };
}

/** True when the draft names a settlement (or a city) and an apartment, so a request is worth sending. */
export function canSearch(draft: ApartmentSearchDraft): boolean {
  return draft.apartment.trim() !== '' && (draft.localityId !== '' || draft.city.trim() !== '');
}

function positivePage(text: string | null): number {
  if (text === null || !/^[0-9]{1,6}$/.test(text)) return 1;
  const page = Number(text);
  return page >= 1 ? page : 1;
}

/** The search a link or a refresh opens with. A missing or unusable value reads as empty, a bad page as 1. */
export function searchFromParams(params: URLSearchParams): AppliedApartmentSearch {
  return {
    localityId: params.get('settlement') ?? '',
    city: params.get('city') ?? '',
    apartment: (params.get('apartment') ?? '').slice(0, APARTMENT_SEARCH_MAX),
    page: positivePage(params.get('page')),
  };
}

/** The address query of an applied search, always with `view=apartment`. Blank values are left out. */
export function searchToParams(search: AppliedApartmentSearch): URLSearchParams {
  const params = new URLSearchParams();
  params.set('view', 'apartment');
  if (search.localityId !== '') params.set('settlement', search.localityId);
  else if (search.city.trim() !== '') params.set('city', search.city.trim());
  if (search.apartment.trim() !== '') params.set('apartment', search.apartment.trim());
  if (search.page > 1) params.set('page', String(search.page));
  return params;
}

/** The request of an applied search, or null while it is incomplete (no request is sent then). */
export function toHistoryQuery(search: AppliedApartmentSearch): ApartmentHistoryQuery | null {
  if (!canSearch(search)) return null;
  const apartment = search.apartment.trim();
  return search.localityId !== ''
    ? { localityId: search.localityId, apartment, page: search.page }
    : { city: search.city.trim(), apartment, page: search.page };
}

/** The codes the search shows as a message beside the fields. */
export const APARTMENT_REJECTION_CODES: readonly string[] = ['invalid_filter', 'invalid_page'];

export function apartmentSearchErrorKey(code: string): string {
  return APARTMENT_REJECTION_CODES.includes(code) ? `errors.${code}` : 'management.reports.apartment.loadError';
}

/** True for a code that belongs to the fields (a retry cannot help; the entry has to change). */
export function isApartmentFieldError(code: string): boolean {
  return code === 'invalid_filter';
}

/** The ticket dialog's message key: not found has its own text, the rest is the general one. */
export function issueHistoryErrorKey(code: string): string {
  return code === 'ticket_not_found' ? 'errors.ticket_not_found' : 'management.ticket.issueHistory.loadError';
}

/** The parts column of a history row: names in `language`, joined, or the dash for none. */
export function historyPartsText(row: Pick<ApartmentHistoryRow, 'parts'>, language: ListLanguage): string {
  const names = row.parts.map((part) => categoryName(part, language)).filter((name) => name !== '');
  return names.length === 0 ? EMPTY_CELL : names.join(', ');
}

/** The settlement of a row: its localized name, else the stored city text. */
export function historySettlementText(
  row: Pick<ApartmentHistoryRow, 'locality' | 'city'>,
  language: ListLanguage,
): string {
  return row.locality ? categoryName(row.locality, language) : row.city;
}

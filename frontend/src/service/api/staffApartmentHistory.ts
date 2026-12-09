/**
 * Client of the apartment issue history (task 30.39, R33): two read-only staff requests, for every Ticket_Staff
 * role. `GET /staff/apartments/history` pages the tickets of one apartment (25 a page); `GET
 * /staff/tickets/{n}/apartment-history` lists the OTHER tickets of the apartment of ticket n (newest first,
 * at most 50, no paging, newer tickets included). A row holds no resident name, phone, description or photo.
 *
 * Failures are a `StaffApiError` with the server's machine code (`invalid_filter`, `invalid_page`,
 * `ticket_not_found`), like the rest of the staff client.
 */
import { ApiError, apiFetch, type RequestOptions } from '@/api/client';
import { ABORTED_CODE, GENERIC_CODE, NETWORK_CODE } from './portalFetch';
import { STAFF_PREFIX, StaffApiError, buildQuery, isErrorBody, staffErrorFromBody } from './staff';
import type { TicketStatus } from './staffTypes';

/** A named reference (category, settlement or part) with both language names. */
export interface HistoryRef {
  readonly id: string;
  readonly name_he: string;
  readonly name_en: string;
}

/** One ticket of an apartment. `created_date` is a calendar date, `YYYY-MM-DD`. */
export interface ApartmentHistoryRow {
  readonly ticket_number: number;
  readonly created_date: string;
  readonly category: HistoryRef;
  readonly status: TicketStatus;
  readonly urgent: boolean;
  readonly city: string;
  readonly locality: HistoryRef | null;
  readonly apartment: string;
  readonly parts: readonly HistoryRef[];
}

/** `GET /staff/apartments/history`. */
export interface ApartmentHistoryPage {
  readonly items: readonly ApartmentHistoryRow[];
  readonly page: number;
  readonly page_size: number;
  readonly total: number;
}

/** `GET /staff/tickets/{n}/apartment-history`. */
export interface TicketApartmentHistory {
  readonly items: readonly ApartmentHistoryRow[];
}

/** The query of the search: a settlement id OR a city text, the apartment, the page. */
export interface ApartmentHistoryQuery {
  readonly localityId?: string;
  readonly city?: string;
  readonly apartment: string;
  readonly page: number;
}

export const apartmentHistoryKeys = {
  search: (query: ApartmentHistoryQuery) => ['service-staff', 'apartment-history', 'search', query] as const,
  ticket: (ticketNumber: number) => ['service-staff', 'apartment-history', 'ticket', ticketNumber] as const,
};

/** The query string of the search. A blank value is left out; the settlement id wins over the city. */
export function apartmentHistoryQueryString(query: ApartmentHistoryQuery): string {
  const localityId = query.localityId?.trim() ?? '';
  return buildQuery([
    ['locality_id', localityId === '' ? undefined : localityId],
    ['city', localityId === '' ? query.city : undefined],
    ['apartment', query.apartment],
    ['page', query.page],
  ]);
}

const ERROR_STATUSES: readonly number[] = Array.from({ length: 200 }, (_, index) => 400 + index);

async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const init: RequestOptions = { method: 'GET', acceptStatuses: [...ERROR_STATUSES] };
  if (signal) init.signal = signal;
  let body: unknown;
  try {
    body = await apiFetch<unknown>(`${STAFF_PREFIX}${path}`, init);
  } catch (caught) {
    if (caught instanceof ApiError) throw new StaffApiError(caught.code ?? GENERIC_CODE);
    throw new StaffApiError(signal?.aborted ? ABORTED_CODE : NETWORK_CODE);
  }
  if (isErrorBody(body) || body === null || body === undefined) throw staffErrorFromBody(body);
  return body as T;
}

export function getApartmentHistory(query: ApartmentHistoryQuery, signal?: AbortSignal): Promise<ApartmentHistoryPage> {
  return getJson<ApartmentHistoryPage>(`/apartments/history${apartmentHistoryQueryString(query)}`, signal);
}

export function getTicketApartmentHistory(ticketNumber: number, signal?: AbortSignal): Promise<TicketApartmentHistory> {
  return getJson<TicketApartmentHistory>(`/tickets/${ticketNumber}/apartment-history`, signal);
}

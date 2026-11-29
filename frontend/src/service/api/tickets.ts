// The customer ticket list endpoint (R12.1, R12.9, R12.12): `GET /service/tickets?page=N` plus the optional
// filters `status`, `category_id`, `apartment`, `date_from` and `date_to`.
//
// Only what the list needs lives here. The detail, cancel and create calls are other modules
// (`ticketDetail.ts`, `ticketCreate.ts`). A 401 is handled inside `portalFetch` (it clears the token),
// so nothing here reacts to it.
import { GENERIC_CODE, PortalApiError, portalFetch, type PortalRequestOptions } from './portalFetch';
import type { TicketListFilterQuery, TicketListQuery, TicketPage, TicketRow } from './ticketTypes';

export type { TicketCategory, TicketListFilterQuery, TicketListQuery, TicketPage, TicketRow } from './ticketTypes';

/** Query keys of the customer tickets. All of them sit under the `['portal']` root of `portalKeys`. */
export const ticketKeys = {
  /** Every ticket query, list and detail. */
  all: ['portal', 'tickets'] as const,
  /** Every page of the list, with any filters: invalidate this after a cancellation or a new ticket. */
  lists: ['portal', 'tickets', 'list'] as const,
  /** One page of the list for one set of filters; no filter is the empty object. */
  list: (page: number, filters: TicketListFilterQuery = {}) => ['portal', 'tickets', 'list', page, filters] as const,
};

const STATUSES: ReadonlySet<string> = new Set(['received', 'in_progress', 'closed', 'cancelled']);

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function isTicketRow(value: unknown): value is TicketRow {
  if (!isRecord(value)) return false;
  const category = value.category;
  return (
    typeof value.ticket_number === 'number' &&
    typeof value.created_date === 'string' &&
    typeof value.apartment === 'string' &&
    typeof value.status === 'string' &&
    STATUSES.has(value.status) &&
    typeof value.urgent === 'boolean' &&
    isRecord(category) &&
    typeof category.name_he === 'string' &&
    typeof category.name_en === 'string'
  );
}

/** True when `value` has the shape of the list response. A reply that is not is treated as a failure. */
export function isTicketPage(value: unknown): value is TicketPage {
  return (
    isRecord(value) &&
    Array.isArray(value.items) &&
    value.items.every(isTicketRow) &&
    typeof value.page === 'number' &&
    typeof value.page_size === 'number' &&
    typeof value.total === 'number'
  );
}

/**
 * The query string of a list request: `page` first, then `status`, `category_id`, `apartment`, `date_from`
 * and `date_to` for the members that are set (R12.12). Values are percent-encoded.
 */
export function ticketListQueryString(query: TicketListQuery): string {
  const params = new URLSearchParams();
  params.set('page', String(query.page));
  if (query.status !== undefined) params.set('status', query.status);
  if (query.categoryId !== undefined) params.set('category_id', query.categoryId);
  if (query.apartment !== undefined) params.set('apartment', query.apartment);
  if (query.dateFrom !== undefined) params.set('date_from', query.dateFrom);
  if (query.dateTo !== undefined) params.set('date_to', query.dateTo);
  return `?${params.toString()}`;
}

/**
 * `GET /service/tickets?page={page}` with the optional filters. Throws `PortalApiError` on any failure,
 * also on an unusable body (a 422 `invalid_date_range` or `invalid_filter` keeps its code).
 */
export async function listTickets(query: TicketListQuery, signal?: AbortSignal): Promise<TicketPage> {
  const options: PortalRequestOptions = signal ? { signal } : {};
  const body = await portalFetch<unknown>(`/tickets${ticketListQueryString(query)}`, options);
  if (!isTicketPage(body)) throw new PortalApiError(200, GENERIC_CODE);
  return body;
}

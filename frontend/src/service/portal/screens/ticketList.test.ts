// Tests of the ticket list screen (task 23.2): the pure view model, and server-rendered markup of the
// presentational `TicketListView` and of the container with a filled cache. No DOM, no testing library.
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { I18nextProvider } from 'react-i18next';
import { StaticRouter } from 'react-router-dom/server';
import { describe, expect, it } from 'vitest';
import enService from '../../../i18n/locales/en/service.json';
import heService from '../../../i18n/locales/he/service.json';
import { PortalApiError } from '../../api/portalFetch';
import { isTicketPage, ticketKeys, ticketListQueryString } from '../../api/tickets';
import type { TicketPage, TicketRow } from '../../api/ticketTypes';
import type { TicketStatus } from '../../types';
import { createPortalI18n, type PortalLanguage } from '../portalI18n';
import { TicketListScreen, TicketListView, type TicketListViewProps } from './TicketListScreen';
import {
  ANNOUNCEMENT_GAP_MS,
  APARTMENT_LABEL_KEY,
  APARTMENT_MAX_LENGTH,
  EMPTY_FILTERS,
  EMPTY_VALUE,
  PAGE_SIZE,
  POLL_INTERVAL_MS,
  TICKET_LIST_QUERY_OPTIONS,
  announcementTexts,
  apartmentText,
  categoryName,
  categoryOptions,
  filterErrorCode,
  filterErrorField,
  filterQuery,
  filtersFromParams,
  formatCreatedDate,
  hasActiveFilters,
  initialSearchOpen,
  listQuery,
  listViewState,
  pageSearch,
  paginationState,
  parsePageParam,
  pastTheEndPage,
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
  STATUS_OPTIONS,
  type StatusSnapshot,
  type TicketFilters,
} from './ticketListModel';

const STATUSES: TicketStatus[] = ['received', 'in_progress', 'closed', 'cancelled'];

function row(number: number, status: TicketStatus = 'received', extra: Partial<TicketRow> = {}): TicketRow {
  return {
    ticket_number: number,
    category: { id: `c-${number}`, name_he: 'אינסטלציה', name_en: 'Plumbing' },
    created_date: '2024-03-05',
    apartment: '12',
    status,
    urgent: false,
    ...extra,
  };
}

function page(items: TicketRow[], total = items.length, pageNumber = 1): TicketPage {
  return { items, page: pageNumber, page_size: PAGE_SIZE, total };
}

// --- model: page parameter ------------------------------------------------------------------------

describe('parsePageParam', () => {
  it('treats a missing parameter as page 1 without a notice', () => {
    expect(parsePageParam(null)).toEqual({ page: 1, valid: true });
    expect(parsePageParam(undefined)).toEqual({ page: 1, valid: true });
  });

  it.each(['1', '2', '17', '100000'])('accepts %s', (raw) => {
    expect(parsePageParam(raw)).toEqual({ page: Number(raw), valid: true });
  });

  it.each(['0', '-1', 'x', '2.5', '', ' 2', '2 ', '1e2', '01', '+2', '0x10', '99999999999999999999'])(
    'treats %j as page 1 and says so',
    (raw) => {
      expect(parsePageParam(raw)).toEqual({ page: 1, valid: false });
    },
  );
});

describe('pageSearch and ticketPath', () => {
  it('leaves page 1 without a parameter', () => {
    expect(pageSearch(1)).toBe('');
    expect(pageSearch(2)).toBe('?page=2');
    expect(pageSearch(0)).toBe('');
  });

  it('builds the detail path relative to the basename', () => {
    expect(ticketPath(10000)).toBe('/tickets/10000');
  });
});

// --- model: row fields ----------------------------------------------------------------------------

describe('formatCreatedDate', () => {
  it('rearranges YYYY-MM-DD into DD/MM/YYYY', () => {
    expect(formatCreatedDate('2024-03-05')).toBe('05/03/2024');
    expect(formatCreatedDate('1999-12-31')).toBe('31/12/1999');
    expect(formatCreatedDate('2025-01-01')).toBe('01/01/2025');
  });

  it('keeps the leap day and rejects a leap day in a common year', () => {
    expect(formatCreatedDate('2024-02-29')).toBe('29/02/2024');
    expect(formatCreatedDate('2000-02-29')).toBe('29/02/2000');
    expect(formatCreatedDate('2023-02-29')).toBe('2023-02-29');
    expect(formatCreatedDate('1900-02-29')).toBe('1900-02-29');
  });

  it('pads single-digit month and day', () => {
    expect(formatCreatedDate('2024-1-5')).toBe('05/01/2024');
  });

  it('returns a value that is not a date unchanged', () => {
    for (const bad of ['', 'x', '2024-13-01', '2024-00-10', '2024-04-31', '05/03/2024', '2024-03-05T10:00:00Z']) {
      expect(formatCreatedDate(bad)).toBe(bad);
    }
  });

  it('does not depend on the time zone (the day never shifts)', () => {
    expect(formatCreatedDate('2024-03-31')).toBe('31/03/2024');
    expect(formatCreatedDate('2024-10-27')).toBe('27/10/2024');
  });
});

describe('categoryName', () => {
  const category = { name_he: 'חשמל', name_en: 'Electric' };

  it('uses the name in the current language', () => {
    expect(categoryName(category, 'he')).toBe('חשמל');
    expect(categoryName(category, 'en')).toBe('Electric');
  });

  it('falls back to the other language when the name is empty', () => {
    expect(categoryName({ name_he: '', name_en: 'Electric' }, 'he')).toBe('Electric');
    expect(categoryName({ name_he: 'חשמל', name_en: '' }, 'en')).toBe('חשמל');
  });
});

describe('apartmentText', () => {
  it('shows the apartment stored on the ticket as text, trimmed', () => {
    expect(apartmentText({ apartment: '12' })).toBe('12');
    expect(apartmentText({ apartment: ' 4ב ' })).toBe('4ב');
  });

  it('shows a dash for an empty apartment', () => {
    expect(EMPTY_VALUE).toBe('—');
    expect(apartmentText({ apartment: '' })).toBe(EMPTY_VALUE);
    expect(apartmentText({ apartment: '   ' })).toBe(EMPTY_VALUE);
  });

  it('labels the column with the locale field name, present in both languages', () => {
    expect(APARTMENT_LABEL_KEY).toBe('fields.apartment');
    expect(enService.fields.apartment).not.toBe('');
    expect(heService.fields.apartment).not.toBe('');
  });
});

describe('status and urgent marker', () => {
  it('has a text in both locale files for every status key', () => {
    for (const status of STATUSES) {
      expect(statusTextKey(status)).toBe(`status.${status}`);
      expect(enService.status[status]).not.toBe('');
      expect(heService.status[status]).not.toBe('');
    }
  });

  it('gives the urgent text key for an urgent ticket in every status, and none otherwise', () => {
    for (const status of STATUSES) {
      expect(urgentMarkerKey(row(10000, status, { urgent: true }))).toBe('portal.urgent.marker');
      expect(urgentMarkerKey(row(10000, status))).toBeNull();
    }
    expect(enService.portal.urgent.marker).not.toBe('');
    expect(heService.portal.urgent.marker).not.toBe('');
  });
});

// --- model: pagination ----------------------------------------------------------------------------

describe('paginationState', () => {
  it.each([
    [0, 1, false],
    [1, 1, false],
    [50, 1, false],
    [51, 2, true],
    [100, 2, true],
    [101, 3, true],
  ])('total %i gives %i page(s), controls shown: %s', (total, pages, controls) => {
    const state = paginationState(1, total);
    expect(state.pages).toBe(pages);
    expect(state.showControls).toBe(controls);
    expect(state.hasPrevious).toBe(false);
    expect(state.hasNext).toBe(pages > 1);
  });

  it('gives previous and next pages in the middle and at the ends', () => {
    expect(paginationState(2, 101)).toMatchObject({ hasPrevious: true, hasNext: true, previousPage: 1, nextPage: 3 });
    expect(paginationState(3, 101)).toMatchObject({ hasPrevious: true, hasNext: false, previousPage: 2, nextPage: null });
    expect(paginationState(1, 101)).toMatchObject({ hasPrevious: false, hasNext: true, previousPage: null, nextPage: 2 });
  });

  it('never reports fewer than one page and ignores a bad total', () => {
    expect(paginationState(1, -5).pages).toBe(1);
    expect(paginationState(1, Number.NaN).pages).toBe(1);
  });

  it('finds the page to show when the address is past the end', () => {
    expect(pastTheEndPage(1, 0)).toBeNull();
    expect(pastTheEndPage(3, 0)).toBe(1);
    expect(pastTheEndPage(2, 100)).toBeNull();
    expect(pastTheEndPage(3, 100)).toBe(2);
    expect(pastTheEndPage(9, 101)).toBe(3);
  });
});

describe('shouldFallBackToFirstPage', () => {
  it('falls back on 422 invalid_page and on 404 when a later page was asked for', () => {
    expect(shouldFallBackToFirstPage(new PortalApiError(422, 'invalid_page'), 3)).toBe(true);
    expect(shouldFallBackToFirstPage(new PortalApiError(404, 'generic'), 3)).toBe(true);
  });

  it('does not fall back on page 1 or on other failures', () => {
    expect(shouldFallBackToFirstPage(new PortalApiError(422, 'invalid_page'), 1)).toBe(false);
    expect(shouldFallBackToFirstPage(new PortalApiError(422, 'invalid_category'), 3)).toBe(false);
    expect(shouldFallBackToFirstPage(new PortalApiError(500, 'generic'), 3)).toBe(false);
    expect(shouldFallBackToFirstPage(new PortalApiError(0, 'network'), 3)).toBe(false);
    expect(shouldFallBackToFirstPage(new Error('x'), 3)).toBe(false);
    expect(shouldFallBackToFirstPage(null, 3)).toBe(false);
  });
});

// --- model: what the screen shows -----------------------------------------------------------------

describe('listViewState', () => {
  it('shows loading while nothing is loaded and nothing failed', () => {
    expect(listViewState({ data: undefined, isError: false })).toEqual({ content: 'loading', rows: [], showError: false });
  });

  it('shows only the error when nothing is loaded and the request failed', () => {
    expect(listViewState({ data: undefined, isError: true })).toEqual({ content: 'none', rows: [], showError: true });
  });

  it('shows the empty state when the customer owns no ticket', () => {
    expect(listViewState({ data: page([], 0), isError: false })).toEqual({ content: 'empty', rows: [], showError: false });
  });

  it('keeps the loaded rows when a reload fails and drops the error when it succeeds', () => {
    const data = page([row(10002), row(10001)], 2);
    const failed = listViewState({ data, isError: true });
    expect(failed.content).toBe('rows');
    expect(failed.rows).toHaveLength(2);
    expect(failed.showError).toBe(true);
    expect(listViewState({ data, isError: false }).showError).toBe(false);
  });

  it('does not call a page past the end empty', () => {
    expect(listViewState({ data: page([], 120, 5), isError: false }).content).toBe('loading');
  });
});

describe('query options', () => {
  it('polls every 30 seconds, not in the background, and on every focus', () => {
    expect(TICKET_LIST_QUERY_OPTIONS.refetchInterval).toBe(30_000);
    expect(TICKET_LIST_QUERY_OPTIONS.refetchIntervalInBackground).toBe(false);
    expect(TICKET_LIST_QUERY_OPTIONS.refetchOnWindowFocus).toBe('always');
    expect(typeof TICKET_LIST_QUERY_OPTIONS.placeholderData).toBe('function');
  });

  it('restarts the timer after each load by alternating the interval by one millisecond', () => {
    expect(pollInterval(0)).toBe(POLL_INTERVAL_MS);
    expect(pollInterval(1)).toBe(POLL_INTERVAL_MS + 1);
    expect(pollInterval(2)).toBe(POLL_INTERVAL_MS);
    expect(pollInterval(7)).toBe(POLL_INTERVAL_MS + 1);
  });
});

describe('isTicketPage', () => {
  it('accepts the list response and rejects other shapes', () => {
    expect(isTicketPage(page([row(10000)]))).toBe(true);
    expect(isTicketPage(page([]))).toBe(true);
    expect(isTicketPage(null)).toBe(false);
    expect(isTicketPage({ items: [{ ticket_number: 1 }], page: 1, page_size: 50, total: 1 })).toBe(false);
    expect(isTicketPage({ ...page([row(10000, 'received')]), total: '1' })).toBe(false);
    expect(isTicketPage(page([{ ...row(10000), status: 'open' as TicketStatus }]))).toBe(false);
  });

  it('requires the apartment as a string on every row (an empty string is a value)', () => {
    expect(isTicketPage(page([row(10000, 'received', { apartment: '' })]))).toBe(true);
    const withoutApartment: Record<string, unknown> = { ...row(10000) };
    delete withoutApartment.apartment;
    expect(isTicketPage({ ...page([]), items: [withoutApartment] })).toBe(false);
    expect(isTicketPage({ ...page([]), items: [{ ...row(10000), apartment: 12 }] })).toBe(false);
    expect(isTicketPage({ ...page([]), items: [{ ...row(10000), apartment: null }] })).toBe(false);
  });

  it('keeps its query keys under the portal root', () => {
    expect(ticketKeys.list(2)).toEqual(['portal', 'tickets', 'list', 2, {}]);
    expect(ticketKeys.list(2, { status: 'closed' })).toEqual(['portal', 'tickets', 'list', 2, { status: 'closed' }]);
    expect(ticketKeys.list(2).slice(0, 3)).toEqual([...ticketKeys.lists]);
  });
});

// --- model: announcements -------------------------------------------------------------------------

describe('pollAnnouncements', () => {
  it('announces nothing on the first load and keeps the snapshot', () => {
    const result = pollAnnouncements(null, 1, [row(10002, 'received'), row(10001, 'closed')]);
    expect(result.announcements).toEqual([]);
    expect(result.snapshot.page).toBe(1);
    expect(result.snapshot.entries).toHaveLength(2);
  });

  it('announces nothing when the data is unchanged', () => {
    const rows = [row(10002), row(10001, 'in_progress')];
    const first = pollAnnouncements(null, 1, rows);
    expect(pollAnnouncements(first.snapshot, 1, rows).announcements).toEqual([]);
  });

  it('announces one changed status', () => {
    const first = pollAnnouncements(null, 1, [row(10002), row(10001)]);
    const second = pollAnnouncements(first.snapshot, 1, [row(10002), row(10001, 'in_progress')]);
    expect(second.announcements).toEqual([{ ticketNumber: 10001, status: 'in_progress' }]);
  });

  it('announces several changes, one per ticket in ticket-number order', () => {
    const first = pollAnnouncements(null, 1, [row(10003), row(10002), row(10001)]);
    const second = pollAnnouncements(first.snapshot, 1, [row(10003, 'closed'), row(10002), row(10001, 'cancelled')]);
    expect(second.announcements).toEqual([
      { ticketNumber: 10001, status: 'cancelled' },
      { ticketNumber: 10003, status: 'closed' },
    ]);
  });

  it('does not announce a ticket that is new on the page', () => {
    const first = pollAnnouncements(null, 1, [row(10001)]);
    expect(pollAnnouncements(first.snapshot, 1, [row(10002), row(10001)]).announcements).toEqual([]);
  });

  it('does not announce on a page change and starts a new snapshot', () => {
    const first = pollAnnouncements(null, 1, [row(10001, 'received')]);
    const moved = pollAnnouncements(first.snapshot, 2, [row(10001, 'closed')]);
    expect(moved.announcements).toEqual([]);
    expect(moved.snapshot.page).toBe(2);
    const next = pollAnnouncements(moved.snapshot, 2, [row(10001, 'cancelled')]);
    expect(next.announcements).toEqual([{ ticketNumber: 10001, status: 'cancelled' }]);
  });

  it('keeps announcing across a run of polls', () => {
    let snapshot: StatusSnapshot | null = null;
    const heard: number[] = [];
    const loads: TicketRow[][] = [
      [row(10001, 'received')],
      [row(10001, 'received')],
      [row(10001, 'in_progress')],
      [row(10001, 'in_progress')],
      [row(10001, 'closed')],
    ];
    for (const rows of loads) {
      const result = pollAnnouncements(snapshot, 1, rows);
      snapshot = result.snapshot;
      heard.push(result.announcements.length);
    }
    expect(heard).toEqual([0, 0, 1, 0, 1]);
  });
});

describe('announcementTexts and scheduleAnnouncements', () => {
  it.each<[PortalLanguage]>([['he'], ['en']])('writes one text per changed status in %s', (language) => {
    const i18n = createPortalI18n(language);
    const texts = announcementTexts(
      [
        { ticketNumber: 10001, status: 'in_progress' },
        { ticketNumber: 10002, status: 'closed' },
      ],
      (key, values) => (values === undefined ? i18n.t(key) : i18n.t(key, values)),
    );
    const service = language === 'he' ? heService : enService;
    expect(texts).toHaveLength(2);
    expect(texts[0]).toBe(
      service.a11y.live.statusChanged.replace('{{number}}', '10001').replace('{{status}}', service.status.in_progress),
    );
    expect(texts[1]).toContain('10002');
    expect(texts[1]).toContain(service.status.closed);
  });

  it('spaces several messages apart, the first one at once', () => {
    expect(scheduleAnnouncements([])).toEqual([]);
    expect(scheduleAnnouncements(['a', 'b', 'c'])).toEqual([
      { text: 'a', delayMs: 0 },
      { text: 'b', delayMs: ANNOUNCEMENT_GAP_MS },
      { text: 'c', delayMs: 2 * ANNOUNCEMENT_GAP_MS },
    ]);
  });
});

// --- markup ---------------------------------------------------------------------------------------

function i18nFor(language: PortalLanguage) {
  const instance = createPortalI18n(language);
  return instance;
}

const NOOP = (): void => undefined;

function viewProps(overrides: Partial<TicketListViewProps> & { data?: TicketPage; isError?: boolean; pageNumber?: number }): TicketListViewProps {
  const data = overrides.data;
  const state =
    overrides.state ?? listViewState({ data, isError: overrides.isError ?? false, filterError: (overrides.filterError ?? null) !== null });
  return {
    state,
    pagination: overrides.pagination ?? paginationState(overrides.pageNumber ?? 1, data?.total ?? 0),
    fallbackPage: overrides.fallbackPage ?? null,
    filters: overrides.filters ?? EMPTY_FILTERS,
    draft: overrides.draft ?? overrides.filters ?? EMPTY_FILTERS,
    onDraftChange: NOOP,
    onSearch: NOOP,
    onClear: NOOP,
    categories: overrides.categories ?? [],
    searchOpen: overrides.searchOpen ?? true,
    onToggleSearch: NOOP,
    filterError: overrides.filterError ?? null,
    onRetry: NOOP,
    onRefresh: NOOP,
    headingRef: null,
  };
}

function renderView(language: PortalLanguage, props: TicketListViewProps): string {
  return renderToStaticMarkup(
    createElement(
      I18nextProvider,
      { i18n: i18nFor(language) },
      createElement(StaticRouter, { location: '/service', basename: '/service' }, createElement(TicketListView, props)),
    ),
  );
}

const SAMPLE = page(
  [
    row(10003, 'in_progress', { urgent: true }),
    row(10002, 'closed'),
    row(10001, 'cancelled', { urgent: true, category: { id: 'c', name_he: 'חשמל', name_en: 'Electric' } }),
  ],
  3,
);

describe('TicketListView markup', () => {
  it.each<[PortalLanguage, 'rtl' | 'ltr']>([
    ['he', 'rtl'],
    ['en', 'ltr'],
  ])('renders the rows in %s with direction %s', (language, direction) => {
    const html = renderView(language, viewProps({ data: SAMPLE }));
    const service = language === 'he' ? heService : enService;
    expect(html).toContain(`dir="${direction}"`);
    expect(html).toContain(`lang="${language}"`);
    expect(html).toContain(`<h1`);
    expect(html).toContain(service.portal.list.title);
    // Caption and column headers.
    expect(html).toContain(`<caption class="portal-visually-hidden">${service.portal.list.tableLabel}</caption>`);
    expect(html).toContain(service.portal.list.number);
    expect(html).toContain(service.portal.list.category);
    expect(html).toContain(service.portal.list.created);
    expect(html).toContain(service.portal.list.status);
    // Three rows in the order given, each number in an LTR isolate and a link to its detail.
    expect(html.match(/<tr[ >]/g)).toHaveLength(4);
    for (const number of [10003, 10002, 10001]) {
      expect(html).toContain(`<bdi dir="ltr">${number}</bdi>`);
      expect(html).toContain(`href="/service/tickets/${number}"`);
    }
    expect(html.indexOf('10003')).toBeLessThan(html.indexOf('10002'));
    expect(html.indexOf('10002')).toBeLessThan(html.indexOf('10001'));
    // Date as DD/MM/YYYY, also isolated.
    expect(html).toContain('<bdi dir="ltr">05/03/2024</bdi>');
    // Category in the current language.
    expect(html).toContain(language === 'he' ? 'אינסטלציה' : 'Plumbing');
    expect(html).toContain(language === 'he' ? 'חשמל' : 'Electric');
    expect(html).not.toContain(language === 'he' ? 'Plumbing' : 'אינסטלציה');
  });

  it.each<[PortalLanguage]>([['he'], ['en']])('prints every status as text and urgent as icon plus text in %s', (language) => {
    const service = language === 'he' ? heService : enService;
    const rows = STATUSES.map((status, index) => row(10010 + index, status, { urgent: index % 2 === 0 }));
    const html = renderView(language, viewProps({ data: page(rows) }));
    for (const status of STATUSES) {
      expect(html).toContain(`>${service.status[status]}</span>`);
      expect(html).toContain(`portal-status--${status}`);
    }
    // Urgent rows 0 and 2: marker text appears twice, each with a hidden icon; the other rows have none.
    expect(html.split(`<span>${service.portal.urgent.marker}</span>`)).toHaveLength(3);
    expect(html.match(/<svg[^>]*aria-hidden="true"/g)).toHaveLength(2);
    expect(html.match(/<svg/g)).toHaveLength(2);
  });

  it.each<[PortalLanguage]>([['he'], ['en']])(
    'shows the apartment column after the date and before the status in %s, a dash when empty',
    (language) => {
      const service = language === 'he' ? heService : enService;
      const rows = [row(10002, 'received', { apartment: '7ב' }), row(10001, 'received', { apartment: '' })];
      const html = renderView(language, viewProps({ data: page(rows) }));
      const header = html.slice(html.indexOf('<thead'), html.indexOf('</thead>'));
      const headers = [...header.matchAll(/<th[^>]*>([^<]*)<\/th>/g)].map((match) => match[1]);
      expect(headers).toEqual([
        service.portal.list.number,
        service.portal.list.category,
        service.portal.list.created,
        service.fields.apartment,
        service.portal.list.status,
      ]);
      expect(html).toContain(`data-label="${service.fields.apartment}"><bdi>7ב</bdi></td>`);
      expect(html).toContain(`data-label="${service.fields.apartment}"><bdi>${EMPTY_VALUE}</bdi></td>`);
      const firstRow = html.slice(html.indexOf('10002'), html.indexOf('10001'));
      expect(firstRow.indexOf('05/03/2024')).toBeLessThan(firstRow.indexOf('7ב'));
      expect(firstRow.indexOf('7ב')).toBeLessThan(firstRow.indexOf('portal-status'));
    },
  );

  it('puts an aria-label with the ticket number on each detail link', () => {
    const html = renderView('en', viewProps({ data: page([row(12345)]) }));
    expect(html).toContain('aria-label="Open ticket 12345"');
  });

  it('shows the empty state with a control to open a new ticket', () => {
    for (const language of ['he', 'en'] as const) {
      const service = language === 'he' ? heService : enService;
      const html = renderView(language, viewProps({ data: page([], 0) }));
      expect(html).toContain(service.portal.list.empty);
      expect(html).toContain(`href="/service/new"`);
      expect(html).toContain(service.portal.list.emptyAction);
      expect(html).not.toContain('<table');
      expect(html).not.toContain('<nav');
    }
  });

  it('shows the loading text and no table while nothing is loaded', () => {
    const html = renderView('en', viewProps({}));
    expect(html).toContain(enService.portal.loading);
    expect(html).not.toContain('<table');
    expect(html).not.toContain('portal-list-error');
    expect(html).not.toContain(enService.portal.list.empty);
  });

  it('shows only the error and retry control when nothing is loaded and the request failed', () => {
    const html = renderView('en', viewProps({ isError: true }));
    expect(html).toContain(enService.portal.list.loadError);
    expect(html).toContain(`>${enService.portal.list.retry}</button>`);
    expect(html).not.toContain('<table');
    expect(html).not.toContain(enService.portal.loading);
  });

  it('keeps the loaded rows beside the error and retry control', () => {
    for (const language of ['he', 'en'] as const) {
      const service = language === 'he' ? heService : enService;
      const html = renderView(language, viewProps({ data: SAMPLE, isError: true }));
      expect(html).toContain(service.portal.list.loadError);
      expect(html).toContain(`>${service.portal.list.retry}</button>`);
      expect(html).toContain('<bdi dir="ltr">10003</bdi>');
      expect(html).toContain('<bdi dir="ltr">10001</bdi>');
    }
  });

  it('has a refresh control and a new-ticket control with 44px-target classes, no focus or key hooks', () => {
    const html = renderView('en', viewProps({ data: SAMPLE }));
    expect(html).toContain(`>${enService.portal.list.refresh}</button>`);
    expect(html).toContain(`class="portal-button" href="/service/new"`);
    expect(html).not.toContain('autofocus');
    expect(html).not.toContain('autoFocus');
  });

  it('shows page controls only above 50 tickets, with the page position and real links', () => {
    const few = renderView('en', viewProps({ data: page([row(10001)], 50) }));
    expect(few).not.toContain('<nav');

    const many = page([row(10001)], 101, 2);
    const html = renderView('en', viewProps({ data: many, pageNumber: 2 }));
    expect(html).toContain(`<nav class="portal-pagination" aria-label="${enService.portal.list.pagination.label}"`);
    expect(html).toContain('Page 2 of 3');
    expect(html).toContain('href="/service"');
    expect(html).toContain('href="/service?page=3"');
    expect(html).toContain(enService.portal.list.pagination.previous);
    expect(html).toContain(enService.portal.list.pagination.next);

    const first = renderView('he', viewProps({ data: page([row(10001)], 101, 1), pageNumber: 1 }));
    expect(first).toContain('עמוד 1 מתוך 3');
    expect(first).not.toContain(heService.portal.list.pagination.previous);
    expect(first).toContain('href="/service?page=2"');

    const last = renderView('en', viewProps({ data: page([row(10001)], 101, 3), pageNumber: 3 }));
    expect(last).toContain('Page 3 of 3');
    expect(last).not.toContain(enService.portal.list.pagination.next);
  });

  it('says that a page was not available and which page is shown', () => {
    const en = renderView('en', viewProps({ data: SAMPLE, fallbackPage: 1 }));
    expect(en).toContain('That page is not available. Showing page 1.');
    expect(en).toContain('role="status"');
    const he = renderView('he', viewProps({ data: SAMPLE, fallbackPage: 1 }));
    expect(he).toContain(heService.portal.list.pageFallback.replace('{{page}}', '1'));
    expect(renderView('en', viewProps({ data: SAMPLE }))).not.toContain('That page is not available');
  });
});

describe('TicketListScreen markup (container with a filled cache)', () => {
  function renderScreen(language: PortalLanguage, location: string, data: TicketPage, pageNumber: number): string {
    const client = new QueryClient();
    client.setQueryData(ticketKeys.list(pageNumber), data);
    return renderToStaticMarkup(
      createElement(
        I18nextProvider,
        { i18n: i18nFor(language) },
        createElement(
          QueryClientProvider,
          { client },
          createElement(StaticRouter, { location, basename: '/service' }, createElement(TicketListScreen)),
        ),
      ),
    );
  }

  it('shows the cached rows for the page in the URL', () => {
    const html = renderScreen('en', '/service?page=2', page([row(10077)], 120, 2), 2);
    expect(html).toContain('<bdi dir="ltr">10077</bdi>');
    expect(html).toContain('Page 2 of 3');
  });

  it('uses page 1 for an invalid page parameter', () => {
    const html = renderScreen('en', '/service?page=x', page([row(10001)], 1, 1), 1);
    expect(html).toContain('<bdi dir="ltr">10001</bdi>');
  });

  it('shows loading when the cache is empty', () => {
    const html = renderToStaticMarkup(
      createElement(
        I18nextProvider,
        { i18n: i18nFor('he') },
        createElement(
          QueryClientProvider,
          { client: new QueryClient() },
          createElement(StaticRouter, { location: '/service', basename: '/service' }, createElement(TicketListScreen)),
        ),
      ),
    );
    expect(html).toContain(heService.portal.loading);
    expect(html).toContain('dir="rtl"');
  });
});

// --- search and status filters (task 30.23, R12.12) ------------------------------------------------

function filters(overrides: Partial<TicketFilters> = {}): TicketFilters {
  return { ...EMPTY_FILTERS, ...overrides };
}

describe('filtersFromParams', () => {
  const parse = (search: string) => filtersFromParams(new URLSearchParams(search));

  it('reads no filter from an address without filter parameters', () => {
    expect(parse('')).toEqual(EMPTY_FILTERS);
    expect(parse('?page=3')).toEqual(EMPTY_FILTERS);
  });

  it('reads every filter from the names the server uses', () => {
    expect(parse('?status=closed&category_id=abc&apartment=12&date_from=2024-03-01&date_to=2024-03-31&page=2')).toEqual({
      status: 'closed',
      categoryId: 'abc',
      apartment: '12',
      dateFrom: '2024-03-01',
      dateTo: '2024-03-31',
    });
  });

  it('trims the text values', () => {
    expect(parse('?apartment=%20%204%D7%91%20&category_id=%20x%20')).toMatchObject({ apartment: '4ב', categoryId: 'x' });
    expect(parse('?apartment=%20%20')).toEqual(EMPTY_FILTERS);
  });

  it('ignores a date that is not a real YYYY-MM-DD date and a status that is not one of the four', () => {
    expect(parse('?date_from=2024-02-30&date_to=03/05/2024&status=open')).toEqual(EMPTY_FILTERS);
    expect(parse('?date_from=2024-2-3')).toEqual(EMPTY_FILTERS);
    expect(parse('?date_from=2024-02-29').dateFrom).toBe('2024-02-29');
    expect(parse('?date_from=2023-02-29').dateFrom).toBe('');
  });

  it('uses the first known status of a repeated or comma-separated parameter', () => {
    expect(parse('?status=x&status=in_progress&status=closed').status).toBe('in_progress');
    expect(parse('?status=bogus,cancelled,received').status).toBe('cancelled');
  });

  it('leaves a start date after the end date for the server to reject', () => {
    expect(parse('?date_from=2024-05-01&date_to=2024-04-01')).toMatchObject({ dateFrom: '2024-05-01', dateTo: '2024-04-01' });
  });
});

describe('pageSearch with filters', () => {
  it('keeps the plain address for page 1 without filters and the old page links', () => {
    expect(pageSearch(1, EMPTY_FILTERS)).toBe('');
    expect(pageSearch(3, EMPTY_FILTERS)).toBe('?page=3');
  });

  it('writes the filters first and the page last, only above page 1', () => {
    const f = filters({ status: 'closed', categoryId: 'c1', apartment: '4ב', dateFrom: '2024-03-01', dateTo: '2024-03-31' });
    expect(pageSearch(1, f)).toBe(
      '?status=closed&category_id=c1&apartment=4%D7%91&date_from=2024-03-01&date_to=2024-03-31',
    );
    expect(pageSearch(2, filters({ status: 'received' }))).toBe('?status=received&page=2');
  });

  it('round-trips through filtersFromParams and keeps the filters when paging', () => {
    const f = filters({ status: 'cancelled', apartment: 'a&b=c', dateTo: '2025-01-01' });
    for (const page of [1, 2, 7]) {
      const search = pageSearch(page, f);
      const params = new URLSearchParams(search);
      expect(filtersFromParams(params)).toEqual(f);
      expect(parsePageParam(params.get('page')).page).toBe(page);
    }
  });

  it('leaves out blank filters and trims the apartment', () => {
    expect(pageSearch(1, filters({ apartment: '  ', categoryId: ' ' }))).toBe('');
    expect(pageSearch(1, filters({ apartment: ' 12 ' }))).toBe('?apartment=12');
  });
});

describe('filter helpers', () => {
  it('builds the request filters without blank values, so no filter is the empty object', () => {
    expect(filterQuery(EMPTY_FILTERS)).toEqual({});
    expect(filterQuery(filters({ apartment: ' 9 ', status: 'in_progress' }))).toEqual({ apartment: '9', status: 'in_progress' });
    expect(listQuery(2, filters({ dateFrom: '2024-01-01' }))).toEqual({ page: 2, dateFrom: '2024-01-01' });
    expect(listQuery(1, EMPTY_FILTERS)).toEqual({ page: 1 });
  });

  it('trims the typed text and knows when a filter is active', () => {
    expect(trimFilters(filters({ apartment: ' 5 ', categoryId: ' c ' }))).toEqual(filters({ apartment: '5', categoryId: 'c' }));
    expect(hasActiveFilters(EMPTY_FILTERS)).toBe(false);
    expect(hasActiveFilters(filters({ apartment: '   ' }))).toBe(false);
    for (const active of [{ status: 'closed' }, { categoryId: 'c' }, { apartment: '1' }, { dateFrom: '2024-01-01' }, { dateTo: '2024-01-01' }] as const) {
      expect(hasActiveFilters(filters(active))).toBe(true);
    }
  });

  it('compares filters by the request they send', () => {
    expect(sameFilters(filters({ apartment: '5' }), filters({ apartment: ' 5 ' }))).toBe(true);
    expect(sameFilters(EMPTY_FILTERS, filters({ status: 'closed' }))).toBe(false);
  });

  it('lists the four statuses after All, with the existing status texts', () => {
    expect(STATUS_OPTIONS.map((option) => option.value)).toEqual(['', 'received', 'in_progress', 'closed', 'cancelled']);
    expect(STATUS_OPTIONS.slice(1).map((option) => option.textKey)).toEqual([
      'status.received',
      'status.in_progress',
      'status.closed',
      'status.cancelled',
    ]);
    expect(enService.status.closed).toBe('Resolved');
    expect(heService.status.closed).toBe('טופלה');
  });

  it('names the categories in the current language', () => {
    const categories = [{ id: 'a', name_he: 'חשמל', name_en: 'Electric' }];
    expect(categoryOptions(categories, 'en')).toEqual([{ id: 'a', name: 'Electric' }]);
    expect(categoryOptions(categories, 'he')).toEqual([{ id: 'a', name: 'חשמל' }]);
    expect(categoryOptions([], 'en')).toEqual([]);
  });

  it('allows an apartment of 20 characters', () => {
    expect(APARTMENT_MAX_LENGTH).toBe(20);
  });
});

describe('filter errors and result announcements', () => {
  it('recognises only a 422 with a filter code', () => {
    expect(filterErrorCode(new PortalApiError(422, 'invalid_date_range'))).toBe('invalid_date_range');
    expect(filterErrorCode(new PortalApiError(422, 'invalid_filter'))).toBe('invalid_filter');
    expect(filterErrorCode(new PortalApiError(422, 'invalid_page'))).toBeNull();
    expect(filterErrorCode(new PortalApiError(500, 'invalid_filter'))).toBeNull();
    expect(filterErrorCode(new Error('x'))).toBeNull();
    expect(filterErrorCode(null)).toBeNull();
  });

  it('places the date error beside the dates and the filter error beside the other fields', () => {
    expect(filterErrorField('invalid_date_range')).toBe('dates');
    expect(filterErrorField('invalid_filter')).toBe('filters');
  });

  it('says how many tickets matched, or that none did', () => {
    expect(resultAnnouncement(0)).toEqual({ key: 'portal.list.filters.noMatches' });
    expect(resultAnnouncement(Number.NaN)).toEqual({ key: 'portal.list.filters.noMatches' });
    expect(resultAnnouncement(1)).toEqual({ key: 'portal.list.filters.found', count: 1 });
    expect(resultAnnouncement(120)).toEqual({ key: 'portal.list.filters.found', count: 120 });
  });

  it.each<[PortalLanguage, number, string]>([
    ['en', 1, 'Found 1 ticket.'],
    ['en', 2, 'Found 2 tickets.'],
    ['en', 7, 'Found 7 tickets.'],
    ['he', 1, 'נמצאה קריאה אחת.'],
    ['he', 2, 'נמצאו שתי קריאות.'],
    ['he', 7, 'נמצאו 7 קריאות.'],
  ])('writes the count text in %s for %i', (language, count, text) => {
    expect(createPortalI18n(language).t('portal.list.filters.found', { count })).toBe(text);
  });

  it('does not call a rejected filter a load failure', () => {
    expect(listViewState({ data: undefined, isError: true, filterError: true })).toEqual({
      content: 'none',
      rows: [],
      showError: false,
    });
    expect(listViewState({ data: undefined, isError: true })).toMatchObject({ showError: true });
  });
});

describe('list request', () => {
  it('sends page 1 alone without filters, as before', () => {
    expect(ticketListQueryString({ page: 1 })).toBe('?page=1');
  });

  it('adds the filters under the server names, encoded', () => {
    expect(
      ticketListQueryString({
        page: 2,
        status: 'closed',
        categoryId: '0b9f2c3e-1111-4222-8333-444455556666',
        apartment: '4ב',
        dateFrom: '2024-03-01',
        dateTo: '2024-03-31',
      }),
    ).toBe(
      '?page=2&status=closed&category_id=0b9f2c3e-1111-4222-8333-444455556666&apartment=4%D7%91&date_from=2024-03-01&date_to=2024-03-31',
    );
  });
});

describe('filter form markup', () => {
  const CATEGORIES = [
    { id: 'cat-1', name: 'Plumbing' },
    { id: 'cat-2', name: 'Electric' },
  ];

  it.each<[PortalLanguage]>([['en'], ['he']])('renders a labelled search form in %s', (language) => {
    const service = language === 'he' ? heService : enService;
    const html = renderView(language, viewProps({ data: SAMPLE, categories: CATEGORIES }));

    expect(html).toContain('role="search"');
    expect(html).toContain(`aria-label="${service.portal.list.filters.title}"`);
    expect(html.match(/<h1/g)).toHaveLength(1);

    // Two date inputs, an apartment input limited to 20 characters, two selects.
    expect(html.match(/type="date"/g)).toHaveLength(2);
    expect(html).toMatch(/<input[^>]*name="apartment"[^>]*maxLength="20"|<input[^>]*maxLength="20"[^>]*name="apartment"/);
    expect(html.match(/<select/g)).toHaveLength(2);

    // Every control has a visible label that points at it.
    for (const label of [
      service.portal.list.filters.dateFrom,
      service.portal.list.filters.dateTo,
      service.fields.apartment,
      service.portal.list.category,
      service.portal.list.status,
    ]) {
      expect(html).toMatch(new RegExp(`<label for="[^"]+">${label}</label>`));
    }
    const ids = [...html.matchAll(/ id="([^"]+)"/g)].map((match) => match[1]);
    expect(new Set(ids).size).toBe(ids.length);
    for (const target of html.matchAll(/<label for="([^"]+)"/g)) expect(ids).toContain(target[1]);

    // Category: All first, then the active categories; status: All, then the four statuses.
    expect(html).toMatch(new RegExp(`<option value=""( selected="")?>${service.portal.list.filters.allCategories}</option>`));
    expect(html.indexOf('Plumbing')).toBeGreaterThan(html.indexOf(service.portal.list.filters.allCategories));
    expect(html).toContain('<option value="cat-2">Electric</option>');
    expect(html).toMatch(new RegExp(`<option value=""( selected="")?>${service.portal.list.filters.allStatuses}</option>`));
    for (const status of STATUSES) expect(html).toContain(`<option value="${status}">${service.status[status]}</option>`);

    // Buttons with visible text.
    expect(html).toContain(`>${service.portal.list.filters.search}</button>`);
    expect(html).toContain(`>${service.portal.list.filters.clear}</button>`);
    expect(html).toContain('type="submit"');
  });

  it('shows the Resolved text for the closed status', () => {
    expect(renderView('en', viewProps({ data: SAMPLE }))).toContain('<option value="closed">Resolved</option>');
    expect(renderView('he', viewProps({ data: SAMPLE }))).toContain('<option value="closed">טופלה</option>');
  });

  it('shows the applied values in the controls', () => {
    const applied = filters({ status: 'closed', categoryId: 'cat-2', apartment: '4ב', dateFrom: '2024-03-01', dateTo: '2024-03-31' });
    const html = renderView('en', viewProps({ data: SAMPLE, filters: applied, categories: CATEGORIES }));
    expect(html).toContain('value="2024-03-01"');
    expect(html).toContain('value="2024-03-31"');
    expect(html).toContain('value="4ב"');
    expect(html).toMatch(/<option value="closed" selected="">Resolved<\/option>/);
    expect(html).toMatch(/<option value="cat-2" selected="">Electric<\/option>/);
  });

  it('keeps a category of the address that the configuration does not list selectable', () => {
    const html = renderView('en', viewProps({ data: SAMPLE, filters: filters({ categoryId: 'gone' }), categories: CATEGORIES }));
    expect(html).toMatch(new RegExp(`<option value="gone" selected="">${enService.portal.list.filters.selectedCategory}</option>`));
  });

  it('shows the date-range error beside both dates', () => {
    for (const language of ['en', 'he'] as const) {
      const service = language === 'he' ? heService : enService;
      const html = renderView(language, viewProps({ isError: true, filterError: 'invalid_date_range' }));
      expect(html).toContain(`${service.a11y.errorPrefix} ${service.errors.invalid_date_range}`);
      const dates = [...html.matchAll(/<input[^>]*type="date"[^>]*>/g)].map((match) => match[0]);
      expect(dates).toHaveLength(2);
      const errorId = /<p id="([^"]+)" class="portal-error portal-filter-error"/.exec(html)?.[1];
      expect(errorId).toBeDefined();
      for (const input of dates) {
        expect(input).toContain('aria-invalid="true"');
        expect(input).toContain(`aria-describedby="${errorId}"`);
      }
      expect(html).not.toContain(service.portal.list.loadError);
    }
  });

  it('shows the filter error beside the apartment, category and status fields, not the dates', () => {
    const html = renderView('en', viewProps({ isError: true, filterError: 'invalid_filter' }));
    expect(html).toContain(`${enService.a11y.errorPrefix} ${enService.errors.invalid_filter}`);
    const errorId = /<p id="([^"]+)" class="portal-error portal-filter-error"/.exec(html)?.[1];
    const described = html.match(new RegExp(`aria-describedby="${errorId}"`, 'g'));
    expect(described).toHaveLength(3);
    const dates = [...html.matchAll(/<input[^>]*type="date"[^>]*>/g)].map((match) => match[0]);
    for (const input of dates) expect(input).not.toContain('aria-invalid');
  });

  it('shows no error text without a rejected filter', () => {
    const html = renderView('en', viewProps({ data: SAMPLE }));
    expect(html).not.toContain('portal-filter-error');
    expect(html).not.toContain('aria-invalid');
  });

  it('says that nothing matched, apart from "no tickets yet", when filters are active', () => {
    for (const language of ['en', 'he'] as const) {
      const service = language === 'he' ? heService : enService;
      const filtered = renderView(language, viewProps({ data: page([], 0), filters: filters({ status: 'closed' }) }));
      expect(filtered).toContain(service.portal.list.filters.noMatches);
      expect(filtered).not.toContain(service.portal.list.empty);
      expect(filtered).not.toContain('<table');
      // The form stays, so the customer can change or clear the search.
      expect(filtered).toContain('role="search"');

      const plain = renderView(language, viewProps({ data: page([], 0) }));
      expect(plain).toContain(service.portal.list.empty);
      expect(plain).not.toContain(service.portal.list.filters.noMatches);
    }
  });

  it('keeps the filters in the page links', () => {
    const many = page([row(10001)], 120, 2);
    const html = renderView(
      'en',
      viewProps({ data: many, pageNumber: 2, filters: filters({ status: 'closed', apartment: '12' }) }),
    );
    expect(html).toContain('href="/service?status=closed&amp;apartment=12"');
    expect(html).toContain('href="/service?status=closed&amp;apartment=12&amp;page=3"');
  });
});

describe('TicketListScreen with filters in the address', () => {
  function renderFiltered(location: string, filterKey: Parameters<typeof ticketKeys.list>[1], data: TicketPage, pageNumber = 1): string {
    const client = new QueryClient();
    client.setQueryData(ticketKeys.list(pageNumber, filterKey), data);
    return renderToStaticMarkup(
      createElement(
        I18nextProvider,
        { i18n: i18nFor('en') },
        createElement(
          QueryClientProvider,
          { client },
          createElement(StaticRouter, { location, basename: '/service' }, createElement(TicketListScreen)),
        ),
      ),
    );
  }

  it('reads the filters from the address, shows the matching rows and puts the values in the form', () => {
    const html = renderFiltered('/service?status=closed&apartment=12&date_from=2024-03-01', {
      status: 'closed',
      apartment: '12',
      dateFrom: '2024-03-01',
    }, page([row(10055, 'closed')], 1));
    expect(html).toContain('<bdi dir="ltr">10055</bdi>');
    expect(html).toContain('value="2024-03-01"');
    expect(html).toContain('value="12"');
    expect(html).toMatch(/<option value="closed" selected="">Resolved<\/option>/);
  });

  it('shows the filtered empty message when the filtered list is empty', () => {
    const html = renderFiltered('/service?status=cancelled', { status: 'cancelled' }, page([], 0));
    expect(html).toContain(enService.portal.list.filters.noMatches);
    expect(html).not.toContain(enService.portal.list.empty);
  });

  it('keeps the filters in the next-page link', () => {
    const html = renderFiltered('/service?status=received', { status: 'received' }, page([row(10001)], 120, 1));
    expect(html).toContain('href="/service?status=received&amp;page=2"');
  });

  it('does not use the unfiltered cache entry for a filtered address', () => {
    const client = new QueryClient();
    client.setQueryData(ticketKeys.list(1), page([row(10099)], 1));
    const html = renderToStaticMarkup(
      createElement(
        I18nextProvider,
        { i18n: i18nFor('en') },
        createElement(
          QueryClientProvider,
          { client },
          createElement(StaticRouter, { location: '/service?status=closed', basename: '/service' }, createElement(TicketListScreen)),
        ),
      ),
    );
    expect(html).not.toContain('10099');
    expect(html).toContain(enService.portal.loading);
  });
});

// --- the collapsible search (task 30.38) -----------------------------------------------------------

describe('initialSearchOpen and searchToggleState', () => {
  const parse = (search: string) => filtersFromParams(new URLSearchParams(search));
  it('is closed by default and open when the address carries a filter', () => {
    expect(initialSearchOpen(parse(''))).toBe(false);
    expect(initialSearchOpen(parse('?page=2'))).toBe(false);
    expect(initialSearchOpen(parse('?status=closed'))).toBe(true);
    expect(initialSearchOpen(parse('?apartment=12'))).toBe(true);
    expect(initialSearchOpen(parse('?date_from=2024-03-01'))).toBe(true);
    expect(initialSearchOpen(parse('?category_id=c1'))).toBe(true);
  });
  it('shows the marker only while closed with filters active; closing does not touch the filters', () => {
    const active = filters({ status: 'closed' });
    expect(searchToggleState(false, EMPTY_FILTERS)).toEqual({ expanded: false, showMarker: false });
    expect(searchToggleState(false, active)).toEqual({ expanded: false, showMarker: true });
    expect(searchToggleState(true, active)).toEqual({ expanded: true, showMarker: false });
    expect(active).toEqual(filters({ status: 'closed' }));
  });
});

describe('TicketListView search toggle markup', () => {
  it.each<[PortalLanguage]>([['en'], ['he']])('closed state in %s: button with aria attributes and no search form', (language) => {
    const service = language === 'he' ? heService : enService;
    const html = renderView(language, viewProps({ data: SAMPLE, searchOpen: false }));
    const button = /<button[^>]*aria-controls="([^"]+)"[^>]*>([^<]*)<\/button>/.exec(html);
    expect(button).not.toBeNull();
    expect(button?.[0]).toContain('type="button"');
    expect(button?.[0]).toContain('aria-expanded="false"');
    expect(button?.[2]).toBe(service.portal.list.filters.toggle);
    expect(html).toContain(`id="${button?.[1]}"`);
    expect(html).not.toContain('role="search"');
    expect(html).toContain(service.portal.list.newTicket);
    expect(html).toContain(service.portal.list.refresh);
    expect(html).toContain('<table');
  });
  it.each<[PortalLanguage]>([['en'], ['he']])('closed with filters on in %s: the button text carries the marker', (language) => {
    const service = language === 'he' ? heService : enService;
    const html = renderView(language, viewProps({ data: SAMPLE, searchOpen: false, filters: filters({ status: 'closed' }) }));
    expect(html).toContain(`>${service.portal.list.filters.toggleActive}</button>`);
    expect(html).not.toContain('role="search"');
  });
  it.each<[PortalLanguage]>([['en'], ['he']])('open state in %s: expanded, section inside the controlled element, no marker', (language) => {
    const service = language === 'he' ? heService : enService;
    const html = renderView(language, viewProps({ data: SAMPLE, searchOpen: true, filters: filters({ status: 'closed' }) }));
    expect(html).toContain('aria-expanded="true"');
    expect(html).toContain(`>${service.portal.list.filters.toggle}</button>`);
    expect(html).not.toContain(service.portal.list.filters.toggleActive);
    expect(html).toContain('role="search"');
    expect(html).toContain(`aria-label="${service.portal.list.filters.title}"`);
  });
  it('the marker and toggle texts exist in both languages', () => {
    expect(enService.portal.list.filters.toggle).toBe('Search requests');
    expect(enService.portal.list.filters.toggleActive).toBe('Search requests (filters on)');
    expect(heService.portal.list.filters.toggle).toBe('חיפוש קריאות');
    expect(heService.portal.list.filters.toggleActive).toBe('חיפוש קריאות (מסננים פעילים)');
  });
});
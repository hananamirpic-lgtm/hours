// Tests of the apartment issue history (task 30.39, R33): the pure model, the request, and the markup of the
// Reports search and the ticket's Issue history dialog in English and Hebrew. No DOM and no testing library:
// `renderToStaticMarkup`. The containers hold queries and are not rendered here.
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { I18nextProvider } from 'react-i18next';
import { StaticRouter } from 'react-router-dom/server';
import { describe, expect, it } from 'vitest';
import { StaffApiError } from '../api/staff';
import {
  apartmentHistoryKeys,
  apartmentHistoryQueryString,
  type ApartmentHistoryPage,
  type ApartmentHistoryRow,
} from '../api/staffApartmentHistory';
import { createPortalI18n, type PortalLanguage } from '../portal/portalI18n';
import en from '@/i18n/locales/en/service.json';
import he from '@/i18n/locales/he/service.json';
import {
  APARTMENT_SEARCH_MAX,
  EMPTY_APARTMENT_DRAFT,
  apartmentSearchErrorKey,
  canSearch,
  effectiveDraft,
  historyPartsText,
  historySettlementText,
  issueHistoryErrorKey,
  reportsViewOf,
  searchFromParams,
  searchToParams,
  toHistoryQuery,
} from './apartmentHistoryModel';
import {
  ApartmentSearchView,
  IssueHistoryDialogView,
  historyDateText,
  type ApartmentSearchViewProps,
  type IssueHistoryState,
} from './apartmentHistoryView';
import { issueHistoryState } from './IssueHistoryDialog';

const LANGUAGES = ['en', 'he'] as const;
const texts = { en, he };
const LOCALITY = { id: 'l1', name_he: 'חיפה', name_en: 'Haifa' };

function row(number: number, extra: Partial<ApartmentHistoryRow> = {}): ApartmentHistoryRow {
  return {
    ticket_number: number,
    created_date: '2025-03-02',
    category: { id: 'c1', name_he: 'אינסטלציה', name_en: 'Plumbing' },
    status: 'in_progress',
    urgent: false,
    city: 'Haifa',
    locality: LOCALITY,
    apartment: '12',
    parts: [],
    ...extra,
  };
}

function page(items: ApartmentHistoryRow[], total = items.length, pageNumber = 1): ApartmentHistoryPage {
  return { items, page: pageNumber, page_size: 25, total };
}

function render(language: PortalLanguage, element: ReturnType<typeof createElement>): string {
  return renderToStaticMarkup(
    createElement(
      I18nextProvider,
      { i18n: createPortalI18n(language) },
      createElement(StaticRouter, { location: '/tickets/reports' }, element),
    ),
  );
}

function searchProps(overrides: Partial<ApartmentSearchViewProps> = {}): ApartmentSearchViewProps {
  return {
    language: 'en',
    settlements: [LOCALITY],
    draft: EMPTY_APARTMENT_DRAFT,
    onDraftChange: () => undefined,
    onSubmit: () => undefined,
    searched: false,
    result: null,
    busy: false,
    errorCode: null,
    onRetry: () => undefined,
    onPageChange: () => undefined,
    ...overrides,
  };
}

function dialog(language: PortalLanguage, state: IssueHistoryState, uiLanguage: 'en' | 'he' = language): string {
  return render(
    language,
    createElement(IssueHistoryDialogView, {
      idPrefix: 'ih',
      language: uiLanguage,
      state,
      onRetry: () => undefined,
      onClose: () => undefined,
    }),
  );
}

describe('the search model', () => {
  it('reads the view from the address and defaults to the ticket report', () => {
    expect(reportsViewOf(new URLSearchParams(''))).toBe('report');
    expect(reportsViewOf(new URLSearchParams('view=apartment'))).toBe('apartment');
    expect(reportsViewOf(new URLSearchParams('view=other'))).toBe('report');
  });

  it('needs an apartment and a settlement or a city before a request is sent', () => {
    expect(canSearch(EMPTY_APARTMENT_DRAFT)).toBe(false);
    expect(canSearch({ localityId: 'l1', city: '', apartment: '  ' })).toBe(false);
    expect(canSearch({ localityId: '', city: ' ', apartment: '12' })).toBe(false);
    expect(canSearch({ localityId: 'l1', city: '', apartment: '12' })).toBe(true);
    expect(canSearch({ localityId: '', city: 'Haifa', apartment: '12א' })).toBe(true);
  });

  it('keeps only the control that is on screen', () => {
    const draft = { localityId: 'l1', city: ' Haifa ', apartment: ' 12 ' };
    expect(effectiveDraft(draft, true)).toEqual({ localityId: 'l1', city: '', apartment: '12' });
    expect(effectiveDraft(draft, false)).toEqual({ localityId: '', city: 'Haifa', apartment: '12' });
  });

  it('keeps the search in the address and reads it back, a refresh included', () => {
    const applied = { localityId: 'l1', city: '', apartment: '12א', page: 3 };
    const params = searchToParams(applied);
    expect(params.toString()).toBe(`view=apartment&settlement=l1&apartment=${encodeURIComponent('12א')}&page=3`);
    expect(searchFromParams(params)).toEqual(applied);
    expect(searchToParams({ localityId: '', city: 'Haifa', apartment: '5', page: 1 }).toString()).toBe(
      'view=apartment&city=Haifa&apartment=5',
    );
  });

  it('reads a bad page as 1 and cuts the apartment at 20 characters', () => {
    for (const bad of ['0', '-2', 'x', '1.5', '']) {
      expect(searchFromParams(new URLSearchParams({ page: bad })).page).toBe(1);
    }
    const long = 'x'.repeat(40);
    expect(searchFromParams(new URLSearchParams({ apartment: long })).apartment).toHaveLength(APARTMENT_SEARCH_MAX);
  });

  it('builds the request, the settlement id winning over the city', () => {
    expect(toHistoryQuery({ localityId: '', city: '', apartment: '', page: 1 })).toBeNull();
    expect(toHistoryQuery({ localityId: 'l1', city: 'Haifa', apartment: ' 12 ', page: 2 })).toEqual({
      localityId: 'l1',
      apartment: '12',
      page: 2,
    });
    expect(toHistoryQuery({ localityId: '', city: ' Haifa ', apartment: '12', page: 1 })).toEqual({
      city: 'Haifa',
      apartment: '12',
      page: 1,
    });
    expect(apartmentHistoryQueryString({ localityId: 'l1', city: 'Haifa', apartment: '12', page: 2 })).toBe(
      '?locality_id=l1&apartment=12&page=2',
    );
    expect(apartmentHistoryQueryString({ city: 'Haifa', apartment: '12', page: 1 })).toBe('?city=Haifa&apartment=12&page=1');
  });

  it('keys the requests apart by the search and by the ticket number', () => {
    expect(apartmentHistoryKeys.ticket(10001)).not.toEqual(apartmentHistoryKeys.ticket(10002));
    expect(apartmentHistoryKeys.search({ city: 'a', apartment: '1', page: 1 })).not.toEqual(
      apartmentHistoryKeys.search({ city: 'a', apartment: '1', page: 2 }),
    );
  });

  it('maps the server codes to messages', () => {
    expect(apartmentSearchErrorKey('invalid_filter')).toBe('errors.invalid_filter');
    expect(apartmentSearchErrorKey('invalid_page')).toBe('errors.invalid_page');
    expect(apartmentSearchErrorKey('network')).toBe('management.reports.apartment.loadError');
    expect(issueHistoryErrorKey('ticket_not_found')).toBe('errors.ticket_not_found');
    expect(issueHistoryErrorKey('network')).toBe('management.ticket.issueHistory.loadError');
  });

  it('writes the parts, the settlement and the date of a row', () => {
    const parts = [
      { id: 'p1', name_he: 'ברז', name_en: 'Tap' },
      { id: 'p2', name_he: 'צינור', name_en: 'Pipe' },
    ];
    expect(historyPartsText(row(1, { parts }), 'en')).toBe('Tap, Pipe');
    expect(historyPartsText(row(1, { parts }), 'he')).toBe('ברז, צינור');
    expect(historyPartsText(row(1), 'en')).toBe('\u2014');
    expect(historySettlementText(row(1), 'he')).toBe('חיפה');
    expect(historySettlementText(row(1, { locality: null, city: 'Old town' }), 'en')).toBe('Old town');
    expect(historyDateText('2025-03-02')).toBe('2025-03-02');
  });

  it('turns query facts into the dialog state', () => {
    expect(issueHistoryState(undefined, null, false)).toEqual({ kind: 'loading' });
    expect(issueHistoryState([], null, false)).toEqual({ kind: 'ready', rows: [] });
    expect(issueHistoryState(undefined, new StaffApiError('ticket_not_found'), true)).toEqual({
      kind: 'error',
      code: 'ticket_not_found',
    });
    expect(issueHistoryState(undefined, new Error('x'), true)).toEqual({ kind: 'error', code: 'generic' });
  });
});

describe('ApartmentSearchView', () => {
  it.each(LANGUAGES)('labels a settlement select and a 20-character apartment field in %s', (language) => {
    const html = render(language, createElement(ApartmentSearchView, searchProps({ language })));
    const t = texts[language].management.reports.apartment;
    expect(html).toContain(t.title);
    expect(html).toContain(t.search);
    expect(html).toMatch(/<label[^>]*for="[^"]*-settlement"[^>]*>/);
    expect(html).toContain(t.settlementChoose);
    expect(html).toContain(language === 'he' ? 'חיפה' : 'Haifa');
    expect(html).toMatch(/<input[^>]*maxLength="20"/i);
    expect(html).not.toContain('class="table"');
  });

  it('uses a free-text city field when there is no settlement list', () => {
    const html = render('en', createElement(ApartmentSearchView, searchProps({ settlements: [] })));
    expect(html).toContain('Settlement (city)');
    expect(html).not.toContain('<select');
  });

  it.each(LANGUAGES)('shows the table with links, text for urgent and the parts in %s', (language) => {
    const rows = [
      row(10002, { urgent: true, parts: [{ id: 'p1', name_he: 'ברז', name_en: 'Tap' }], status: 'closed' }),
      row(10001, { locality: null, city: 'Old town', apartment: '12א' }),
    ];
    const html = render(language, createElement(ApartmentSearchView, searchProps({ language, searched: true, result: page(rows) })));
    expect(html).toContain('href="/tickets/list/10002"');
    expect(html).toContain('href="/tickets/list/10001"');
    expect(html).toContain('2025-03-02');
    expect(html).toContain(language === 'he' ? 'אינסטלציה' : 'Plumbing');
    expect(html).toContain(language === 'he' ? 'ברז' : 'Tap');
    expect(html).toContain(texts[language].management.tickets.sos);
    expect(html).toContain(texts[language].status.closed);
    expect(html).toContain('Old town');
    expect(html).toContain('12א');
    expect(html).not.toMatch(/\{\{|management\./);
  });

  it.each(LANGUAGES)('shows the empty-result message in %s', (language) => {
    const html = render(language, createElement(ApartmentSearchView, searchProps({ language, searched: true, result: page([]) })));
    expect(html).toContain(texts[language].management.reports.apartment.empty);
    expect(html).not.toContain('<table');
  });

  it('pages: the second page enables Previous and the last page disables Next', () => {
    const second = render('en', createElement(ApartmentSearchView, searchProps({ searched: true, result: page([row(10001)], 26, 2) })));
    expect(second).toMatch(/<button[^>]*>Previous<\/button>/);
    expect(second).not.toMatch(/<button[^>]*disabled=""[^>]*>Previous<\/button>/);
    expect(second).toMatch(/<button[^>]*disabled=""[^>]*>Next<\/button>/);
  });

  it.each(LANGUAGES)('shows a filter error beside the fields, with no retry, in %s', (language) => {
    const html = render(language, createElement(ApartmentSearchView, searchProps({ language, errorCode: 'invalid_filter' })));
    expect(html).toContain(texts[language].errors.invalid_filter);
    expect(html).toContain('aria-invalid="true"');
    expect(html).not.toContain(texts[language].management.common.retry);
  });

  it.each(LANGUAGES)('shows a load error with retry in %s', (language) => {
    const html = render(language, createElement(ApartmentSearchView, searchProps({ language, searched: true, errorCode: 'network' })));
    expect(html).toContain(texts[language].management.reports.apartment.loadError);
    expect(html).toContain(texts[language].management.common.retry);
  });

  it('shows the loading state before the first answer', () => {
    const html = render('en', createElement(ApartmentSearchView, searchProps({ searched: true, busy: true })));
    expect(html).toContain('Loading');
  });
});

describe('IssueHistoryDialogView', () => {
  it.each(LANGUAGES)('is a labelled modal dialog with a Close button in %s', (language) => {
    const html = dialog(language, { kind: 'loading' });
    const t = texts[language].management.ticket.issueHistory;
    expect(html).toContain('role="dialog"');
    expect(html).toContain('aria-modal="true"');
    expect(html).toContain('aria-labelledby="ih-title"');
    expect(html).toContain(`id="ih-title"`);
    expect(html).toContain(t.title);
    expect(html).toContain(t.close);
    expect(html).toContain('id="ih-close"');
  });

  it.each(LANGUAGES)('lists the other tickets with links in %s', (language) => {
    const html = dialog(language, { kind: 'ready', rows: [row(10003), row(10001, { urgent: true })] });
    expect(html).toContain('href="/tickets/list/10003"');
    expect(html).toContain('href="/tickets/list/10001"');
    expect(html).toContain(texts[language].management.tickets.columns.apartment);
    expect(html).not.toContain(texts[language].management.ticket.issueHistory.empty);
  });

  it.each(LANGUAGES)('shows the empty state in %s', (language) => {
    const html = dialog(language, { kind: 'ready', rows: [] });
    expect(html).toContain(texts[language].management.ticket.issueHistory.empty);
    expect(html).not.toContain('<table');
  });

  it.each(LANGUAGES)('shows an error with retry in %s', (language) => {
    const html = dialog(language, { kind: 'error', code: 'network' });
    expect(html).toContain(texts[language].management.ticket.issueHistory.loadError);
    expect(html).toContain(texts[language].management.common.retry);
    expect(html).toContain('role="alert"');
  });

  it('names the empty state in both languages as the task asks', () => {
    expect(en.management.ticket.issueHistory.empty).toBe('No other tickets for this apartment');
    expect(he.management.ticket.issueHistory.empty).toBe('אין קריאות נוספות לדירה זו');
    expect(en.management.ticket.issueHistory.button).toBe('Issue history');
    expect(he.management.ticket.issueHistory.button).toBe('היסטוריית תקלות');
    expect(en.management.reports.apartment.title).toBe('Apartment history');
    expect(he.management.reports.apartment.title).toBe('היסטוריית דירה');
  });
});

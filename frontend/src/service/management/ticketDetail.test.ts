// Tests of the management ticket detail page (task 24.4): the pure model, and the markup of the
// presentational sections in both languages. No DOM and no testing library: `renderToStaticMarkup`.
import i18next, { type i18n as I18nInstance } from 'i18next';
import { createElement, type ReactElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { I18nextProvider } from 'react-i18next';
import { describe, expect, it } from 'vitest';
import en from '@/i18n/locales/en/service.json';
import he from '@/i18n/locales/he/service.json';
import { StaffApiError } from '../api/staff';
import type { StaffHistoryEntry, StaffTicketDetail, TicketStatus } from '../api/staffTypes';
import {
  CANCEL_REASON_MAX,
  cancelFailureOf,
  cancelStatusBody,
  canStaffCancel,
  entryAuthorKey,
  isCancellationEntry,
  localFailure,
  reasonErrorKey,
  validateReason,
} from './cancelModel';
import { CancelDialogView, cancelDialogIds, type CancelDialogViewProps } from './cancelSections';
import {
  actionKey,
  addFormValues,
  allowedTargets,
  buildDetailRows,
  categoryName,
  codeOf,
  editFormValues,
  entryFailureOf,
  entryTimes,
  errorKeyOf,
  formatJerusalemMinute,
  instantMs,
  isApproval,
  languageOf,
  parseTicketNumber,
  photoView,
  screenState,
  sortHistory,
  statusChangeBody,
  statusFailureOf,
  withEntry,
} from './ticketDetailModel';
import {
  AssignedTechnicianEditor,
  HistoryEntryFormView,
  HistorySection,
  PartsReplacedSection,
  PhotoSection,
  StatusActions,
  TicketFields,
} from './ticketDetailSections';

const locales = { en, he };

// --- fixtures --------------------------------------------------------------------------------------

function entryOf(overrides: Partial<StaffHistoryEntry> = {}): StaffHistoryEntry {
  return {
    id: 'e1',
    entry_text: 'Replaced the washer',
    technician_name: 'Dana',
    created_at: '2025-07-01T09:05:00Z',
    edited_at: null,
    ...overrides,
  };
}

function ticketOf(overrides: Partial<StaffTicketDetail> = {}): StaffTicketDetail {
  return {
    ticket_number: 12345,
    created_at: '2025-07-01T09:05:00Z',
    customer_name: 'Ruth Levi',
    city: 'Haifa',
    apartment: '12',
    category: { id: 'c1', name_he: 'דליפה / סתימה', name_en: 'Leak or Blockage' },
    status: 'received',
    assigned_technician_name: '',
    urgent: false,
    phone: '0501234567',
    description: 'The tap leaks',
    has_photo: false,
    history: [],
    updated_at: '2025-07-01T09:05:00Z',
    ...overrides,
  };
}

function instanceFor(language: 'he' | 'en'): I18nInstance {
  const instance = i18next.createInstance();
  void instance.init({
    resources: { he: { service: he }, en: { service: en } },
    lng: language,
    defaultNS: 'service',
    ns: ['service'],
    interpolation: { escapeValue: false },
    initAsync: false,
    react: { useSuspense: false },
  });
  return instance;
}

function render(language: 'he' | 'en', element: ReactElement): string {
  return renderToStaticMarkup(createElement(I18nextProvider, { i18n: instanceFor(language) }, element));
}

/** A translation key that was not found is rendered as the key itself. */
function expectNoMissingKeys(markup: string): void {
  expect(markup).not.toMatch(/\b(management|errors|a11y|status)\.[a-zA-Z_.]+/);
}

const LANGUAGES = ['he', 'en'] as const;
const noop = (): void => undefined;

// --- the model -------------------------------------------------------------------------------------

describe('parseTicketNumber', () => {
  it('accepts 5 digits from 10000 to 99999 and nothing else', () => {
    expect(parseTicketNumber('10000')).toBe(10000);
    expect(parseTicketNumber('99999')).toBe(99999);
    for (const bad of ['09999', '9999', '100000', '1234a', ' 12345', '+12345', '12345.0', '', undefined, null]) {
      expect(parseTicketNumber(bad)).toBeNull();
    }
  });
});

describe('formatJerusalemMinute (R16.1)', () => {
  it('shows the Asia/Jerusalem wall clock to the minute, in summer and winter time', () => {
    expect(formatJerusalemMinute('2025-07-01T09:05:30Z')).toBe('01/07/2025 12:05');
    expect(formatJerusalemMinute('2025-01-15T09:05:00Z')).toBe('15/01/2025 11:05');
  });

  it('crosses midnight and shows 00 for the hour, not 24', () => {
    expect(formatJerusalemMinute('2025-01-15T22:30:00Z')).toBe('16/01/2025 00:30');
  });

  it('reads an instant with an offset and one with no zone (UTC)', () => {
    expect(formatJerusalemMinute('2025-07-01T12:05:00+03:00')).toBe('01/07/2025 12:05');
    expect(formatJerusalemMinute('2025-07-01T09:05:00')).toBe('01/07/2025 12:05');
    expect(formatJerusalemMinute('2025-07-01T09:05:00.123456')).toBe('01/07/2025 12:05');
  });

  it('returns text that is not an instant unchanged', () => {
    expect(formatJerusalemMinute('not a time')).toBe('not a time');
    expect(Number.isNaN(instantMs('not a time'))).toBe(true);
  });
});

describe('language and names', () => {
  it('reads the language', () => {
    expect(languageOf('en')).toBe('en');
    expect(languageOf('en-US')).toBe('en');
    expect(languageOf('he')).toBe('he');
    expect(languageOf(undefined)).toBe('he');
  });

  it('names the category in the current language, falling back to the other', () => {
    const category = { name_he: 'דליפה', name_en: 'Leak' };
    expect(categoryName(category, 'he')).toBe('דליפה');
    expect(categoryName(category, 'en')).toBe('Leak');
    expect(categoryName({ name_he: 'דליפה', name_en: ' ' }, 'en')).toBe('דליפה');
  });
});

describe('buildDetailRows (R16.1)', () => {
  it('lists every field in reading order and leaves out SOS when the ticket is not urgent', () => {
    const rows = buildDetailRows(ticketOf(), 'en');
    expect(rows.map((row) => row.key)).toEqual([
      'number',
      'status',
      'customer',
      'phone',
      'city',
      'apartment',
      'category',
      'description',
      'created',
    ]);
    expect(rows.find((row) => row.key === 'created')?.text).toBe('01/07/2025 12:05');
    expect(rows.find((row) => row.key === 'category')?.text).toBe('Leak or Blockage');
    expect(rows.find((row) => row.key === 'customer')?.text).toBe('Ruth Levi');
  });

  it('adds the SOS row, after the status, only when the urgent flag is set', () => {
    const rows = buildDetailRows(ticketOf({ urgent: true }), 'he');
    expect(rows.map((row) => row.key).slice(0, 3)).toEqual(['number', 'status', 'sos']);
  });
});

describe('status actions (R15.9, R15.11)', () => {
  it('offers only the targets Requirement 14 allows staff', () => {
    expect(allowedTargets('received')).toEqual(['in_progress']);
    expect(allowedTargets('in_progress')).toEqual(['closed']);
    expect(allowedTargets('closed')).toEqual(['in_progress']);
    expect(allowedTargets('cancelled')).toEqual([]);
  });

  it('names each allowed move and none of the others', () => {
    expect(actionKey('received', 'in_progress')).toBe('management.tickets.actions.toInProgress');
    expect(actionKey('in_progress', 'closed')).toBe('management.tickets.actions.close');
    expect(actionKey('closed', 'in_progress')).toBe('management.tickets.actions.reopen');
    expect(actionKey('received', 'closed')).toBeNull();
    expect(actionKey('received', 'cancelled')).toBeNull();
    expect(actionKey('cancelled', 'in_progress')).toBeNull();
  });

  it('sends the displayed status as the expected status', () => {
    expect(statusChangeBody('in_progress', 'closed', '')).toEqual({ expected_status: 'in_progress', target_status: 'closed' });
  });

  it('sends the trimmed technician name only on the approval step', () => {
    expect(isApproval('received', 'in_progress')).toBe(true);
    expect(isApproval('closed', 'in_progress')).toBe(false);
    expect(statusChangeBody('received', 'in_progress', '  Dana ')).toEqual({
      expected_status: 'received',
      target_status: 'in_progress',
      assigned_technician_name: 'Dana',
    });
    expect(statusChangeBody('received', 'in_progress', '   ')).toEqual({ expected_status: 'received', target_status: 'in_progress' });
    expect(statusChangeBody('closed', 'in_progress', 'Dana')).toEqual({ expected_status: 'closed', target_status: 'in_progress' });
  });

  it('keeps the name of the failed action, so a reload that changes the status cannot lose it (R15.10)', () => {
    const failure = statusFailureOf('in_progress', 'closed', new StaffApiError('ticket_status_changed'));
    expect(failure).toEqual({ actionKey: 'management.tickets.actions.close', code: 'ticket_status_changed' });
    expect(statusFailureOf('received', 'in_progress', new TypeError('x')).code).toBe('generic');
  });
});

describe('error codes', () => {
  it('maps a known code to its text key and anything else to the generic text', () => {
    expect(errorKeyOf('invalid_history_text')).toBe('errors.invalid_history_text');
    expect(errorKeyOf('network')).toBe('errors.generic');
    expect(errorKeyOf('something_new')).toBe('errors.generic');
    expect(codeOf(new StaffApiError('ticket_not_found'))).toBe('ticket_not_found');
    expect(codeOf(new Error('x'))).toBe('generic');
  });
});

describe('history (R16.4, R16.6, R16.9)', () => {
  it('prefills the add form with the acting username and the edit form with the stored values', () => {
    expect(addFormValues('avi')).toEqual({ entry_text: '', technician_name: 'avi' });
    expect(addFormValues(undefined)).toEqual({ entry_text: '', technician_name: '' });
    expect(editFormValues(entryOf())).toEqual({ entry_text: 'Replaced the washer', technician_name: 'Dana' });
  });

  it('sorts oldest first and keeps the given order for equal times', () => {
    const a = entryOf({ id: 'a', created_at: '2025-07-02T10:00:00Z' });
    const b = entryOf({ id: 'b', created_at: '2025-07-01T10:00:00Z' });
    const c = entryOf({ id: 'c', created_at: '2025-07-01T10:00:00Z' });
    expect(sortHistory([a, b, c]).map((entry) => entry.id)).toEqual(['b', 'c', 'a']);
  });

  it('adds a new entry and replaces an existing one by id', () => {
    const first = entryOf({ id: 'a', created_at: '2025-07-01T10:00:00Z' });
    const ticket = ticketOf({ history: [first] });
    const second = entryOf({ id: 'b', created_at: '2025-07-03T10:00:00Z' });
    const added = withEntry(ticket, second);
    expect(added.history.map((entry) => entry.id)).toEqual(['a', 'b']);
    const edited = withEntry(added, { ...first, entry_text: 'new', edited_at: '2025-07-04T10:00:00Z' });
    expect(edited.history).toHaveLength(2);
    expect(edited.history[0]?.entry_text).toBe('new');
    expect(ticket.history).toHaveLength(1);
  });

  it('shows the last-edited time only for an edited entry', () => {
    expect(entryTimes(entryOf()).edited).toBeNull();
    expect(entryTimes(entryOf({ edited_at: '2025-07-01T10:30:00Z' }))).toEqual({
      created: '01/07/2025 12:05',
      edited: '01/07/2025 13:30',
    });
  });

  it('splits a 422 into one code per failing field', () => {
    const both = entryFailureOf(
      new StaffApiError('invalid_history_text', { entry_text: 'invalid_history_text', technician_name: 'invalid_technician_name' }),
    );
    expect(both).toEqual({
      fields: { entry_text: 'invalid_history_text', technician_name: 'invalid_technician_name' },
      code: null,
    });
    const one = entryFailureOf(new StaffApiError('invalid_technician_name', { technician_name: 'invalid_technician_name' }));
    expect(one.fields).toEqual({ technician_name: 'invalid_technician_name' });
  });

  it('gives a form-level code when no form field failed', () => {
    expect(entryFailureOf(new StaffApiError('ticket_not_found'))).toEqual({ fields: {}, code: 'ticket_not_found' });
    expect(entryFailureOf(new StaffApiError('history_entry_not_found', { other: 'x' })).code).toBe('history_entry_not_found');
    expect(entryFailureOf(new TypeError('offline'))).toEqual({ fields: {}, code: 'generic' });
  });
});

describe('photoView (R16.1)', () => {
  it('shows nothing when the ticket has no photo, whatever else is set', () => {
    expect(photoView({ hasPhoto: false, status: 'pending', error: null, url: null })).toEqual({ kind: 'none' });
    expect(photoView({ hasPhoto: false, status: 'error', error: new StaffApiError('x'), url: 'blob:x' })).toEqual({ kind: 'none' });
  });

  it('loads, shows, and offers a retry only where retrying can help', () => {
    expect(photoView({ hasPhoto: true, status: 'pending', error: null, url: null })).toEqual({ kind: 'loading' });
    expect(photoView({ hasPhoto: true, status: 'success', error: null, url: null })).toEqual({ kind: 'loading' });
    expect(photoView({ hasPhoto: true, status: 'success', error: null, url: 'blob:x' })).toEqual({ kind: 'ready', url: 'blob:x' });
    expect(photoView({ hasPhoto: true, status: 'error', error: new StaffApiError('network'), url: null })).toEqual({
      kind: 'error',
      code: 'network',
      retryable: true,
    });
    expect(photoView({ hasPhoto: true, status: 'error', error: new StaffApiError('ticket_not_found'), url: null })).toMatchObject({
      retryable: false,
    });
  });
});

describe('screenState', () => {
  it('covers loading, error, not found, ready and a failed reload', () => {
    expect(screenState({ numberValid: false, hasData: false, error: null })).toEqual({ kind: 'not-found' });
    expect(screenState({ numberValid: true, hasData: false, error: new StaffApiError('ticket_not_found') })).toEqual({ kind: 'not-found' });
    expect(screenState({ numberValid: true, hasData: false, error: null })).toEqual({ kind: 'loading' });
    expect(screenState({ numberValid: true, hasData: false, error: new StaffApiError('network') })).toEqual({ kind: 'error', code: 'network' });
    expect(screenState({ numberValid: true, hasData: true, error: null })).toEqual({ kind: 'ready', staleErrorCode: null });
    expect(screenState({ numberValid: true, hasData: true, error: new StaffApiError('network') })).toEqual({
      kind: 'ready',
      staleErrorCode: 'network',
    });
  });
});

// --- the markup ------------------------------------------------------------------------------------

describe('TicketFields markup', () => {
  it.each(LANGUAGES)('shows every field with its label in %s', (language) => {
    const markup = render(language, createElement(TicketFields, { ticket: ticketOf({ urgent: true }), language }));
    expectNoMissingKeys(markup);
    for (const text of ['12345', 'Ruth Levi', '0501234567', 'Haifa', '12', 'The tap leaks', '01/07/2025 12:05']) {
      expect(markup).toContain(text);
    }
    expect(markup).toContain(language === 'en' ? 'Leak or Blockage' : 'דליפה / סתימה');
    expect(markup).toContain(language === 'en' ? en.management.tickets.sos : he.management.tickets.sos);
    expect(markup).toContain(language === 'en' ? en.status.received : he.status.received);
  });

  it('shows no SOS indicator for a ticket that is not urgent', () => {
    const markup = render('en', createElement(TicketFields, { ticket: ticketOf(), language: 'en' }));
    expect(markup).not.toContain('SOS');
  });

  it('shows markup typed by a user literally and keeps line breaks (R9.13)', () => {
    const ticket = ticketOf({
      city: '<b>x</b>',
      apartment: '<script>alert(1)</script>',
      description: '<img src=x onerror=alert(1)>\nsecond line',
    });
    const markup = render('en', createElement(TicketFields, { ticket, language: 'en' }));
    expect(markup).not.toContain('<b>x</b>');
    expect(markup).not.toContain('<script>');
    expect(markup).not.toContain('<img src=x');
    expect(markup).toContain('&lt;b&gt;x&lt;/b&gt;');
    expect(markup).toContain('&lt;script&gt;');
    expect(markup).toContain('second line');
    expect(markup).toContain('ticket-detail-description');
  });

  it('shows the no-description text for an empty description', () => {
    const markup = render('en', createElement(TicketFields, { ticket: ticketOf({ description: '  ' }), language: 'en' }));
    expect(markup).toContain(en.management.ticket.noDescription);
  });
});

describe('PhotoSection markup (R16.1)', () => {
  const props = { ticketNumber: 12345, categoryLabel: 'Leak or Blockage', onRetry: noop };

  it('renders nothing for a ticket without a photo: no preview, no placeholder', () => {
    expect(render('en', createElement(PhotoSection, { ...props, view: { kind: 'none' } }))).toBe('');
  });

  it.each(LANGUAGES)('renders a preview that opens the stored photo, with a text alternative, in %s', (language) => {
    const markup = render(language, createElement(PhotoSection, { ...props, view: { kind: 'ready', url: 'blob:abc' } }));
    expectNoMissingKeys(markup);
    expect(markup).toContain('<a ');
    expect(markup).toContain('href="blob:abc"');
    expect(markup).toContain('target="_blank"');
    expect(markup).toContain('rel="noopener noreferrer"');
    expect(markup).toContain('src="blob:abc"');
    expect(markup).toMatch(/alt="[^"]*12345[^"]*"/);
  });

  it('renders no image while loading or after an error, and a retry control only when it can help', () => {
    const loading = render('en', createElement(PhotoSection, { ...props, view: { kind: 'loading' } }));
    expect(loading).not.toContain('<img');
    const failed = render('en', createElement(PhotoSection, { ...props, view: { kind: 'error', code: 'network', retryable: true } }));
    expect(failed).not.toContain('<img');
    expect(failed).toContain(en.management.common.retry);
    const gone = render('en', createElement(PhotoSection, { ...props, view: { kind: 'error', code: 'ticket_not_found', retryable: false } }));
    expect(gone).not.toContain(en.management.common.retry);
  });
});

describe('StatusActions markup', () => {
  function actions(status: TicketStatus, extra: Record<string, unknown> = {}): string {
    return render(
      'en',
      createElement(StatusActions, {
        ticketNumber: 12345,
        status,
        pending: null,
        technicianName: '',
        onTechnicianNameChange: noop,
        onChange: noop,
        failure: null,
        ...extra,
      }),
    );
  }

  it('offers the approval step with the optional technician name for a received ticket', () => {
    const markup = actions('received');
    expect(markup).toContain(en.management.tickets.actions.toInProgress);
    expect(markup).toContain(en.management.ticket.statusSection.technicianOnApproval);
    expect(markup).toMatch(/<label[^>]*for="[^"]+-name"/);
    expect(markup.match(/<button/g)).toHaveLength(1);
  });

  it('offers close for an in-progress ticket and reopen for a closed one, with no name field', () => {
    const inProgress = actions('in_progress');
    expect(inProgress).toContain(en.management.tickets.actions.close);
    expect(inProgress).not.toContain('<input');
    const closed = actions('closed');
    expect(closed).toContain(en.management.tickets.actions.reopen);
    expect(closed).not.toContain('<input');
  });

  it('offers no action for a cancelled ticket (R15.11)', () => {
    const markup = actions('cancelled');
    expect(markup).not.toContain('<button');
    expect(markup).toContain(en.management.tickets.actions.none);
  });

  it('disables the controls while a change is in flight', () => {
    expect(actions('in_progress', { pending: 'closed' })).toMatch(/<button[^>]*disabled/);
  });

  it.each(LANGUAGES)('names the failed action and the reason after a failure, in %s', (language) => {
    const failure = statusFailureOf('in_progress', 'closed', new StaffApiError('ticket_status_changed'));
    const markup = render(
      language,
      createElement(StatusActions, {
        ticketNumber: 12345,
        status: 'closed',
        pending: null,
        technicianName: '',
        onTechnicianNameChange: noop,
        onChange: noop,
        failure,
      }),
    );
    expectNoMissingKeys(markup);
    expect(markup).toContain('role="alert"');
    expect(markup).toContain(language === 'en' ? en.management.tickets.actions.close : he.management.tickets.actions.close);
    expect(markup).toContain(language === 'en' ? en.errors.ticket_status_changed : he.errors.ticket_status_changed);
  });
});

describe('StatusActions live region and heading (R29.4, R23.12)', () => {
  const base = {
    ticketNumber: 12345,
    status: 'closed' as TicketStatus,
    pending: null,
    technicianName: '',
    onTechnicianNameChange: noop,
    onChange: noop,
    failure: null,
  };

  it.each(LANGUAGES)('announces the success message in a polite live region and makes the heading focusable, in %s', (language) => {
    const message = locales[language].management.ticket.resolve.success.replace('{{number}}', '12345');
    const markup = render(language, createElement(StatusActions, { ...base, notice: message }));
    expectNoMissingKeys(markup);
    expect(markup).toMatch(/<div[^>]*role="status"[^>]*aria-live="polite"[^>]*>/);
    expect(markup).toContain(message);
    expect(markup).toMatch(/<h2[^>]*tabindex="-1"/);
  });

  it('keeps an empty live region while there is no message, and none when the page gives no notice prop', () => {
    const empty = render('en', createElement(StatusActions, { ...base, notice: null }));
    expect(empty).toMatch(/<div[^>]*role="status"[^>]*><\/div>/);
    expect(empty).not.toContain('feedback--success');
    expect(render('en', createElement(StatusActions, base))).not.toContain('role="status"');
  });
});

describe('PartsReplacedSection markup (R29.7)', () => {
  const replaced = [
    { id: 'p1', name_he: 'אטם', name_en: 'Washer' },
    { id: 'p2', name_he: 'ברז', name_en: 'Tap' },
  ];

  it.each(LANGUAGES)('lists the replaced parts in the current language under its heading, in %s', (language) => {
    const markup = render(language, createElement(PartsReplacedSection, { parts: replaced, language }));
    expectNoMissingKeys(markup);
    expect(markup).toContain(locales[language].management.ticket.partsReplaced.heading);
    const names = language === 'en' ? ['Washer', 'Tap'] : ['אטם', 'ברז'];
    expect(markup.indexOf(names[0] ?? '')).toBeGreaterThan(-1);
    expect(markup.indexOf(names[0] ?? '')).toBeLessThan(markup.indexOf(names[1] ?? ''));
    expect(markup).toMatch(/<section[^>]*aria-labelledby="([^"]+)"/);
  });

  it('shows nothing for a ticket with no replaced part, absent or empty', () => {
    expect(render('en', createElement(PartsReplacedSection, { parts: undefined, language: 'en' }))).toBe('');
    expect(render('en', createElement(PartsReplacedSection, { parts: [], language: 'en' }))).toBe('');
  });

  it('shows a part name as plain text', () => {
    const markup = render(
      'en',
      createElement(PartsReplacedSection, { parts: [{ id: 'p9', name_he: '<b>x</b>', name_en: '<img src=x onerror=alert(1)>' }], language: 'en' }),
    );
    expect(markup).not.toContain('<img');
    expect(markup).toContain('&lt;img src=x onerror=alert(1)&gt;');
  });
});

describe('AssignedTechnicianEditor markup', () => {
  it.each(LANGUAGES)('labels the field, keeps the typed value and ties the error to it, in %s', (language) => {
    const markup = render(
      language,
      createElement(AssignedTechnicianEditor, {
        value: 'x'.repeat(101),
        saving: false,
        errorCode: 'invalid_assigned_technician_name',
        saved: false,
        onChange: noop,
        onSave: noop,
      }),
    );
    expectNoMissingKeys(markup);
    expect(markup).toMatch(/<label[^>]*for="([^"]+)-input"/);
    expect(markup).toContain(`value="${'x'.repeat(101)}"`);
    expect(markup).toContain('aria-invalid="true"');
    const describedBy = /aria-describedby="([^"]+)"/.exec(markup)?.[1] ?? '';
    for (const id of describedBy.split(' ')) expect(markup).toContain(`id="${id}"`);
  });

  it('shows the saved confirmation only when there is no error', () => {
    const base = { value: 'Dana', saving: false, onChange: noop, onSave: noop };
    expect(render('en', createElement(AssignedTechnicianEditor, { ...base, errorCode: null, saved: true }))).toContain(
      en.management.ticket.assigned.saved,
    );
    expect(render('en', createElement(AssignedTechnicianEditor, { ...base, errorCode: null, saved: false }))).not.toContain(
      en.management.ticket.assigned.saved,
    );
  });
});

describe('HistoryEntryFormView markup (R16.4, R16.6)', () => {
  const base = { idPrefix: 'f', titleKey: 'management.ticket.history.add', pending: false, onChange: noop, onSubmit: noop, onCancel: noop };

  it.each(LANGUAGES)('keeps the typed values and puts one message beside each failing field, in %s', (language) => {
    const markup = render(
      language,
      createElement(HistoryEntryFormView, {
        ...base,
        values: { entry_text: 'x'.repeat(2001), technician_name: '' },
        failure: { fields: { entry_text: 'invalid_history_text', technician_name: 'invalid_technician_name' }, code: null },
      }),
    );
    expectNoMissingKeys(markup);
    expect(markup).toContain('x'.repeat(2001));
    expect(markup).toContain('aria-describedby="f-entry_text-error"');
    expect(markup).toContain('aria-describedby="f-technician_name-error"');
    expect(markup).toContain('id="f-entry_text-error"');
    expect(markup).toContain('id="f-technician_name-error"');
    expect(markup).toContain(language === 'en' ? en.errors.invalid_history_text : he.errors.invalid_history_text);
    expect(markup).toContain(language === 'en' ? en.errors.invalid_technician_name : he.errors.invalid_technician_name);
  });

  it('labels both inputs and marks them required', () => {
    const markup = render('en', createElement(HistoryEntryFormView, { ...base, values: addFormValues('avi'), failure: null }));
    expect(markup).toMatch(/<label[^>]*for="f-entry_text"/);
    expect(markup).toMatch(/<label[^>]*for="f-technician_name"/);
    expect(markup).toContain('value="avi"');
    expect(markup.match(/aria-required="true"/g)).toHaveLength(2);
    expect(markup).not.toContain('aria-describedby');
    expect(markup).not.toContain('role="alert"');
  });

  it('shows a form-level message when no field failed', () => {
    const markup = render(
      'en',
      createElement(HistoryEntryFormView, {
        ...base,
        values: addFormValues('avi'),
        failure: { fields: {}, code: 'ticket_not_found' },
      }),
    );
    expect(markup).toContain('role="alert"');
    expect(markup).toContain(en.errors.ticket_not_found);
  });

  it('disables the form while a save is in flight', () => {
    const markup = render('en', createElement(HistoryEntryFormView, { ...base, values: addFormValues('avi'), failure: null, pending: true }));
    expect(markup.match(/disabled/g)?.length).toBeGreaterThanOrEqual(4);
  });
});

describe('HistorySection markup (R16.4, R16.9)', () => {
  const props = { username: 'avi', onOpenAdd: noop, onOpenEdit: noop, onClose: noop, onSubmit: () => Promise.resolve(null) };

  it.each(LANGUAGES)('lists the entries oldest first and shows the edited time only for an edited entry, in %s', (language) => {
    const entries = [
      entryOf({ id: 'a', entry_text: 'FIRST', created_at: '2025-07-01T09:05:00Z', edited_at: null }),
      entryOf({ id: 'b', entry_text: 'SECOND', created_at: '2025-07-02T09:05:00Z', edited_at: '2025-07-03T10:15:00Z' }),
    ];
    const markup = render(language, createElement(HistorySection, { ...props, entries, mode: { kind: 'closed' } }));
    expectNoMissingKeys(markup);
    expect(markup.indexOf('FIRST')).toBeGreaterThan(-1);
    expect(markup.indexOf('FIRST')).toBeLessThan(markup.indexOf('SECOND'));
    expect(markup).toContain('01/07/2025 12:05');
    expect(markup).toContain('03/07/2025 13:15');
    const editedLabel = (language === 'en' ? en : he).management.ticket.history.edited.replace('{{when}}', '');
    expect(markup.split(editedLabel)).toHaveLength(2);
  });

  it('shows the empty message and the internal-log note for a ticket with no history', () => {
    const markup = render('en', createElement(HistorySection, { ...props, entries: [], mode: { kind: 'closed' } }));
    expect(markup).toContain(en.management.ticket.history.empty);
    expect(markup).toContain(en.management.ticket.history.internalNote);
    expect(markup).not.toContain('<form');
  });

  it('opens the add form with the technician name prefilled from the acting username', () => {
    const markup = render('en', createElement(HistorySection, { ...props, entries: [], mode: { kind: 'add' } }));
    expect(markup).toContain('<form');
    expect(markup).toContain('value="avi"');
  });

  it('opens the edit form of one entry with its stored values, and shows the others as text', () => {
    const entries = [
      entryOf({ id: 'a', entry_text: 'FIRST', technician_name: 'Dana' }),
      entryOf({ id: 'b', entry_text: 'SECOND', technician_name: 'Moshe', created_at: '2025-07-02T09:05:00Z' }),
    ];
    const markup = render('en', createElement(HistorySection, { ...props, entries, mode: { kind: 'edit', id: 'b' } }));
    expect(markup.match(/<form/g)).toHaveLength(1);
    expect(markup).toContain('value="Moshe"');
    expect(markup).toContain('>SECOND</textarea>');
    expect(markup).not.toContain('value="Dana"');
    expect(markup).toContain('FIRST');
  });

  it('shows entry text literally (R9.13)', () => {
    const entries = [entryOf({ entry_text: '<script>x</script>', technician_name: '<b>y</b>' })];
    const markup = render('en', createElement(HistorySection, { ...props, entries, mode: { kind: 'closed' } }));
    expect(markup).not.toContain('<script>');
    expect(markup).not.toContain('<b>y</b>');
    expect(markup).toContain('&lt;script&gt;');
  });
});

describe('TicketFields opened-by line (R26.7)', () => {
  it.each(LANGUAGES)('shows "Opened by staff: <username>" in %s when the ticket was opened by staff', (language) => {
    const markup = render(
      language,
      createElement(TicketFields, { ticket: ticketOf({ opened_by_username: 'avi' }), language }),
    );
    expectNoMissingKeys(markup);
    expect(markup).toContain(language === 'en' ? 'Opened by staff: avi' : 'נפתחה על ידי הצוות: avi');
  });

  it.each([null, undefined, ''])('shows nothing when opened_by_username is %j', (value) => {
    const ticket = ticketOf(value === undefined ? {} : { opened_by_username: value });
    for (const language of LANGUAGES) {
      const markup = render(language, createElement(TicketFields, { ticket, language }));
      expect(markup).not.toContain('ticket-detail-opened-by');
      expect(markup).not.toContain('Opened by staff');
      expect(markup).not.toContain('נפתחה על ידי הצוות');
    }
  });

  it('shows the username as plain text, never as markup', () => {
    const markup = render(
      'en',
      createElement(TicketFields, { ticket: ticketOf({ opened_by_username: '<b>x</b>' }), language: 'en' }),
    );
    expect(markup).not.toContain('<b>x</b>');
    expect(markup).toContain('Opened by staff: &lt;b&gt;x&lt;/b&gt;');
  });
});

// --- staff cancel with a reason (task 30.24; R13.11 to R13.15) ---------------------------------------

const ALL_STATUSES: readonly TicketStatus[] = ['received', 'in_progress', 'closed', 'cancelled'];

describe('canStaffCancel (R13.15)', () => {
  it('is true only while the status is received or in progress', () => {
    expect(ALL_STATUSES.filter(canStaffCancel)).toEqual(['received', 'in_progress']);
  });

  it('does not change what the other status actions offer', () => {
    expect(allowedTargets('received')).toEqual(['in_progress']);
    expect(allowedTargets('in_progress')).toEqual(['closed']);
    expect(allowedTargets('cancelled')).toEqual([]);
  });
});

describe('validateReason and cancelStatusBody (R13.11, R13.13)', () => {
  it('requires text after trimming, up to 1000 characters', () => {
    expect(validateReason('')).toBe('invalid_history_text');
    expect(validateReason(' \n\t ')).toBe('invalid_history_text');
    expect(validateReason('x')).toBeNull();
    expect(validateReason('x'.repeat(CANCEL_REASON_MAX))).toBeNull();
    expect(validateReason(`  ${'x'.repeat(CANCEL_REASON_MAX)}  `)).toBeNull();
    expect(validateReason('x'.repeat(CANCEL_REASON_MAX + 1))).toBe('invalid_history_text');
  });

  it('counts the trimmed text, so a reason of only spaces and a reason of 1000 characters differ', () => {
    expect(CANCEL_REASON_MAX).toBe(1000);
    expect(validateReason(`${' '.repeat(5)}a${' '.repeat(5)}`)).toBeNull();
  });

  it('sends the displayed status, the target cancelled and the trimmed reason, and nothing else', () => {
    expect(cancelStatusBody('received', '  Duplicate ticket \n')).toEqual({
      expected_status: 'received',
      target_status: 'cancelled',
      cancellation: { reason: 'Duplicate ticket' },
    });
    const body = cancelStatusBody('in_progress', 'x');
    expect(body.expected_status).toBe('in_progress');
    expect(Object.keys(body).sort()).toEqual(['cancellation', 'expected_status', 'target_status']);
    expect(body).not.toHaveProperty('resolution');
    expect(body).not.toHaveProperty('assigned_technician_name');
  });
});

describe('cancelFailureOf (R13.13, R14.4, R13.9)', () => {
  it('reads the reason code of a 422 from the fields map', () => {
    const failure = cancelFailureOf(new StaffApiError('invalid_history_text', { reason: 'invalid_history_text' }));
    expect(failure).toEqual({ reason: 'invalid_history_text', code: null, stale: false });
  });

  it('treats invalid_history_text without fields as a reason failure too', () => {
    expect(cancelFailureOf(new StaffApiError('invalid_history_text'))).toEqual({
      reason: 'invalid_history_text',
      code: null,
      stale: false,
    });
  });

  it.each(['ticket_status_changed', 'invalid_transition', 'ticket_not_found'])('marks %s as stale, so the page reloads the ticket', (code) => {
    expect(cancelFailureOf(new StaffApiError(code))).toEqual({ reason: null, code, stale: true });
  });

  it.each(['insufficient_role', 'not_authenticated', 'unknown_field', 'rate_limited'])('keeps %s in the dialog as a form-level code', (code) => {
    expect(cancelFailureOf(new StaffApiError(code))).toEqual({ reason: null, code, stale: false });
  });

  it('maps any other failure, including a network failure, to generic', () => {
    expect(cancelFailureOf(new TypeError('Failed to fetch'))).toEqual({ reason: null, code: 'generic', stale: false });
  });

  it('shows the cancellation text for the reason field and the catalogue text for other codes', () => {
    expect(reasonErrorKey('invalid_history_text')).toBe('management.ticket.cancel.reasonError');
    expect(reasonErrorKey('ticket_status_changed')).toBe('errors.ticket_status_changed');
    expect(reasonErrorKey('no_such_code')).toBe('errors.generic');
    expect(en.management.ticket.cancel.reasonError).toBe('Enter the reason for the cancellation (up to 1000 characters).');
  });
});

describe('cancellation history entries (R13.11)', () => {
  it('tells a cancellation entry from a note, and an entry with no kind is a note', () => {
    expect(isCancellationEntry(entryOf({ kind: 'cancellation' }))).toBe(true);
    expect(isCancellationEntry(entryOf({ kind: 'note' }))).toBe(false);
    expect(isCancellationEntry(entryOf())).toBe(false);
    expect(entryAuthorKey(entryOf({ kind: 'cancellation' }))).toBe('management.ticket.history.cancelledBy');
    expect(entryAuthorKey(entryOf())).toBe('management.ticket.history.by');
  });

  it.each(LANGUAGES)('labels the entry "Cancelled by <name>" and shows the reason as text, in %s', (language) => {
    const entries = [
      entryOf({ id: 'a', entry_text: 'NOTE', technician_name: 'Dana' }),
      entryOf({ id: 'b', kind: 'cancellation', entry_text: 'Duplicate <b>ticket</b>', technician_name: 'avi', created_at: '2025-07-02T09:05:00Z' }),
    ];
    const markup = render(
      language,
      createElement(HistorySection, {
        entries,
        mode: { kind: 'closed' },
        username: 'avi',
        onOpenAdd: noop,
        onOpenEdit: noop,
        onClose: noop,
        onSubmit: () => Promise.resolve(null),
      }),
    );
    expectNoMissingKeys(markup);
    expect(markup).toContain(language === 'en' ? 'Cancelled by avi' : 'בוטלה על ידי avi');
    expect(markup).toContain(language === 'en' ? 'Technician: Dana' : 'טכנאי: Dana');
    expect(markup).toContain('Duplicate &lt;b&gt;ticket&lt;/b&gt;');
    expect(markup).not.toContain('<b>ticket</b>');
    expect(markup.match(/Cancelled by|בוטלה על ידי/g)).toHaveLength(1);
  });
});

describe('Cancel ticket button markup (R13.15)', () => {
  function actions(status: TicketStatus, extra: Record<string, unknown> = {}): string {
    return render(
      'en',
      createElement(StatusActions, {
        ticketNumber: 12345,
        status,
        pending: null,
        technicianName: '',
        onTechnicianNameChange: noop,
        onChange: noop,
        failure: null,
        onCancelTicket: noop,
        ...extra,
      }),
    );
  }

  it.each(['received', 'in_progress'] as const)('shows "Cancel ticket…" for a %s ticket, with the dialog hint', (status) => {
    const markup = actions(status);
    expect(markup).toContain(en.management.ticket.cancel.open);
    expect(markup).toContain('aria-haspopup="dialog"');
    expect(markup).toContain('button--danger');
  });

  it.each(['closed', 'cancelled'] as const)('shows no cancel button for a %s ticket', (status) => {
    expect(actions(status)).not.toContain(en.management.ticket.cancel.open);
  });

  it('shows no cancel button when the page offers no handler', () => {
    expect(actions('received', { onCancelTicket: undefined })).not.toContain(en.management.ticket.cancel.open);
  });

  it('disables it while a status change is in flight', () => {
    const markup = actions('received', { pending: 'in_progress' });
    expect(markup).toMatch(/<button[^>]*aria-haspopup="dialog"[^>]*disabled|<button[^>]*disabled[^>]*aria-haspopup="dialog"/);
  });

  it.each(LANGUAGES)('names the cancel action when the ticket changed meanwhile, in %s', (language) => {
    const failure = { actionKey: 'management.ticket.cancel.action', code: 'ticket_status_changed' };
    const markup = render(
      language,
      createElement(StatusActions, {
        ticketNumber: 12345,
        status: 'closed',
        pending: null,
        technicianName: '',
        onTechnicianNameChange: noop,
        onChange: noop,
        failure,
      }),
    );
    expectNoMissingKeys(markup);
    expect(markup).toContain(language === 'en' ? en.management.ticket.cancel.action : he.management.ticket.cancel.action);
    expect(markup).toContain(language === 'en' ? en.errors.ticket_status_changed : he.errors.ticket_status_changed);
  });

  it.each(LANGUAGES)('shows the success notice and the Cancelled status text, in %s', (language) => {
    const text = (language === 'en' ? en : he).management.ticket.cancel.success.replace('{{number}}', '12345');
    const markup = render(
      language,
      createElement(StatusActions, {
        ticketNumber: 12345,
        status: 'cancelled',
        pending: null,
        technicianName: '',
        onTechnicianNameChange: noop,
        onChange: noop,
        failure: null,
        notice: text,
        onCancelTicket: noop,
      }),
    );
    expect(markup).toContain(text);
    expect(markup).not.toContain('<button');
    expect((language === 'en' ? en : he).status.cancelled).toBe(language === 'en' ? 'Cancelled' : 'בוטלה');
  });
});

describe('CancelDialogView markup (R13.15, R23.12)', () => {
  const base: CancelDialogViewProps = {
    idPrefix: 'c',
    ticketNumber: 12345,
    reason: '',
    failure: null,
    pending: false,
    onReason: noop,
    onConfirm: noop,
    onBack: noop,
  };
  const dialog = (language: 'he' | 'en', overrides: Partial<CancelDialogViewProps> = {}): string =>
    render(language, createElement(CancelDialogView, { ...base, ...overrides }));

  it.each(LANGUAGES)('is a labelled modal dialog with a required, limited reason field and two buttons, in %s', (language) => {
    const markup = dialog(language);
    const text = (language === 'en' ? en : he).management.ticket.cancel;
    expectNoMissingKeys(markup);
    expect(markup).toContain('role="dialog"');
    expect(markup).toContain('aria-modal="true"');
    expect(markup).toContain('aria-labelledby="c-title"');
    expect(markup).toContain(`>${text.title}</h2>`);
    expect(markup).toMatch(/<label[^>]*for="c-reason"/);
    expect(markup).toContain(text.reasonLabel);
    expect(markup).toMatch(/<textarea[^>]*maxLength="1000"/i);
    expect(markup).toContain('aria-required="true"');
    expect(markup).toContain('aria-invalid="false"');
    expect(markup).toContain('aria-describedby="c-hint"');
    expect(markup).toContain(text.confirm);
    expect(markup).toContain(`>${text.back}</button>`);
    expect(markup.match(/<button/g)).toHaveLength(2);
    expect(markup).toContain('0 / 1000');
    expect(markup).not.toContain('class="form__error"');
  });

  it('puts the ticket number in left-to-right isolates', () => {
    expect(dialog('he')).toContain('\u206612345\u2069');
  });

  it('shows the typed reason and its length', () => {
    const markup = dialog('en', { reason: 'Duplicate of 12340' });
    expect(markup).toContain('>Duplicate of 12340</textarea>');
    expect(markup).toContain('18 / 1000');
  });

  it.each(LANGUAGES)('ties the field error to the field and keeps the typed reason, in %s', (language) => {
    const markup = dialog(language, { reason: '   ', failure: localFailure('invalid_history_text') });
    const text = (language === 'en' ? en : he).management.ticket.cancel;
    expect(markup).toContain('aria-invalid="true"');
    expect(markup).toContain('aria-describedby="c-hint c-reason-error"');
    expect(markup).toContain('id="c-reason-error"');
    expect(markup).toContain(text.reasonError);
    expect(markup).toContain('>   </textarea>');
    expect(markup).not.toContain('role="alert"');
  });

  it.each(LANGUAGES)('shows a message above the field for a failure that is not the reason, in %s', (language) => {
    const markup = dialog(language, {
      reason: 'x',
      failure: cancelFailureOf(new StaffApiError('insufficient_role')),
    });
    const catalogue = language === 'en' ? en : he;
    expectNoMissingKeys(markup);
    expect(markup).toContain('role="alert"');
    expect(markup).toContain('id="c-alert"');
    expect(markup).toContain(catalogue.management.ticket.cancel.failed);
    expect(markup).toContain(catalogue.errors.insufficient_role);
    expect(markup).not.toContain('id="c-reason-error"');
  });

  it.each(LANGUAGES)('disables the field and both buttons and shows the pending text while the request is pending, in %s', (language) => {
    const markup = dialog(language, { reason: 'x', pending: true });
    const text = (language === 'en' ? en : he).management.ticket.cancel;
    expect(markup).toContain('aria-busy="true"');
    expect(markup).toContain(text.pending);
    expect(markup.match(/<button[^>]*disabled/g)).toHaveLength(2);
    expect(markup).toMatch(/<textarea[^>]*disabled/);
  });

  it('shows the reason as text, never as markup', () => {
    const markup = dialog('en', { reason: '<img src=x onerror=alert(1)>' });
    expect(markup).not.toContain('<img');
    expect(markup).toContain('&lt;img');
  });

  it('derives every id from the prefix', () => {
    expect(cancelDialogIds('p')).toEqual({ title: 'p-title', reason: 'p-reason', hint: 'p-hint', error: 'p-reason-error', alert: 'p-alert' });
  });
});

describe('cancel texts in both languages', () => {
  it('has the same keys in en and he', () => {
    expect(Object.keys(he.management.ticket.cancel).sort()).toEqual(Object.keys(en.management.ticket.cancel).sort());
    expect(he.management.ticket.history.cancelledBy).toBeTruthy();
    expect(he.portal.detail.cancellationReason).toBe('סיבת הביטול');
    expect(en.portal.detail.cancellationReason).toBe('Cancellation reason');
  });
});
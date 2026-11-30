// Tests of the Notifications screen (task 30.28; R32.1 to R32.3, R23.12): the pure model (the draft from the
// answer, the body one Save sends, the error mapping) and server-rendered markup of the form and the page in both
// languages. No DOM, no testing library: the container that holds the query and the mutation is rendered only up
// to its first paint.
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { createElement, type ReactElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { I18nextProvider } from 'react-i18next';
import { StaticRouter } from 'react-router-dom/server';
import { describe, expect, it } from 'vitest';
import { ERROR_CODES } from '../api/errorCodes';
import { staffListKeys } from '../api/staffLists';
import type { NotificationSettings } from '../api/staffListsTypes';
import { createPortalI18n, type PortalLanguage } from '../portal/portalI18n';
import {
  NOTIFICATIONS_FIELD_ORDER,
  NOTIFY_EMAIL_MAX_LENGTH,
  NOTIFY_MODES,
  NOTIFY_SLOTS,
  NO_NOTIFICATIONS_ERRORS,
  draftFromSettings,
  draftWithEmail,
  draftWithMode,
  firstFailingNotificationsField,
  markedEmailIndexes,
  notificationsBody,
  notificationsFormErrors,
  withoutNotificationsError,
  type NotificationsDraft,
  type NotificationsFormErrors,
} from './notificationsModel';
import { NotificationsFormView, notificationsEmailId, notificationsFocusId } from './notificationsView';
import { NotificationsPage } from './pages/NotificationsPage';
import en from '@/i18n/locales/en/service.json';
import he from '@/i18n/locales/he/service.json';

const locales = { en, he };
const LANGUAGES: readonly PortalLanguage[] = ['en', 'he'];
const noop = (): void => undefined;

const EMPTY: NotificationSettings = { notify_emails: [], notify_mode: 'all' };
const TWO: NotificationSettings = { notify_emails: ['a@x.com', 'b@x.com'], notify_mode: 'urgent' };

function count(text: string, pattern: RegExp): number {
  return text.match(pattern)?.length ?? 0;
}

// --- the model -------------------------------------------------------------------------------------------------

describe('draftFromSettings', () => {
  it('fills the first inputs with the stored addresses and leaves the rest empty', () => {
    expect(draftFromSettings(EMPTY)).toEqual({ emails: ['', '', ''], mode: 'all' });
    expect(draftFromSettings(TWO)).toEqual({ emails: ['a@x.com', 'b@x.com', ''], mode: 'urgent' });
    expect(draftFromSettings({ notify_emails: ['a@x.com', 'b@x.com', 'c@x.com'], notify_mode: 'all' }).emails).toHaveLength(
      NOTIFY_SLOTS,
    );
  });

  it('falls back to "all" for a mode it does not know', () => {
    const settings = { notify_emails: [], notify_mode: 'weekly' } as unknown as NotificationSettings;
    expect(draftFromSettings(settings).mode).toBe('all');
  });
});

describe('the draft edits', () => {
  it('changes one input and keeps the others, and does not change the draft it was given', () => {
    const draft = draftFromSettings(TWO);
    const next = draftWithEmail(draft, 2, ' c@x.com ');
    expect(next.emails).toEqual(['a@x.com', 'b@x.com', ' c@x.com ']);
    expect(draft.emails).toEqual(['a@x.com', 'b@x.com', '']);
    expect(next.mode).toBe('urgent');
  });

  it('ignores an input that does not exist', () => {
    const draft = draftFromSettings(TWO);
    expect(draftWithEmail(draft, 3, 'x@x.com')).toBe(draft);
    expect(draftWithEmail(draft, -1, 'x@x.com')).toBe(draft);
  });

  it('changes the mode', () => {
    expect(draftWithMode(draftFromSettings(EMPTY), 'urgent').mode).toBe('urgent');
  });
});

describe('notificationsBody', () => {
  it('trims every address, drops blank ones and keeps the order and the mode', () => {
    const draft: NotificationsDraft = { emails: ['  a@x.com ', '   ', 'B@X.com'], mode: 'urgent' };
    // Lower-casing is the server's: the address goes as typed after trimming.
    expect(notificationsBody(draft)).toEqual({ notify_emails: ['a@x.com', 'B@X.com'], notify_mode: 'urgent' });
  });

  it('sends both members even when no address is set (that turns the e-mail off)', () => {
    expect(notificationsBody(draftFromSettings(EMPTY))).toEqual({ notify_emails: [], notify_mode: 'all' });
  });

  it('sends a duplicate as typed, the server removes it', () => {
    const draft: NotificationsDraft = { emails: ['a@x.com', 'a@x.com', ''], mode: 'all' };
    expect(notificationsBody(draft).notify_emails).toEqual(['a@x.com', 'a@x.com']);
  });

  it('round-trips what the server stored', () => {
    expect(notificationsBody(draftFromSettings(TWO))).toEqual(TWO);
  });
});

describe('notificationsFormErrors', () => {
  it('maps the fields of a 422 to the group of addresses and to the mode', () => {
    expect(notificationsFormErrors('invalid_notify_email', { notify_emails: 'invalid_notify_email' })).toEqual({
      fields: { notify_emails: 'errors.invalid_notify_email' },
      form: null,
    });
    expect(
      notificationsFormErrors('too_many_notify_emails', {
        notify_emails: 'too_many_notify_emails',
        notify_mode: 'invalid_notify_mode',
      }),
    ).toEqual({
      fields: { notify_emails: 'errors.too_many_notify_emails', notify_mode: 'errors.invalid_notify_mode' },
      form: null,
    });
  });

  it('reads a code of the settings without fields as the message of its part', () => {
    expect(notificationsFormErrors('too_many_notify_emails').fields).toEqual({
      notify_emails: 'errors.too_many_notify_emails',
    });
    expect(notificationsFormErrors('invalid_notify_mode').fields).toEqual({ notify_mode: 'errors.invalid_notify_mode' });
  });

  it('gives any other refusal to the whole form', () => {
    expect(notificationsFormErrors('insufficient_role')).toEqual({ fields: {}, form: 'errors.insufficient_role' });
    expect(notificationsFormErrors('network')).toEqual({ fields: {}, form: 'errors.generic' });
    expect(notificationsFormErrors('something_new')).toEqual({ fields: {}, form: 'errors.generic' });
  });

  it('ignores a field it does not know', () => {
    expect(notificationsFormErrors('generic', { other: 'invalid_notify_email' })).toEqual({
      fields: {},
      form: 'errors.generic',
    });
  });

  it('finds the first failing part in screen order', () => {
    expect(NOTIFICATIONS_FIELD_ORDER).toEqual(['notify_emails', 'notify_mode']);
    expect(firstFailingNotificationsField(NO_NOTIFICATIONS_ERRORS)).toBeNull();
    const both = notificationsFormErrors('x', { notify_mode: 'invalid_notify_mode', notify_emails: 'invalid_notify_email' });
    expect(firstFailingNotificationsField(both)).toBe('notify_emails');
    expect(firstFailingNotificationsField(notificationsFormErrors('x', { notify_mode: 'invalid_notify_mode' }))).toBe(
      'notify_mode',
    );
  });

  it('drops the message of an edited part and keeps the other', () => {
    const both = notificationsFormErrors('x', { notify_mode: 'invalid_notify_mode', notify_emails: 'invalid_notify_email' });
    expect(withoutNotificationsError(both, 'notify_emails').fields).toEqual({ notify_mode: 'errors.invalid_notify_mode' });
    expect(withoutNotificationsError(NO_NOTIFICATIONS_ERRORS, 'notify_mode')).toBe(NO_NOTIFICATIONS_ERRORS);
  });
});

describe('markedEmailIndexes', () => {
  const emailsError = notificationsFormErrors('invalid_notify_email');

  it('marks no input without an error of the addresses', () => {
    expect(markedEmailIndexes(draftFromSettings(TWO), NO_NOTIFICATIONS_ERRORS)).toEqual([]);
  });

  it('marks the inputs that hold an address, because the message cannot say which entry failed', () => {
    expect(markedEmailIndexes({ emails: ['a@x.com', '', ' b '], mode: 'all' }, emailsError)).toEqual([0, 2]);
  });

  it('marks all of them when none holds an address', () => {
    expect(markedEmailIndexes(draftFromSettings(EMPTY), emailsError)).toEqual([0, 1, 2]);
  });
});

describe('notificationsFocusId', () => {
  it('points at the first marked address, the chosen mode, or nothing', () => {
    const draft: NotificationsDraft = { emails: ['', 'a@x.com', ''], mode: 'urgent' };
    expect(notificationsFocusId(draft, notificationsFormErrors('invalid_notify_email'))).toBe(notificationsEmailId(1));
    expect(notificationsFocusId(draft, notificationsFormErrors('invalid_notify_mode'))).toBe(
      'config-notifications-mode-urgent',
    );
    expect(notificationsFocusId(draft, notificationsFormErrors('network'))).toBeNull();
  });
});

// --- render helpers --------------------------------------------------------------------------------------------

function render(language: PortalLanguage, element: ReactElement, prime?: (client: QueryClient) => void): string {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  prime?.(queryClient);
  return renderToStaticMarkup(
    createElement(
      QueryClientProvider,
      { client: queryClient },
      createElement(
        I18nextProvider,
        { i18n: createPortalI18n(language) },
        createElement(StaticRouter, { location: '/tickets/settings/notifications' }, element),
      ),
    ),
  );
}

/** No text key may reach the screen unresolved. */
function expectNoRawKeys(html: string): void {
  expect(html).not.toMatch(/\bmanagement\.[a-zA-Z]/);
  expect(html).not.toMatch(/\berrors\.[a-z_]+/);
}

interface ViewOptions {
  readonly draft?: NotificationsDraft;
  readonly errors?: NotificationsFormErrors;
  readonly pending?: boolean;
}

function view({ draft = draftFromSettings(EMPTY), errors = NO_NOTIFICATIONS_ERRORS, pending = false }: ViewOptions = {}) {
  return createElement(NotificationsFormView, {
    draft,
    errors,
    pending,
    onEmailChange: noop,
    onModeChange: noop,
    onSubmit: noop,
  });
}

// --- markup: the form ------------------------------------------------------------------------------------------

describe('NotificationsFormView', () => {
  it.each(LANGUAGES)('shows three labelled address inputs and the two modes (%s)', (language) => {
    const html = render(language, view({ draft: draftFromSettings(TWO) }));
    expectNoRawKeys(html);
    expect(count(html, /<input[^>]*type="email"/g)).toBe(3);
    expect(count(html, /<input[^>]*type="radio"/g)).toBe(2);
    expect(count(html, /<fieldset/g)).toBe(2);
    expect(count(html, /<legend/g)).toBe(2);
    for (let index = 0; index < NOTIFY_SLOTS; index += 1) {
      expect(html).toContain(`<label class="field__label" for="${notificationsEmailId(index)}">`);
    }
    expect(html).toContain('value="a@x.com"');
    expect(html).toContain('value="b@x.com"');
    const t = locales[language].management.settings.notifications;
    expect(html).toContain(t.emailsLegend);
    expect(html).toContain(t.emailLabel.replace('{{number}}', '1'));
    expect(html).toContain(t.emailLabel.replace('{{number}}', '3'));
    expect(html).toContain(t.modeLegend);
    expect(html).toContain(t.modeAll);
    expect(html).toContain(t.modeUrgent);
    // The markup escapes the apostrophe of the English sentence.
    expect(html).toContain(t.help.replace(/'/g, '&#x27;'));
  });

  it('uses the exact texts of the two languages', () => {
    const english = render('en', view());
    expect(english).toContain('Send an e-mail for');
    expect(english).toContain('Every new ticket');
    expect(english).toContain('Urgent tickets only');
    const hebrew = render('he', view());
    expect(hebrew).toContain('כל קריאה חדשה');
    expect(hebrew).toContain('קריאות דחופות בלבד');
  });

  it.each(LANGUAGES)('types every address left to right, off, as e-mail, up to 254 characters (%s)', (language) => {
    const html = render(language, view());
    const inputs = html.match(/<input[^>]*type="email"[^>]*>/g) ?? [];
    expect(inputs).toHaveLength(3);
    for (const input of inputs) {
      expect(input).toContain('dir="ltr"');
      expect(input).toContain('autoComplete="off"');
      expect(input).toContain('inputMode="email"');
      expect(input).toContain('maxLength="254"');
    }
    expect(NOTIFY_EMAIL_MAX_LENGTH).toBe(254);
  });

  it('checks the radio of the draft mode and no other', () => {
    const urgent = render('en', view({ draft: draftFromSettings(TWO) }));
    expect(urgent).toMatch(/id="config-notifications-mode-urgent"[^>]*checked=""/);
    expect(urgent).not.toMatch(/id="config-notifications-mode-all"[^>]*checked=""/);
    const all = render('en', view());
    expect(all).toMatch(/id="config-notifications-mode-all"[^>]*checked=""/);
    expect(NOTIFY_MODES).toEqual(['all', 'urgent']);
  });

  it('puts the radios in a fieldset with the legend "Send an e-mail for", sharing one name', () => {
    const html = render('en', view());
    const modes = html.slice(html.indexOf('<legend>Send an e-mail for</legend>'));
    expect(modes).toContain('<legend>Send an e-mail for</legend>');
    expect(count(modes, /name="notify_mode"/g)).toBe(2);
  });

  it('has a save button that is a submit, enabled, and says "Save"', () => {
    const html = render('en', view());
    expect(html).toMatch(/<button type="submit"[^>]*>Save<\/button>/);
    expect(html).not.toContain('disabled=""');
  });

  it('disables the inputs, the radios and the button while saving, and says "Saving…"', () => {
    const html = render('he', view({ pending: true }));
    // Three inputs, two radios and the button.
    expect(count(html, /disabled=""/g)).toBe(6);
    expect(html).toContain('>שומר…<');
  });

  it('shows no error and marks nothing invalid with no refusal', () => {
    const html = render('en', view({ draft: draftFromSettings(TWO) }));
    expect(html).not.toContain('role="alert"');
    expect(html).not.toContain('form__error');
    expect(count(html, /aria-invalid="true"/g)).toBe(0);
    expect(count(html, /aria-invalid="false"/g)).toBe(3);
  });

  it('marks the group, the filled inputs and ties the message to them (invalid_notify_email)', () => {
    const errors = notificationsFormErrors('invalid_notify_email', { notify_emails: 'invalid_notify_email' });
    const html = render('en', view({ draft: { emails: ['bad', '', 'a@x.com'], mode: 'all' }, errors }));
    expect(count(html, /aria-invalid="true"/g)).toBe(2);
    expect(html).toContain('Error: Enter a valid e-mail address, for example name@example.com.');
    expect(html).toContain('id="config-notifications-emails-error"');
    expect(html).toMatch(/<fieldset[^>]*aria-describedby="config-notifications-emails-hint config-notifications-emails-error"/);
    expect(count(html, /<input[^>]*type="email"[^>]*aria-describedby="config-notifications-emails-error"/g)).toBe(2);
  });

  it('marks every input when no address was typed and the group is refused', () => {
    const errors = notificationsFormErrors('too_many_notify_emails');
    const html = render('he', view({ errors }));
    expect(count(html, /aria-invalid="true"/g)).toBe(3);
    expect(html).toContain('ניתן להזין עד 3 כתובות דוא״ל.');
    expectNoRawKeys(html);
  });

  it('shows the refusal of the mode under the radios, tied to their group', () => {
    const errors = notificationsFormErrors('invalid_notify_mode', { notify_mode: 'invalid_notify_mode' });
    const html = render('en', view({ errors }));
    expect(html).toContain('id="config-notifications-mode-error"');
    expect(html).toMatch(/<fieldset[^>]*aria-describedby="config-notifications-mode-error"/);
    expect(html.indexOf('id="config-notifications-mode-error"')).toBeGreaterThan(
      html.indexOf('id="config-notifications-mode-urgent"'),
    );
    expect(html).not.toContain('id="config-notifications-emails-error"');
  });

  it('shows a refusal of the whole form as an alert', () => {
    const html = render('en', view({ errors: notificationsFormErrors('service_unavailable') }));
    expect(html).toContain('role="alert"');
    expect(html).toContain('The service is not available at the moment.');
    expect(count(html, /aria-invalid="true"/g)).toBe(0);
  });

  it.each([
    ['en', 'Nothing is sent while no address is entered.', 'phone numbers and names are never included'],
    ['he', 'לא נשלח דוא״ל כל עוד לא הוזנה כתובת.', 'מספרי הטלפון והשמות של הדיירים'],
  ] as const)('explains in %s that nothing is sent without an address and that no resident data is sent', (language, first, second) => {
    const html = render(language, view());
    expect(html).toContain(first);
    expect(html).toContain(second);
    expect(html).toContain('id="config-notifications-help"');
  });
});

// --- markup: the page ------------------------------------------------------------------------------------------

describe('NotificationsPage', () => {
  const page = (): ReactElement => createElement(NotificationsPage);

  it.each(LANGUAGES)('shows the heading and the form with the stored settings from the cache (%s)', (language) => {
    const html = render(language, page(), (client) => {
      client.setQueryData<NotificationSettings>(staffListKeys.notifications, TWO);
    });
    expectNoRawKeys(html);
    expect(html.match(/<h1/g)).toHaveLength(1);
    expect(html).toContain(language === 'en' ? '<h1>Notifications</h1>' : '<h1>התראות במייל</h1>');
    expect(html).toContain('<form');
    expect(html).toContain('value="a@x.com"');
    expect(html).toContain('role="status"');
    expect(html).not.toContain('Saved');
  });

  it('says it is loading before the settings arrive, with no form', () => {
    const html = render('en', page());
    expect(html).toContain('Loading…');
    expect(html).not.toContain('<form');
  });
});

describe('texts', () => {
  it('has a text for every error code the screen can show, in both languages', () => {
    const codes = ['invalid_notify_email', 'too_many_notify_emails', 'invalid_notify_mode', 'insufficient_role'];
    for (const code of codes) expect(ERROR_CODES).toContain(code);
    for (const language of LANGUAGES) {
      const i18n = createPortalI18n(language);
      for (const code of codes) expect(i18n.t(`errors.${code}`, { ns: 'service' }), `${language} ${code}`).not.toBe(`errors.${code}`);
    }
  });

  it('has every key of the screen, in both languages, with the same keys in both', () => {
    for (const language of LANGUAGES) {
      const i18n = createPortalI18n(language);
      for (const name of Object.keys(locales[language].management.settings.notifications)) {
        const key = `management.settings.notifications.${name}`;
        expect(i18n.t(key, { ns: 'service' }), `${language} ${key}`).not.toBe(key);
      }
      expect(i18n.t('management.nav.notifications', { ns: 'service' })).not.toBe('management.nav.notifications');
    }
    expect(Object.keys(locales.he.management.settings.notifications).sort()).toEqual(
      Object.keys(locales.en.management.settings.notifications).sort(),
    );
    expect(locales.en.management.nav.notifications).toBe('Notifications');
    expect(locales.he.management.nav.notifications).toBe('התראות במייל');
  });
});

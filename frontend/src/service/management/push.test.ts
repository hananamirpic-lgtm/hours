// Tests of the browser alerts toggle (task 30.34; R32.16 to R32.21): the pure model (states, key conversion, request
// bodies), the staff client of the three endpoints, and server-rendered markup of each visible state in both languages.
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { I18nextProvider } from 'react-i18next';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { setAccessTokenGetter } from '@/api/client';
import { ERROR_CODES } from '../api/errorCodes';
import { StaffApiError } from '../api/staff';
import { getPushConfig, subscribePush, unsubscribePush } from '../api/staffPush';
import { createPortalI18n, type PortalLanguage } from '../portal/portalI18n';
import {
  isIosDevice,
  isPushActionable,
  pushSubscribeBody,
  pushSupport,
  pushUnsubscribeBody,
  urlBase64ToUint8Array,
  type PushEnv,
  type PushState,
} from './pushModel';
import { PUSH_ERROR_ID, PUSH_STATUS_ID, PushToggleView } from './pushToggleView';
import en from '@/i18n/locales/en/service.json';
import he from '@/i18n/locales/he/service.json';

const BASE: PushEnv = {
  hasServiceWorker: true,
  hasPushManager: true,
  permission: 'default',
  isIOS: false,
  standalone: false,
  serverEnabled: true,
  subscribed: false,
};

describe('pushSupport', () => {
  it('is off for a capable browser with no subscription and permission not asked', () => {
    expect(pushSupport(BASE)).toBe('off');
  });
  it('is on when granted and subscribed', () => {
    expect(pushSupport({ ...BASE, permission: 'granted', subscribed: true })).toBe('on');
  });
  it('is off when granted but this browser holds no subscription', () => {
    expect(pushSupport({ ...BASE, permission: 'granted' })).toBe('off');
  });
  it('is off when a subscription exists but permission was withdrawn to default', () => {
    expect(pushSupport({ ...BASE, subscribed: true })).toBe('off');
  });
  it('is denied when the permission is denied', () => {
    expect(pushSupport({ ...BASE, permission: 'denied' })).toBe('denied');
  });
  it('is unsupported without a service worker, push manager or Notification API', () => {
    expect(pushSupport({ ...BASE, hasServiceWorker: false })).toBe('unsupported');
    expect(pushSupport({ ...BASE, hasPushManager: false })).toBe('unsupported');
    expect(pushSupport({ ...BASE, permission: null })).toBe('unsupported');
  });
  it('needs an install on iOS outside the home screen, even with no PushManager', () => {
    expect(pushSupport({ ...BASE, isIOS: true, hasPushManager: false, permission: null })).toBe('needs-install');
    expect(pushSupport({ ...BASE, isIOS: true })).toBe('needs-install');
  });
  it('treats an installed iOS app like any other browser', () => {
    expect(pushSupport({ ...BASE, isIOS: true, standalone: true })).toBe('off');
  });
  it('is not-configured when the server push is off, and wins over denied only after support', () => {
    expect(pushSupport({ ...BASE, serverEnabled: false })).toBe('not-configured');
    expect(pushSupport({ ...BASE, serverEnabled: false, hasPushManager: false })).toBe('unsupported');
  });
  it('treats an unknown server config as not blocking', () => {
    expect(pushSupport({ ...BASE, serverEnabled: null })).toBe('off');
  });
  it('marks only on and off as actionable', () => {
    const states: PushState[] = ['unsupported', 'needs-install', 'not-configured', 'denied', 'off', 'on'];
    expect(states.filter(isPushActionable)).toEqual(['off', 'on']);
  });
});

describe('isIosDevice', () => {
  it('recognises iPhone, iPad and a touch Mac', () => {
    expect(isIosDevice('Mozilla/5.0 (iPhone; CPU iPhone OS 17_0)', 'iPhone', 5)).toBe(true);
    expect(isIosDevice('Mozilla/5.0 (iPad; CPU OS 17_0)', 'iPad', 5)).toBe(true);
    expect(isIosDevice('Mozilla/5.0 (Macintosh)', 'MacIntel', 5)).toBe(true);
  });
  it('does not match a desktop Mac or Android', () => {
    expect(isIosDevice('Mozilla/5.0 (Macintosh)', 'MacIntel', 0)).toBe(false);
    expect(isIosDevice('Mozilla/5.0 (Linux; Android 14)', 'Linux armv8l', 5)).toBe(false);
  });
});

describe('urlBase64ToUint8Array', () => {
  it('converts base64url without padding', () => {
    // "hello?>" is aGVsbG8_Pg in base64url (contains "_"), 7 bytes.
    expect(Array.from(urlBase64ToUint8Array('aGVsbG8_Pg'))).toEqual([104, 101, 108, 108, 111, 63, 62]);
  });
  it('maps - and _ to + and /', () => {
    expect(Array.from(urlBase64ToUint8Array('-_-_'))).toEqual([251, 255, 191]);
  });
  it('converts an empty key to no bytes', () => {
    expect(urlBase64ToUint8Array('').length).toBe(0);
  });
  it('gives 65 bytes for an uncompressed P-256 key', () => {
    const bytes = new Uint8Array(65);
    bytes[0] = 4;
    const key = btoa(String.fromCharCode(...bytes)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
    expect(urlBase64ToUint8Array(key)).toEqual(bytes);
  });
});

describe('request bodies', () => {
  it('builds the subscribe body from a subscription JSON', () => {
    expect(pushSubscribeBody({ endpoint: 'https://push.example/abc', keys: { p256dh: 'P', auth: 'A' } })).toEqual({
      endpoint: 'https://push.example/abc',
      keys: { p256dh: 'P', auth: 'A' },
    });
  });
  it('drops extra fields such as expirationTime', () => {
    const body = pushSubscribeBody({ endpoint: 'e', keys: { p256dh: 'P', auth: 'A', other: 'x' }, expirationTime: null } as never);
    expect(Object.keys(body ?? {})).toEqual(['endpoint', 'keys']);
    expect(Object.keys(body?.keys ?? {})).toEqual(['p256dh', 'auth']);
  });
  it('refuses a subscription without endpoint or keys', () => {
    expect(pushSubscribeBody({})).toBeNull();
    expect(pushSubscribeBody({ endpoint: 'e' })).toBeNull();
    expect(pushSubscribeBody({ endpoint: 'e', keys: { p256dh: 'P' } })).toBeNull();
    expect(pushSubscribeBody({ keys: { p256dh: 'P', auth: 'A' } })).toBeNull();
  });
  it('builds the unsubscribe body', () => {
    expect(pushUnsubscribeBody('https://push.example/abc')).toEqual({ endpoint: 'https://push.example/abc' });
  });
});

function answer(status: number, body?: unknown): Response {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
  });
}

function stubFetch(response: Response | Error) {
  const fetchMock = vi.fn(async () => {
    if (response instanceof Error) throw response;
    return response;
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

function lastCall(fetchMock: ReturnType<typeof stubFetch>): { url: string; init: RequestInit } {
  const call = fetchMock.mock.calls.at(-1) as unknown as [string, RequestInit];
  return { url: call[0], init: call[1] };
}

describe('the push client', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    setAccessTokenGetter(() => null);
  });

  it('reads the config with the staff bearer token', async () => {
    setAccessTokenGetter(() => 'staff-token');
    const fetchMock = stubFetch(answer(200, { enabled: true, public_key: 'KEY' }));
    await expect(getPushConfig()).resolves.toEqual({ enabled: true, public_key: 'KEY' });
    const { url, init } = lastCall(fetchMock);
    expect(url).toContain('/service/staff/push/config');
    expect(init.method).toBe('GET');
    expect(JSON.stringify(init.headers)).toContain('Bearer staff-token');
  });

  it('posts the subscription and resolves on 204', async () => {
    const fetchMock = stubFetch(answer(204));
    const body = { endpoint: 'e', keys: { p256dh: 'P', auth: 'A' } };
    await expect(subscribePush(body)).resolves.toBeUndefined();
    const { url, init } = lastCall(fetchMock);
    expect(url).toContain('/service/staff/push/subscribe');
    expect(init.method).toBe('POST');
    expect(JSON.parse(String(init.body))).toEqual(body);
  });

  it('posts the unsubscribe body', async () => {
    const fetchMock = stubFetch(answer(204));
    await expect(unsubscribePush({ endpoint: 'e' })).resolves.toBeUndefined();
    const { url, init } = lastCall(fetchMock);
    expect(url).toContain('/service/staff/push/unsubscribe');
    expect(JSON.parse(String(init.body))).toEqual({ endpoint: 'e' });
  });

  it('throws the server code of a refusal', async () => {
    stubFetch(answer(422, { detail: { error: { code: 'invalid_push_subscription' } } }));
    await expect(subscribePush({ endpoint: 'e', keys: { p256dh: 'P', auth: 'A' } })).rejects.toMatchObject({
      code: 'invalid_push_subscription',
    });
    stubFetch(answer(409, { detail: { error: { code: 'push_not_enabled' } } }));
    await expect(subscribePush({ endpoint: 'e', keys: { p256dh: 'P', auth: 'A' } })).rejects.toBeInstanceOf(StaffApiError);
  });

  it('throws network when the request gets no answer', async () => {
    stubFetch(new TypeError('offline'));
    await expect(getPushConfig()).rejects.toMatchObject({ code: 'network' });
  });
});

const LANGUAGES: PortalLanguage[] = ['en', 'he'];

function renderView(language: PortalLanguage, state: PushState | null, error: string | null = null, busy = false): string {
  return renderToStaticMarkup(
    createElement(
      I18nextProvider,
      { i18n: createPortalI18n(language) },
      createElement(PushToggleView, { state, busy, error, onToggle: () => undefined }),
    ),
  );
}

describe('PushToggleView', () => {
  const texts = {
    en: { on: 'Browser alerts: On', off: 'Browser alerts: Off', label: 'Browser alerts' },
    he: { on: 'התראות בדפדפן: פעיל', off: 'התראות בדפדפן: כבוי', label: 'התראות בדפדפן' },
  } as const;

  for (const language of LANGUAGES) {
    describe(language, () => {
      const t = texts[language];
      const catalog = language === 'en' ? en : he;

      it('renders nothing while the state is unknown', () => {
        expect(renderView(language, null)).toBe('');
      });
      it('shows a pressed button when on', () => {
        const html = renderView(language, 'on');
        expect(html).toContain(t.on);
        expect(html).toContain('aria-pressed="true"');
        expect(html).not.toContain('disabled');
      });
      it('shows an unpressed button when off', () => {
        const html = renderView(language, 'off');
        expect(html).toContain(t.off);
        expect(html).toContain('aria-pressed="false"');
      });
      it('disables the button while a change is in progress', () => {
        expect(renderView(language, 'off', null, true)).toContain('disabled');
      });
      it('shows only a status line for unsupported', () => {
        const html = renderView(language, 'unsupported');
        expect(html).not.toContain('<button');
        expect(html).toContain(PUSH_STATUS_ID);
        expect(html).toContain(catalog.management.push.unsupported);
      });
      it('tells an iPhone user to add the site to the Home Screen', () => {
        const html = renderView(language, 'needs-install');
        expect(html).not.toContain('<button');
        expect(html).toContain(catalog.management.push.needsInstall);
      });
      it('shows a disabled button with the explanation when not configured', () => {
        const html = renderView(language, 'not-configured');
        expect(html).toContain('<button');
        expect(html).toContain('disabled');
        expect(html).not.toContain('aria-pressed');
        expect(html).toContain(`aria-describedby="${PUSH_STATUS_ID}"`);
        expect(html).toContain(catalog.management.push.notConfigured);
      });
      it('explains how to re-enable when denied', () => {
        const html = renderView(language, 'denied');
        expect(html).not.toContain('<button');
        expect(html).toContain(catalog.management.push.denied);
      });
      it('announces an error and links it to the button', () => {
        const html = renderView(language, 'off', 'Something failed');
        expect(html).toContain('role="alert"');
        expect(html).toContain('Something failed');
        expect(html).toContain(`aria-describedby="${PUSH_ERROR_ID}"`);
      });
    });
  }

  it('has the same push keys in en and he, and a text for each push error code', () => {
    expect(Object.keys(en.management.push).sort()).toEqual(Object.keys(he.management.push).sort());
    for (const code of ['invalid_push_subscription', 'push_not_enabled']) {
      expect(ERROR_CODES).toContain(code);
      for (const catalog of [en, he]) expect((catalog.errors as Record<string, string>)[code]).toBeTruthy();
    }
  });
});

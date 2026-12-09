// The container of the browser alerts control (task 30.34; R32.16 to R32.21). It reads the browser and the server
// config on load, and enables or disables push on the user's click. Permission is requested only inside the click
// handler, never on load. The state is per browser: it comes from this browser's own push subscription.
import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { getPushConfig, subscribePush, unsubscribePush } from '../api/staffPush';
import { isStaffApiError } from '../api/staff';
import { SERVICE_NAMESPACE } from './namespace';
import {
  isIosDevice,
  pushSubscribeBody,
  pushSupport,
  pushUnsubscribeBody,
  urlBase64ToUint8Array,
  type PushConfig,
  type PushEnv,
  type PushState,
} from './pushModel';
import { PushToggleView } from './pushToggleView';

/** The worker is served from the site root so that its scope is the whole site. */
export const PUSH_WORKER_URL = '/push-sw.js';

function hasPushApis(): boolean {
  return 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
}

function isStandalone(): boolean {
  const iosStandalone = (navigator as Navigator & { standalone?: boolean }).standalone === true;
  return iosStandalone || window.matchMedia('(display-mode: standalone)').matches;
}

async function currentSubscription(): Promise<PushSubscription | null> {
  const registration = await navigator.serviceWorker.getRegistration(PUSH_WORKER_URL);
  return registration ? registration.pushManager.getSubscription() : null;
}

function readEnv(serverEnabled: boolean | null, subscribed: boolean): PushEnv {
  const apis = hasPushApis();
  return {
    hasServiceWorker: 'serviceWorker' in navigator,
    hasPushManager: 'PushManager' in window,
    permission: apis ? Notification.permission : null,
    isIOS: isIosDevice(navigator.userAgent, navigator.platform, navigator.maxTouchPoints),
    standalone: isStandalone(),
    serverEnabled,
    subscribed,
  };
}

/** The error code of a failure: the server's code, the code of a refused subscription, else `generic`. */
function errorCodeOf(caught: unknown): string {
  if (isStaffApiError(caught)) return caught.code;
  // A browser refusal of `register` or `subscribe` (blocked, no push service) is a registration failure.
  if (caught instanceof Error && caught.message === 'invalid_push_subscription') return caught.message;
  return caught instanceof DOMException ? 'invalid_push_subscription' : 'generic';
}

export function PushToggle() {
  const { t } = useTranslation(SERVICE_NAMESPACE);
  const [state, setState] = useState<PushState | null>(null);
  const [config, setConfig] = useState<PushConfig | null>(null);
  const [busy, setBusy] = useState(false);
  const [errorCode, setErrorCode] = useState<string | null>(null);

  // Read this browser's subscription and the server config once. A failed config read leaves "off" (the
  // enable flow then reports the server's answer); an unreadable subscription counts as none.
  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    void (async () => {
      const unsupported = !hasPushApis();
      let loaded: PushConfig | null = null;
      if (!unsupported) {
        try {
          loaded = await getPushConfig(controller.signal);
        } catch {
          loaded = null;
        }
      }
      let subscribed = false;
      if (!unsupported) {
        try {
          subscribed = (await currentSubscription()) !== null;
        } catch {
          subscribed = false;
        }
      }
      if (!active) return;
      setConfig(loaded);
      setState(pushSupport(readEnv(unsupported ? null : (loaded?.enabled ?? null), subscribed)));
    })();
    return () => {
      active = false;
      controller.abort();
    };
  }, []);

  const enable = useCallback(async () => {
    if (!config?.enabled || !config.public_key) {
      setErrorCode('push_not_enabled');
      return;
    }
    // The only place permission is asked: inside the user's click.
    const permission = await Notification.requestPermission();
    if (permission !== 'granted') {
      setState(pushSupport(readEnv(true, false)));
      return;
    }
    const registration = await navigator.serviceWorker.register(PUSH_WORKER_URL, { scope: '/' });
    await navigator.serviceWorker.ready;
    const subscription =
      (await registration.pushManager.getSubscription()) ??
      (await registration.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: urlBase64ToUint8Array(config.public_key),
      }));
    const body = pushSubscribeBody(subscription.toJSON());
    if (!body) {
      await subscription.unsubscribe().catch(() => false);
      throw new Error('invalid_push_subscription');
    }
    try {
      await subscribePush(body);
    } catch (caught) {
      // Leave it off: the browser must not keep a subscription the server does not know.
      await subscription.unsubscribe().catch(() => false);
      throw caught;
    }
    setState('on');
  }, [config]);

  const disable = useCallback(async () => {
    const subscription = await currentSubscription();
    if (subscription) {
      const endpoint = subscription.endpoint;
      await subscription.unsubscribe();
      await unsubscribePush(pushUnsubscribeBody(endpoint));
    }
    setState('off');
  }, []);

  const onToggle = useCallback(() => {
    setBusy(true);
    setErrorCode(null);
    const run = state === 'on' ? disable() : enable();
    run
      .catch((caught: unknown) => {
        // A failed enable leaves it off. A failed disable has already dropped the browser subscription.
        setErrorCode(errorCodeOf(caught));
        setState('off');
      })
      .finally(() => setBusy(false));
  }, [state, enable, disable]);

  const error = errorCode ? t(`errors.${errorCode}`, { defaultValue: t('errors.generic') }) : null;
  return <PushToggleView state={state} busy={busy} error={error} onToggle={onToggle} />;
}

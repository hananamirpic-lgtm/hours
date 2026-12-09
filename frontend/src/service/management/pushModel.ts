// The pure logic of the browser alerts toggle (task 30.34; R32.16 to R32.21): which state the toggle is in, the
// key conversion Web Push needs, and the request bodies. No DOM access and no network: the container reads the
// browser into `PushEnv` and acts on the answer.

/** The states of the toggle. `off` and `on` are the two actionable ones. */
export type PushState = 'unsupported' | 'needs-install' | 'not-configured' | 'denied' | 'off' | 'on';

/** The permission values of `Notification.permission`. */
export type PushPermission = 'default' | 'granted' | 'denied';

/** What the browser and the server say, read once by the container. */
export interface PushEnv {
  hasServiceWorker: boolean;
  hasPushManager: boolean;
  /** `Notification.permission`, or null when there is no Notification API. */
  permission: PushPermission | null;
  isIOS: boolean;
  /** Running as an installed app (display-mode standalone, or `navigator.standalone` on iOS). */
  standalone: boolean;
  /** `enabled` of `GET /staff/push/config`; null while it is not known. */
  serverEnabled: boolean | null;
  /** True when this browser already holds a push subscription. */
  subscribed: boolean;
}

/** Whether the user can press the button to change the state. */
export function isPushActionable(state: PushState): boolean {
  return state === 'on' || state === 'off';
}

/**
 * The state of the toggle. Order matters: an iPhone or iPad outside the home screen has no `PushManager` at all,
 * so "needs install" is decided before "unsupported". A denied permission wins over "off" because the browser
 * will not ask again.
 */
export function pushSupport(env: PushEnv): PushState {
  if (env.isIOS && !env.standalone) return 'needs-install';
  if (!env.hasServiceWorker || !env.hasPushManager || env.permission === null) return 'unsupported';
  if (env.serverEnabled === false) return 'not-configured';
  if (env.permission === 'denied') return 'denied';
  if (env.subscribed && env.permission === 'granted') return 'on';
  return 'off';
}

/** An iPhone, iPad or iPod, including an iPad that reports itself as a Mac with a touch screen. */
export function isIosDevice(userAgent: string, platform: string, maxTouchPoints: number): boolean {
  if (/iPhone|iPad|iPod/i.test(userAgent)) return true;
  return platform === 'MacIntel' && maxTouchPoints > 1;
}

/** `applicationServerKey` from a base64url string (the VAPID public key) to the bytes `subscribe` wants. */
export function urlBase64ToUint8Array(key: string): Uint8Array<ArrayBuffer> {
  const padding = '='.repeat((4 - (key.length % 4)) % 4);
  const base64 = (key + padding).replace(/-/g, '+').replace(/_/g, '/');
  const raw = atob(base64);
  const bytes = new Uint8Array(new ArrayBuffer(raw.length));
  for (let index = 0; index < raw.length; index += 1) bytes[index] = raw.charCodeAt(index);
  return bytes;
}

/** `POST /staff/push/subscribe`. */
export interface PushSubscribeBody {
  endpoint: string;
  keys: { p256dh: string; auth: string };
}

/** `POST /staff/push/unsubscribe`. */
export interface PushUnsubscribeBody {
  endpoint: string;
}

/** The answer of `GET /staff/push/config`. */
export interface PushConfig {
  enabled: boolean;
  public_key: string;
}

/**
 * The subscribe body from `PushSubscription.toJSON()`, or null when the subscription lacks the endpoint or either
 * key (the server would refuse it with `invalid_push_subscription`).
 */
export function pushSubscribeBody(json: {
  endpoint?: string | null | undefined;
  keys?: Record<string, string> | null | undefined;
}): PushSubscribeBody | null {
  const endpoint = json.endpoint;
  const p256dh = json.keys?.p256dh;
  const auth = json.keys?.auth;
  if (!endpoint || !p256dh || !auth) return null;
  return { endpoint, keys: { p256dh, auth } };
}

/** The unsubscribe body for an endpoint. */
export function pushUnsubscribeBody(endpoint: string): PushUnsubscribeBody {
  return { endpoint };
}

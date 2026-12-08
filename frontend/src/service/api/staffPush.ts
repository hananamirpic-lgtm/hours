/**
 * The client of the browser alerts endpoints (task 30.34, R32.16 to R32.21): `GET /staff/push/config`,
 * `POST /staff/push/subscribe` and `POST /staff/push/unsubscribe`. Every Ticket_Staff role may call them.
 *
 * It sits on the existing `apiFetch`, so the staff bearer token and the refresh behaviour are the ones the Hours
 * screens use, and every failure is a `StaffApiError { code }` like the rest of the staff client. The request
 * bodies are built by the pure functions of `management/pushModel.ts`.
 */
import { ApiError, apiFetch, type RequestOptions } from '@/api/client';
import type { PushConfig, PushSubscribeBody, PushUnsubscribeBody } from '../management/pushModel';
import { ABORTED_CODE, GENERIC_CODE, NETWORK_CODE } from './portalFetch';
import { STAFF_PREFIX, StaffApiError, isErrorBody, staffErrorFromBody } from './staff';

const ERROR_STATUSES: readonly number[] = Array.from({ length: 200 }, (_, index) => 400 + index);

async function pushRequest(path: string, init: RequestOptions, signal?: AbortSignal): Promise<unknown> {
  const options: RequestOptions = { ...init, acceptStatuses: [...ERROR_STATUSES] };
  if (signal) options.signal = signal;
  try {
    return await apiFetch<unknown>(`${STAFF_PREFIX}/push${path}`, options);
  } catch (caught) {
    if (caught instanceof ApiError) throw new StaffApiError(caught.code ?? GENERIC_CODE);
    throw new StaffApiError(signal?.aborted ? ABORTED_CODE : NETWORK_CODE);
  }
}

/** `GET /staff/push/config`: whether the server sends push and the public key to subscribe with. */
export async function getPushConfig(signal?: AbortSignal): Promise<PushConfig> {
  const body = await pushRequest('/config', { method: 'GET' }, signal);
  if (isErrorBody(body) || body === null || body === undefined) throw staffErrorFromBody(body);
  const config = body as Partial<PushConfig>;
  return { enabled: config.enabled === true, public_key: typeof config.public_key === 'string' ? config.public_key : '' };
}

/** `POST /staff/push/subscribe` (204). A 422 is `invalid_push_subscription`, a 409 `push_not_enabled`. */
export async function subscribePush(body: PushSubscribeBody): Promise<void> {
  const answer = await pushRequest('/subscribe', { method: 'POST', body: JSON.stringify(body) });
  if (answer !== undefined) throw staffErrorFromBody(answer);
}

/** `POST /staff/push/unsubscribe` (204). */
export async function unsubscribePush(body: PushUnsubscribeBody): Promise<void> {
  const answer = await pushRequest('/unsubscribe', { method: 'POST', body: JSON.stringify(body) });
  if (answer !== undefined) throw staffErrorFromBody(answer);
}

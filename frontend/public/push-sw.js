/*
 * Service worker for browser alerts (Web Push) on new service tickets (task 30.34).
 * Served from the site root so its scope is "/". Plain JavaScript, no imports, no fetch, no caching.
 * It does two things only: show the notification a push carries, and open the ticket when it is clicked.
 */
'use strict';

var FALLBACK_TITLE = 'New service ticket / קריאת שירות חדשה';
var LIST_URL = '/tickets';

// Same-origin ticket paths only: "/tickets/..." with no protocol, no "//" and no backslash.
function safeUrl(value) {
  if (typeof value !== 'string') return LIST_URL;
  if (value.indexOf('/tickets/') !== 0) return LIST_URL;
  if (value.indexOf('//') !== -1 || value.indexOf('\\') !== -1 || value.indexOf(':') !== -1) return LIST_URL;
  return value;
}

function parsePayload(event) {
  try {
    var data = event.data ? event.data.json() : null;
    return data && typeof data === 'object' ? data : {};
  } catch (error) {
    return {};
  }
}

self.addEventListener('push', function (event) {
  var payload = parsePayload(event);
  var title = typeof payload.title === 'string' && payload.title ? payload.title : FALLBACK_TITLE;
  var options = {
    body: typeof payload.body === 'string' ? payload.body : '',
    data: { url: safeUrl(payload.url) },
    requireInteraction: payload.urgent === true,
    renotify: true,
  };
  // renotify needs a tag; without one the browser rejects the call.
  options.tag = typeof payload.tag === 'string' && payload.tag ? payload.tag : 'ticket';
  event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener('notificationclick', function (event) {
  event.notification.close();
  var url = safeUrl(event.notification.data && event.notification.data.url);
  var target = new URL(url, self.location.origin).href;
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(function (windows) {
      for (var i = 0; i < windows.length; i += 1) {
        var client = windows[i];
        if (new URL(client.url).origin !== self.location.origin) continue;
        var opened = typeof client.navigate === 'function' ? client.navigate(target) : Promise.resolve(client);
        return opened
          .then(function (navigated) {
            return (navigated || client).focus();
          })
          .catch(function () {
            return self.clients.openWindow(target);
          });
      }
      return self.clients.openWindow(target);
    }),
  );
});

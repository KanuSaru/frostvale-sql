"use strict";

// Service worker: makes the site installable and keeps the app shell (and Try's
// SQL engine) working offline. It never touches the API: that lives on another
// origin, and cross-origin or non-GET requests pass straight to the network.
//
// No version bump is needed when a deploy changes the shell. Online, the page and
// its code (HTML, JS, CSS, config, manifest) come network-first, so a deploy is
// picked up on the next visit exactly as without a service worker; the cache is
// only the offline fallback and is refreshed by every successful fetch. The big
// files that rarely change (vendor/sql.js, fonts, icons) are stale-while-revalidate:
// served from the cache at once and refreshed in the background, so a new copy is
// used from the visit after it was deployed.
// CACHE only needs a new name if the caching scheme itself changes; old caches
// are deleted on activate.
const CACHE = "frostvale-shell-v1";

const SHELL = [
  "./",
  "about/",
  "es/about/",
  "styles.css",
  "config.js",
  "manifest.webmanifest",
  "favicon.svg",
  "favicon-32.png",
  "apple-touch-icon.png",
  "icons/icon-192.png",
  "icons/icon-512.png",
  "icons/icon-512-maskable.png",
  "fonts/fonts.css",
  "fonts/atkinson-hyperlegible-400-latin.woff2",
  "fonts/atkinson-hyperlegible-700-latin.woff2",
  "fonts/im-fell-english-400-latin.woff2",
  "fonts/im-fell-english-400-italic-latin.woff2",
  "fonts/jetbrains-mono-variable-latin.woff2",
  "js/i18n.js",
  "js/sqlrunner.js",
  "js/editor.js",
  "js/format.js",
  "js/diagram.js",
  "js/app.js",
  "js/pwa.js",
  "vendor/sql.js/sql-wasm.js",
  "vendor/sql.js/sql-wasm.wasm",
];

const SCOPE = new URL("./", self.location).href;
const ROOT = new URL("./", self.location).pathname;
const SLOW_CHANGING = ["vendor/", "fonts/", "icons/"].map(p => ROOT + p);
// The About pages, kept for offline use under their own addresses.
const ABOUT = ["about/", "es/about/"].map(p => ROOT + p);
// The app's addresses: each is a copy of index.html, and any of them refreshes the one offline copy, kept
// under "./". Not every navigation: opening /llms.txt or /og.png in a tab is one too.
const APP = /^(es\/)?((challenges\/\d+|leaderboard|groups)\/)?$/;
function appPage(path) {
  return path.startsWith(ROOT) && APP.test(path.slice(ROOT.length));
}

self.addEventListener("install", event => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    // cache: "reload" skips the HTTP cache, so the copies stored are the deployed ones.
    await cache.addAll(SHELL.map(url => new Request(url, { cache: "reload" })));
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", event => {
  event.waitUntil((async () => {
    const names = await caches.keys();
    await Promise.all(names.filter(n => n.startsWith("frostvale-") && n !== CACHE).map(n => caches.delete(n)));
    await self.clients.claim();
  })());
});

function cacheable(response) {
  return response && response.ok && response.type === "basic";
}

async function store(key, response) {
  if (!cacheable(response)) return;
  const cache = await caches.open(CACHE);
  await cache.put(key, response);
}

// The page: network-first, falling back to a cached copy. The About pages have their
// own copies. Every page of the app (/es/, /challenges/3/, /leaderboard/…) is a copy of
// index.html that reads its view (and language) from the address, so offline any of them
// opens from the one copy under "./", which the last visit to any of them refreshed: it
// stays in step with the app's code, which is refreshed on every visit too.
async function navigate(event) {
  const path = new URL(event.request.url).pathname.replace(/index\.html$/, "");
  const key = ABOUT.includes(path) ? new URL(path, SCOPE).href : appPage(path) ? SCOPE : null;
  try {
    const response = await fetch(event.request);
    if (key) event.waitUntil(store(key, response.clone()));
    return response;
  } catch (err) {
    const cached = (key && await caches.match(key)) || await caches.match(SCOPE);
    if (cached) return cached;
    throw err;
  }
}

async function networkFirst(event) {
  try {
    const response = await fetch(event.request);
    event.waitUntil(store(event.request, response.clone()));
    return response;
  } catch (err) {
    const cached = await caches.match(event.request);
    if (cached) return cached;
    throw err;
  }
}

async function staleWhileRevalidate(event) {
  const cached = await caches.match(event.request);
  const refresh = fetch(event.request).then(async response => {
    await store(event.request, response.clone());
    return response;
  });
  if (cached) {
    event.waitUntil(refresh.catch(() => {}));
    return cached;
  }
  return refresh;
}

self.addEventListener("fetch", event => {
  const { request } = event;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return; // the API and any CDN: untouched
  if (!url.href.startsWith(SCOPE)) return;
  if (request.headers.has("range")) return;

  if (request.mode === "navigate") {
    event.respondWith(navigate(event));
  } else if (SLOW_CHANGING.some(p => url.pathname.startsWith(p))) {
    event.respondWith(staleWhileRevalidate(event));
  } else {
    event.respondWith(networkFirst(event));
  }
});

"use strict";

// Registers the service worker (sw.js), which makes the site installable and
// keeps the shell and Try's SQL engine available offline. Service workers need
// a secure origin: https, or localhost while developing.
(function () {
  if (!("serviceWorker" in navigator)) return;
  const local = location.hostname === "localhost" || location.hostname === "127.0.0.1";
  if (location.protocol !== "https:" && !local) return;
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(() => {}); // the site works without it
  });
})();

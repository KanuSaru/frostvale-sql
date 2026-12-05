"use strict";

// Runs SQLite (sql.js) in a background worker, so a query that never ends,
// like a recursion without a stop condition, can be stopped without freezing the page.
window.SVSqlRunner = (function () {
  // The site serves its own copy (vendor/sql.js), so an ad blocker or a network that blocks
  // jsDelivr doesn't take Try down; the CDN build is only the fallback.
  const HERE = document.currentScript ? document.currentScript.src : document.baseURI;
  const SOURCES = [
    { script: new URL("../vendor/sql.js/sql-wasm.js", HERE).href, base: new URL("../vendor/sql.js/", HERE).href },
    { script: "https://cdn.jsdelivr.net/npm/sql.js@1.10.3/dist/sql-asm.js", base: "" },
  ];
  const LOAD_LIMIT = 120000; // the engine download, on a slow connection

  const WORKER = `
let ready;
onmessage = e => {
  const msg = e.data;
  if (msg.type === "init") {
    ready = (async () => {
      let lastErr = "no source";
      for (const src of msg.sources) {
        try {
          self.initSqlJs = undefined;
          importScripts(src.script);
          return await initSqlJs(src.base ? { locateFile: f => src.base + f } : undefined);
        } catch (err) { lastErr = String((err && err.message) || err); }
      }
      throw new Error(lastErr);
    })();
    ready.then(() => postMessage({ type: "ready" }), err => postMessage({ type: "failed", error: String(err) }));
    return;
  }
  const { id, schema, sql, limit } = msg;
  ready.then(SQL => {
    const db = new SQL.Database();
    try {
      if (schema) db.run(schema);
      const res = db.exec(sql);
      const last = res.length ? res[res.length - 1] : { columns: [], values: [] };
      postMessage({ id, ok: true, statements: res.length, columns: last.columns, values: last.values.slice(0, limit), total: last.values.length });
    } catch (err) {
      postMessage({ id, ok: false, error: String((err && err.message) || err) });
    } finally {
      db.close();
    }
  });
};`;

  const unavailable = () => Object.assign(new Error("unavailable"), { unavailable: true });

  function create() {
    const url = URL.createObjectURL(new Blob([WORKER], { type: "text/javascript" }));
    const pending = new Map();
    let worker = null, seq = 0, loaded = null;

    function failAll(error) {
      for (const p of pending.values()) { clearTimeout(p.timer); p.reject(error); }
      pending.clear();
    }

    // Starts a worker and resolves once its engine has loaded. Only queries get the short
    // timeout; downloading the engine never counts against it.
    function spawn() {
      loaded = new Promise((resolve, reject) => {
        const limit = setTimeout(() => { worker.terminate(); reject(unavailable()); }, LOAD_LIMIT);
        try { worker = new Worker(url); } catch (e) { clearTimeout(limit); reject(unavailable()); return; }
        worker.onmessage = e => {
          const d = e.data;
          if (d.type === "ready") { clearTimeout(limit); resolve(); return; }
          if (d.type === "failed") { clearTimeout(limit); reject(unavailable()); return; }
          const p = pending.get(d.id);
          if (!p) return;
          pending.delete(d.id);
          clearTimeout(p.timer);
          p.resolve(d);
        };
        worker.onerror = e => {
          if (e && e.preventDefault) e.preventDefault();
          clearTimeout(limit);
          reject(unavailable());
          failAll(unavailable());
        };
        worker.postMessage({ type: "init", sources: SOURCES });
      });
      loaded.catch(() => {}); // callers see the failure through ready or run
      return loaded;
    }

    // Resolves to {statements, columns, values, total}; rejects with .timeout or .unavailable,
    // or resolves with ok:false and an SQLite error message.
    async function run(schema, sql, { limit = 200, timeout = 3000 } = {}) {
      await loaded;
      const id = ++seq;
      return new Promise((resolve, reject) => {
        const timer = setTimeout(() => {
          pending.delete(id);
          worker.terminate();
          failAll(Object.assign(new Error("restarted"), { timeout: true }));
          spawn(); // from the browser cache now, so it is quick
          reject(Object.assign(new Error("timeout"), { timeout: true }));
        }, timeout);
        pending.set(id, { resolve, reject, timer });
        worker.postMessage({ id, schema, sql, limit });
      });
    }

    const ready = spawn().then(() => true);
    return { run, ready };
  }

  return { create };
})();

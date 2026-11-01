"use strict";

// Runs SQLite (sql.js) in a background worker, so a query that never ends,
// like a recursion without a stop condition, can be stopped without freezing the page.
window.SVSqlRunner = (function () {
  const SQLJS_URL = "https://cdn.jsdelivr.net/npm/sql.js@1.10.3/dist/sql-asm.js";
  const WORKER = `
importScripts(${JSON.stringify(SQLJS_URL)});
const ready = initSqlJs();
onmessage = e => {
  const { id, schema, sql, limit } = e.data;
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
  }, err => postMessage({ id, ok: false, fatal: true, error: String(err) }));
};`;

  function create() {
    const url = URL.createObjectURL(new Blob([WORKER], { type: "text/javascript" }));
    const pending = new Map();
    let worker = null, seq = 0, broken = false;

    function failAll(error) {
      for (const p of pending.values()) { clearTimeout(p.timer); p.reject(error); }
      pending.clear();
    }
    function spawn() {
      try { worker = new Worker(url); } catch (e) { broken = true; return; }
      worker.onmessage = e => {
        const p = pending.get(e.data.id);
        if (!p) return;
        pending.delete(e.data.id);
        clearTimeout(p.timer);
        if (e.data.fatal) { broken = true; p.reject(Object.assign(new Error(e.data.error), { unavailable: true })); }
        else p.resolve(e.data);
      };
      worker.onerror = e => {
        if (e && e.preventDefault) e.preventDefault();
        broken = true; // the engine couldn't load (offline, or the CDN is blocked)
        failAll(Object.assign(new Error("unavailable"), { unavailable: true }));
      };
    }
    spawn();

    // Resolves to {statements, columns, values, total}; rejects with .timeout or .unavailable,
    // or resolves with ok:false and an SQLite error message.
    function run(schema, sql, { limit = 200, timeout = 3000 } = {}) {
      if (broken) return Promise.reject(Object.assign(new Error("unavailable"), { unavailable: true }));
      const id = ++seq;
      return new Promise((resolve, reject) => {
        const timer = setTimeout(() => {
          pending.delete(id);
          worker.terminate();
          failAll(Object.assign(new Error("restarted"), { timeout: true }));
          spawn();
          reject(Object.assign(new Error("timeout"), { timeout: true }));
        }, timeout);
        pending.set(id, { resolve, reject, timer });
        worker.postMessage({ id, schema, sql, limit });
      });
    }

    // The first load downloads the engine, so it gets a longer timeout.
    const ready = run("", "SELECT 1", { limit: 1, timeout: 30000 }).then(r => {
      if (!r.ok) throw Object.assign(new Error(r.error), { unavailable: true });
      return true;
    });
    ready.catch(() => {}); // callers handle failure; this only keeps it from being reported as unhandled

    return { run, ready };
  }

  return { create };
})();

"use strict";

// A small SQL editor: a transparent <textarea> on top of a highlighted <pre>.
// Typing stays native (undo, IME, mobile keyboards), and the layer underneath
// paints keywords, tables, columns, strings and numbers. Autocomplete suggests
// table and column names from the current database plus SQL keywords.
window.SVEditor = (function () {
  const KEYWORDS = [
    "SELECT", "FROM", "WHERE", "AND", "OR", "NOT", "IN", "IS", "NULL", "AS", "ON", "JOIN", "LEFT", "INNER",
    "CROSS", "OUTER", "GROUP", "BY", "ORDER", "HAVING", "LIMIT", "OFFSET", "DISTINCT", "UNION", "ALL", "EXCEPT",
    "INTERSECT", "WITH", "RECURSIVE", "CASE", "WHEN", "THEN", "ELSE", "END", "EXISTS", "BETWEEN", "LIKE", "ASC",
    "DESC", "OVER", "PARTITION", "ROWS", "RANGE", "PRECEDING", "FOLLOWING", "CURRENT", "ROW", "UNBOUNDED", "CAST",
    "INTEGER", "TEXT", "REAL", "TRUE", "FALSE",
  ];
  const FUNCTIONS = [
    "COUNT", "SUM", "AVG", "MIN", "MAX", "ROUND", "ABS", "COALESCE", "IFNULL", "NULLIF", "LENGTH", "LOWER",
    "UPPER", "SUBSTR", "TRIM", "REPLACE", "ROW_NUMBER", "RANK", "DENSE_RANK", "LAG", "LEAD", "FIRST_VALUE",
    "LAST_VALUE", "NTILE", "JULIANDAY", "DATE", "STRFTIME", "GROUP_CONCAT",
  ];
  const KW = new Set(KEYWORDS);
  const FN = new Set(FUNCTIONS);
  const TOKEN = /(--[^\n]*)|(\/\*[\s\S]*?(?:\*\/|$))|('(?:[^']|'')*'?)|("(?:[^"]|"")*"?)|(\b\d+(?:\.\d+)?\b)|([A-Za-z_][A-Za-z0-9_]*)|(\s+)|([^\sA-Za-z0-9_'"]+)/g;
  const esc = s => s.replace(/[&<>]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));

  function tokenize(text) {
    const out = [];
    TOKEN.lastIndex = 0;
    let m;
    while ((m = TOKEN.exec(text))) {
      const kind = m[1] || m[2] ? "com" : m[3] ? "str" : m[4] ? "qid" : m[5] ? "num" : m[6] ? "word" : m[7] ? "ws" : "op";
      out.push({ kind, text: m[0], start: m.index });
      if (!m[0].length) TOKEN.lastIndex++;
    }
    return out;
  }

  function create(textarea, opts = {}) {
    const root = textarea.closest(".ce");
    const layer = root.querySelector(".ce-hl");
    const pop = root.querySelector(".ce-pop");
    let tables = [], tableSet = new Set(), columnSet = new Set(), columnsOf = {};
    let items = [], active = 0, fragStart = 0;
    const labels = opts.labels || (() => ({ table: "table", column: "column", keyword: "keyword", function: "function" }));

    function classify(tok) {
      if (tok.kind !== "word") return tok.kind;
      const upper = tok.text.toUpperCase();
      if (FN.has(upper)) return "fn";
      if (KW.has(upper)) return "kw";
      if (tableSet.has(tok.text.toLowerCase())) return "tb";
      if (columnSet.has(tok.text.toLowerCase())) return "col";
      return "id";
    }

    function paint(caretAt) {
      const text = textarea.value;
      let html = "";
      for (const tok of tokenize(text)) {
        const cls = classify(tok);
        if (caretAt != null && caretAt >= tok.start && caretAt <= tok.start + tok.text.length && !html.includes("ce-caret")) {
          const cut = caretAt - tok.start;
          html += `<span class="t-${cls}">${esc(tok.text.slice(0, cut))}</span><span class="ce-caret"></span><span class="t-${cls}">${esc(tok.text.slice(cut))}</span>`;
        } else {
          html += `<span class="t-${cls}">${esc(tok.text)}</span>`;
        }
      }
      if (caretAt != null && !html.includes("ce-caret")) html += '<span class="ce-caret"></span>';
      layer.innerHTML = html + "\n";
      textarea.style.height = "auto";
      textarea.style.height = Math.max(textarea.scrollHeight, 170) + "px";
    }

    // ---- autocomplete ----
    function context() {
      const pos = textarea.selectionStart;
      if (pos !== textarea.selectionEnd) return null;
      const before = textarea.value.slice(0, pos);
      const toks = tokenize(before);
      const last = toks[toks.length - 1];
      if (last && (last.kind === "com" || last.kind === "str" || last.kind === "qid")) return null;
      const m = before.match(/(?:([A-Za-z_][A-Za-z0-9_]*)\.)?([A-Za-z_][A-Za-z0-9_]*)?$/);
      return { pos, qualifier: m && m[1] ? m[1].toLowerCase() : null, frag: (m && m[2]) || "", dotted: !!(m && m[1]) };
    }

    function candidates(ctx, forced) {
      const frag = ctx.frag.toLowerCase();
      if (!forced && !ctx.dotted && frag.length < 1) return [];
      const L = labels();
      let pool = [];
      if (ctx.dotted) {
        const cols = columnsOf[ctx.qualifier] || [...columnSet];
        pool = cols.map(n => ({ text: n, kind: "col", tag: L.column }));
      } else {
        pool = [
          ...tables.map(tb => ({ text: tb.name, kind: "tb", tag: L.table })),
          ...[...columnSet].map(n => ({ text: n, kind: "col", tag: L.column })),
          ...KEYWORDS.map(k => ({ text: k, kind: "kw", tag: L.keyword })),
          ...FUNCTIONS.map(f => ({ text: f, kind: "fn", tag: L.function })),
        ];
      }
      const seen = new Set();
      const rank = { tb: 0, col: 1, fn: 2, kw: 3 };
      return pool
        .filter(c => c.text.toLowerCase().startsWith(frag) && !seen.has(c.kind + c.text) && seen.add(c.kind + c.text))
        .filter(c => !(c.text.toLowerCase() === frag && !forced))
        .sort((a, b) => rank[a.kind] - rank[b.kind] || a.text.length - b.text.length || a.text.localeCompare(b.text))
        .slice(0, 8);
    }

    function close() {
      pop.hidden = true;
      items = [];
      textarea.setAttribute("aria-expanded", "false");
      textarea.removeAttribute("aria-activedescendant");
    }

    function open(forced) {
      const ctx = context();
      if (!ctx) return close();
      items = candidates(ctx, forced);
      if (!items.length) return close();
      fragStart = ctx.pos - ctx.frag.length;
      active = 0;
      paint(ctx.pos);
      const caret = layer.querySelector(".ce-caret");
      pop.innerHTML = items.map((it, i) =>
        `<li id="ce-opt-${i}" role="option" class="t-${it.kind}${i === active ? " on" : ""}" aria-selected="${i === active}" data-i="${i}"><span>${esc(it.text)}</span><small>${esc(it.tag)}</small></li>`
      ).join("");
      pop.hidden = false;
      // Stay inside the editor so the toolbar under it is never covered:
      // open below the caret line, or above it when there's more room there, and scroll if needed.
      const box = getComputedStyle(textarea);
      const lineH = parseFloat(box.lineHeight) || 22;
      const caretTop = caret ? caret.offsetTop : parseFloat(box.paddingTop) || 14; // the first line, under the lights
      const below = root.clientHeight - (caretTop + lineH) - 6;
      const above = caretTop - 6;
      pop.style.maxHeight = "none";
      const natural = pop.offsetHeight;
      const maxLeft = Math.max(0, root.clientWidth - pop.offsetWidth - 8);
      pop.style.left = Math.min(caret ? caret.offsetLeft : parseFloat(box.paddingLeft) || 16, maxLeft) + "px";
      if (below >= Math.min(natural, 120) || below >= above) {
        pop.style.maxHeight = Math.max(56, below) + "px";
        pop.style.top = (caretTop + lineH) + "px";
      } else {
        const h = Math.min(natural, Math.max(56, above));
        pop.style.maxHeight = h + "px";
        pop.style.top = Math.max(2, caretTop - h) + "px";
      }
      textarea.setAttribute("aria-expanded", "true");
      textarea.setAttribute("aria-activedescendant", "ce-opt-0");
    }

    function move(delta) {
      if (!items.length) return;
      active = (active + delta + items.length) % items.length;
      pop.querySelectorAll("li").forEach((li, i) => {
        li.classList.toggle("on", i === active);
        li.setAttribute("aria-selected", String(i === active));
        if (i === active) li.scrollIntoView({ block: "nearest" });
      });
      textarea.setAttribute("aria-activedescendant", "ce-opt-" + active);
    }

    function insert(text, from, to) {
      textarea.focus();
      textarea.setSelectionRange(from, to);
      let ok = false;
      try { ok = document.execCommand("insertText", false, text); } catch (e) { ok = false; }
      if (!ok) {
        textarea.setRangeText(text, from, to, "end");
        textarea.dispatchEvent(new Event("input", { bubbles: true }));
      }
    }

    function accept(i = active) {
      const it = items[i];
      if (!it) return;
      const text = it.kind === "fn" ? it.text + "(" : it.text;
      const end = textarea.selectionStart;
      close();
      insert(text, fragStart, end);
      if (opts.onChange) opts.onChange(textarea.value);
    }

    textarea.setAttribute("role", "combobox");
    textarea.setAttribute("aria-autocomplete", "list");
    textarea.setAttribute("aria-controls", pop.id);
    textarea.setAttribute("aria-expanded", "false");

    textarea.addEventListener("input", e => {
      paint();
      if (opts.onChange) opts.onChange(textarea.value);
      if (e.inputType && e.inputType.startsWith("insert") && e.inputType !== "insertLineBreak") open(false);
      else close();
    });
    textarea.addEventListener("keydown", e => {
      const mod = e.ctrlKey || e.metaKey;
      if (!pop.hidden && !e.altKey) { // Alt+arrows belong to the page (change challenge)
        if (e.key === "ArrowDown") { e.preventDefault(); return move(1); }
        if (e.key === "ArrowUp") { e.preventDefault(); return move(-1); }
        if (e.key === "Enter" || e.key === "Tab") { e.preventDefault(); return accept(); }
        if (e.key === "Escape") { e.preventDefault(); return close(); }
      }
      if (mod && e.key === "Enter") { e.preventDefault(); close(); if (opts.onRun) opts.onRun(); return; }
      if (mod && (e.key === " " || e.code === "Space")) { e.preventDefault(); return open(true); }
      if (e.key === "Tab" && !e.shiftKey && !mod) {
        e.preventDefault();
        insert("  ", textarea.selectionStart, textarea.selectionEnd);
      }
    });
    textarea.addEventListener("blur", () => setTimeout(close, 120));
    textarea.addEventListener("click", close);
    textarea.addEventListener("scroll", () => { layer.scrollTop = textarea.scrollTop; });
    pop.addEventListener("pointerdown", e => {
      const li = e.target.closest("li");
      if (!li) return;
      e.preventDefault();
      accept(+li.dataset.i);
    });
    if (window.ResizeObserver) new ResizeObserver(() => paint()).observe(root);

    return {
      setSchema(next) {
        tables = next || [];
        tableSet = new Set(tables.map(tb => tb.name.toLowerCase()));
        columnSet = new Set();
        columnsOf = {};
        for (const tb of tables) {
          columnsOf[tb.name.toLowerCase()] = tb.columns.map(c => c.name);
          tb.columns.forEach(c => columnSet.add(c.name.toLowerCase()));
        }
        paint();
      },
      setValue(v) { textarea.value = v || ""; close(); paint(); },
      getValue() { return textarea.value; },
      focus() { textarea.focus(); },
      // Puts text at the caret (or over the selection), with a space before it after a word.
      insertAtCaret(text) {
        const from = textarea.selectionStart, to = textarea.selectionEnd;
        const before = textarea.value.slice(0, from);
        insert((/[\w)]$/.test(before) ? " " : "") + text, from, to);
        close();
      },
      refresh() { paint(); },
    };
  }

  return { create, tokenize };
})();

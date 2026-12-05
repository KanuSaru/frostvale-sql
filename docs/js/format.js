"use strict";

// Lays out a query: one clause per line, AND/OR in WHERE on their own lines, subqueries indented,
// keywords in capitals. It only changes whitespace and the case of keywords; strings, quoted
// names and comments come out exactly as they went in.
(function (root) {
  const UPPER = new Set(("select from where group by having order limit offset join left right inner outer cross full " +
    "natural on using as and or not in is null like glob between exists distinct union all except intersect with " +
    "recursive case when then else end asc desc over partition rows range preceding following unbounded current " +
    "row filter escape cast collate").split(" "));
  const CLAUSE = new Set(["select", "from", "where", "group", "having", "order", "limit", "union", "except", "intersect"]);
  const JOIN_START = new Set(["join", "left", "right", "inner", "cross", "full", "natural"]);

  function tokenize(sql) {
    const out = [];
    let i = 0;
    const n = sql.length;
    while (i < n) {
      const ch = sql[i], rest = sql.slice(i);
      let m;
      if (/\s/.test(ch)) { m = /^\s+/.exec(rest); out.push({ type: "space", text: m[0] }); }
      else if (rest.startsWith("--")) { m = /^--[^\n]*/.exec(rest); out.push({ type: "line", text: m[0] }); }
      else if (rest.startsWith("/*")) { const end = sql.indexOf("*/", i + 2); const text = end < 0 ? rest : sql.slice(i, end + 2); out.push({ type: "block", text }); i += text.length; continue; }
      else if (/[xX]/.test(ch) && sql[i + 1] === "'") { m = /^[xX]'[^']*'?/.exec(rest); out.push({ type: "str", text: m[0] }); }
      else if (/[:@$]/.test(ch) && /[A-Za-z_0-9]/.test(sql[i + 1] || "")) { m = /^[:@$][A-Za-z_0-9]+/.exec(rest); out.push({ type: "num", text: m[0] }); }
      else if (ch === "'") { m = /^'(?:[^']|'')*'?/.exec(rest); out.push({ type: "str", text: m[0] }); }
      else if (ch === '"') { m = /^"(?:[^"]|"")*"?/.exec(rest); out.push({ type: "qid", text: m[0] }); }
      else if (ch === "`") { m = /^`(?:[^`]|``)*`?/.exec(rest); out.push({ type: "qid", text: m[0] }); }
      else if (ch === "[") { m = /^\[[^\]]*\]?/.exec(rest); out.push({ type: "qid", text: m[0] }); }
      else if (/[0-9]/.test(ch) || (ch === "." && /[0-9]/.test(sql[i + 1] || ""))) {
        m = /^(?:0x[0-9a-f]+|[0-9]*\.?[0-9]+(?:e[+-]?[0-9]+)?\.?)/i.exec(rest); out.push({ type: "num", text: m[0] });
      }
      else if (/[A-Za-z_\u0080-￿]/.test(ch)) { m = /^[A-Za-z_\u0080-￿0-9$]+/.exec(rest); out.push({ type: "word", text: m[0] }); }
      else if ("(),;.".includes(ch)) { m = [ch]; out.push({ type: ch, text: ch }); }
      else { m = /^(?:->>|->|\|\||<=|>=|<>|!=|==|<<|>>|[^\sA-Za-z0-9_'"`[(),;.])/.exec(rest); out.push({ type: "op", text: m[0] }); }
      i += m[0].length;
    }
    return out;
  }

  function format(sql) {
    const all = tokenize(sql);
    all.forEach((tk, k) => { tk.tight = k > 0 && all[k - 1].type !== "space"; });
    const toks = all.filter(tk => tk.type !== "space");
    const lower = tk => (tk && tk.type === "word" ? tk.text.toLowerCase() : "");
    let out = "";
    let indent = 0;                  // block depth: subqueries and CTE bodies
    const parens = [];               // for each open "(": "block" or "inline"
    let caseDepth = 0, between = false, inCond = false;
    const pad = () => "  ".repeat(indent);
    const newline = (extra = "") => { out = out.replace(/[ ]+$/, ""); if (out && !out.endsWith("\n")) out += "\n"; out += pad() + extra; };
    const inline = () => parens.length && parens[parens.length - 1] === "inline";

    toks.forEach((tk, k) => {
      const prev = toks[k - 1], next = toks[k + 1];
      const w = lower(tk);
      let text = tk.text;
      if (tk.type === "word" && UPPER.has(w) && !(prev && prev.type === ".") && lower(prev) !== "as") text = text.toUpperCase();

      // where this token starts
      let lineStart = false;
      if (tk.type === "word" && !inline() && !caseDepth) {
        if (CLAUSE.has(w) || w === "with") {
          if (!(w === "select" && prev && prev.type === "(") && !(w === "all" && lower(prev) === "union")) lineStart = true;
          inCond = w === "where" || w === "having";
        } else if (JOIN_START.has(w) && !JOIN_START.has(lower(prev))) {
          lineStart = true; inCond = false;
        } else if (w === "on") inCond = true;
        else if ((w === "and" || w === "or") && inCond && !between) { newline("  "); out += text; return; }
      }
      if (w === "between") between = true;
      else if (w === "and" && between) between = false;
      if (w === "case") caseDepth++;
      if (w === "end" && caseDepth) caseDepth--;

      if (tk.type === "line") { out += (out && !/\s$/.test(out) ? " " : "") + text; out += "\n" + pad(); return; }
      if (lineStart) { newline(); out += text; return; }

      if (tk.type === "(") {
        const starts = lower(next) === "select" || lower(next) === "with";
        // a call like count(*) or CAST(...) stays as written: SQLite names an unaliased column after its text
        const fn = prev && (prev.type === "word" || prev.type === "qid") && tk.tight;
        out += (out && !/[\s(]$/.test(out) && !fn ? " " : "") + "(";
        parens.push(starts ? "block" : "inline");
        if (starts) { indent++; newline(); }
        return;
      }
      if (tk.type === ")") {
        const kind = parens.pop();
        if (kind === "block") { indent = Math.max(0, indent - 1); newline(")"); }
        else out = out.replace(/[ ]+$/, "") + ")";
        return;
      }
      if (tk.type === ",") { out = out.replace(/[ ]+$/, "") + ","; return; }
      if (tk.type === ";") {
        // after a line comment the newline must stay, or the ; would end up inside the comment
        out = /--[^\n]*\n[ ]*$/.test(out) ? out.replace(/[ ]+$/, "") : out.replace(/\s+$/, "");
        out += ";\n"; indent = 0; parens.length = 0; return;
      }
      if (tk.type === ".") { out = out.replace(/[ ]+$/, "") + "."; return; }
      const glue = !out || /[\s(.]$/.test(out);
      out += (glue ? "" : " ") + text;
    });
    return out.replace(/[ ]+$/gm, "").replace(/^\n+/, "").replace(/\n{3,}/g, "\n\n").trimEnd();
  }

  const api = { format, tokenize };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.SVFormat = api;
})(typeof window !== "undefined" ? window : globalThis);

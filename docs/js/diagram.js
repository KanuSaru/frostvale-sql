"use strict";

// Draws the database as boxes and arrows from the table metadata the API sends.
// Tables are laid out in columns: a table sits one column to the right of every
// table it references, so arrows point left, from a foreign key to the key it uses.
window.SVDiagram = (function () {
  const ROW = 20, HEAD = 30, PAD = 12, GAP_X = 72, GAP_Y = 22, CHAR = 7.3;
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  function layout(tables) {
    const byName = Object.fromEntries(tables.map(t => [t.name, t]));
    const depth = {};
    const visiting = new Set();
    function d(name) {
      if (name in depth) return depth[name];
      if (visiting.has(name)) return 0;
      visiting.add(name);
      const parents = byName[name].columns.map(c => c.ref && c.ref.table).filter(p => p && p !== name && byName[p]);
      depth[name] = parents.length ? 1 + Math.max(...parents.map(d)) : 0;
      visiting.delete(name);
      return depth[name];
    }
    tables.forEach(t => d(t.name));

    const layers = [];
    tables.forEach(t => (layers[depth[t.name]] = layers[depth[t.name]] || []).push(t));
    const pos = {};
    let x = 0;
    layers.forEach((layer, li) => {
      // Order each column by the average position of the tables it references, to limit crossings.
      if (li > 0) {
        const center = t => {
          const ys = t.columns.map(c => c.ref && pos[c.ref.table]).filter(Boolean).map(p => p.y + p.h / 2);
          return ys.length ? ys.reduce((a, b) => a + b, 0) / ys.length : Infinity;
        };
        layer.sort((a, b) => center(a) - center(b));
      }
      const width = Math.max(...layer.map(t => Math.max(150, PAD * 2 + CHAR * Math.max(
        t.name.length + 6, ...t.columns.map(c => c.name.length + 3 + (c.type || "").length)))));
      let y = 0;
      layer.forEach(t => {
        const h = HEAD + t.columns.length * ROW + 6;
        pos[t.name] = { x, y, w: width, h };
        y += h + GAP_Y;
      });
      x += width + GAP_X;
    });
    const W = Math.max(...Object.values(pos).map(p => p.x + p.w)) + 40;
    const H = Math.max(...Object.values(pos).map(p => p.y + p.h)) + 8;
    return { pos, W, H };
  }

  function rowY(p, t, column) {
    const i = t.columns.findIndex(c => c.name === column);
    return p.y + HEAD + Math.max(i, 0) * ROW + ROW / 2 + 2;
  }

  function render(container, tables, text) {
    if (!tables || !tables.length) { container.innerHTML = ""; return; }
    const { pos, W, H } = layout(tables);
    const byName = Object.fromEntries(tables.map(t => [t.name, t]));
    let edges = "", boxes = "";

    for (const t of tables) {
      const p = pos[t.name];
      for (const c of t.columns) {
        if (!c.ref || !byName[c.ref.table]) continue;
        const q = pos[c.ref.table];
        const y1 = rowY(p, t, c.name), y2 = rowY(q, byName[c.ref.table], c.ref.column);
        if (c.ref.table === t.name) {
          const x = p.x + p.w;
          edges += `<path class="dg-edge" d="M${x} ${y1} C ${x + 34} ${y1}, ${x + 34} ${y2}, ${x} ${y2}" marker-end="url(#dg-arrow)"/>`;
        } else {
          const x1 = p.x, x2 = q.x + q.w, mid = (x1 + x2) / 2;
          edges += `<path class="dg-edge" d="M${x1} ${y1} C ${mid} ${y1}, ${mid} ${y2}, ${x2} ${y2}" marker-end="url(#dg-arrow)"/>`;
        }
        edges += `<circle class="dg-dot" cx="${c.ref.table === t.name ? p.x + p.w : p.x}" cy="${y1}" r="3"/>`;
      }
      boxes += `<g class="dg-table"><rect class="dg-box" x="${p.x}" y="${p.y}" width="${p.w}" height="${p.h}" rx="8"/>`;
      boxes += `<path class="dg-head" d="M${p.x} ${p.y + 8} a8 8 0 0 1 8 -8 h${p.w - 16} a8 8 0 0 1 8 8 v${HEAD - 8} h${-p.w} z"/>`;
      boxes += `<text class="dg-name" x="${p.x + PAD}" y="${p.y + 20}">${esc(t.name)}</text>`;
      boxes += `<text class="dg-count" x="${p.x + p.w - PAD}" y="${p.y + 20}" text-anchor="end">${esc(text.rows(t.rows))}</text>`;
      t.columns.forEach((c, i) => {
        const y = p.y + HEAD + i * ROW + 15;
        const cls = c.pk ? "dg-col pk" : c.ref ? "dg-col fk" : "dg-col";
        boxes += `<text class="${cls}" x="${p.x + PAD}" y="${y}">${esc(c.name)}</text>`;
        boxes += `<text class="dg-type" x="${p.x + p.w - PAD}" y="${y}" text-anchor="end">${esc(c.pk ? "PK" : c.ref ? "FK" : c.type || "")}</text>`;
      });
      boxes += "</g>";
    }

    const relations = tables.flatMap(t => t.columns.filter(c => c.ref).map(c => `${t.name}.${c.name} → ${c.ref.table}.${c.ref.column}`));
    container.innerHTML =
      `<svg class="dg" viewBox="-2 -2 ${W + 4} ${H + 4}" width="${W + 4}" height="${H + 4}" role="img" aria-labelledby="dg-title">` +
      `<title id="dg-title">${esc(text.title(tables.length))}</title>` +
      `<defs><marker id="dg-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">` +
      `<path class="dg-arrowhead" d="M0 0 L10 5 L0 10 z"/></marker></defs>` +
      edges + boxes + "</svg>" +
      `<ul class="sr">${relations.map(r => `<li>${esc(r)}</li>`).join("")}</ul>`;
  }

  return { render };
})();

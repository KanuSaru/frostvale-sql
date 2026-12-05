// The SQL formatter only changes whitespace and keyword case. Run: node e2e/test_format.js
"use strict";
const assert = require("assert");
const { format } = require("../docs/js/format.js");

const cases = [
  ["select name,age from elves where age>300 and name like 'A%' order by age desc",
   "SELECT name, age\nFROM elves\nWHERE age > 300\n  AND name LIKE 'A%'\nORDER BY age DESC"],
  // a ; after a line comment stays out of the comment
  ["select 1 -- c\n; select 2", "SELECT 1 -- c\n;\nSELECT 2"],
  // strings, quoted names and comments are left alone
  ["select 'a -- b', \"x\"\"y\", [z w] from t /* keep */", "SELECT 'a -- b', \"x\"\"y\", [z w]\nFROM t /* keep */"],
  // blob literals, JSON operators and parameters stay one token
  ["select x'0A', j->>'$.a', j->'b' from t where id = :id", "SELECT x'0A', j ->> '$.a', j -> 'b'\nFROM t\nWHERE id = :id"],
  // two minus signs never become a comment
  ["select a - -1 from t", "SELECT a - - 1\nFROM t"],
  // BETWEEN's AND and CASE stay on their line; window ORDER BY stays inside OVER
  ["select case when a between 1 and 2 then 1 end, sum(x) over (partition by g order by d) from t where a between 1 and 2 and b = 1",
   "SELECT CASE WHEN a BETWEEN 1 AND 2 THEN 1 END, sum(x) OVER (PARTITION BY g ORDER BY d)\nFROM t\nWHERE a BETWEEN 1 AND 2\n  AND b = 1"],
  // a call keeps its spacing, because SQLite names an unaliased column after its text
  ["select CAST(x AS INTEGER), count (*) from t", "SELECT CAST(x AS INTEGER), count (*)\nFROM t"],
  // subqueries and CTEs are indented
  ["with m as (select a from t) select * from m where a in (select b from u)",
   "WITH m AS (\n  SELECT a\n  FROM t\n)\nSELECT *\nFROM m\nWHERE a IN (\n  SELECT b\n  FROM u\n)"],
];

for (const [input, want] of cases) assert.strictEqual(format(input), want, `format(${JSON.stringify(input)})`);
for (const [input] of cases) assert.strictEqual(format(format(input)), format(input), "formatting twice changes nothing");
console.log(`format ok (${cases.length} cases)`);

import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { transform } from "esbuild";

const source = await readFile(
  new URL("./comparisonModel.ts", import.meta.url),
  "utf8",
);
const js = await transform(source, { loader: "ts", format: "esm" });
const { comparisonRows } = await import(
  "data:text/javascript;base64," + Buffer.from(js.code).toString("base64")
);
const base = {
  normalized: {
    user: { name: "Alice" },
    process: { parent: { pid: null }, args: ["a", "b"] },
  },
  counts: { matched: 1 },
  matches: [
    {
      explanation: {
        condition: { op: "and", children: [{ field: "user.name" }] },
      },
    },
  ],
};
const other = {
  normalized: { user: { name: "Bob" }, process: { args: ["a", "b"] } },
  counts: { unmatched: 1 },
  matches: [],
};
const rows = comparisonRows(base, other);
assert.equal(rows[0].field, "user.name");
assert.equal(rows[0].ruleField, true);
assert.equal(rows[0].same, false);
const parent = rows.find((r) => r.field === "process.parent.pid");
assert.equal(parent.first, null);
assert.equal(parent.second, undefined);
assert.equal(parent.same, false);
assert.equal(rows.find((r) => r.field === "process.args").same, true);
assert.equal(
  rows.find((r) => r.field === "Outcome · unmatched").first,
  undefined,
);

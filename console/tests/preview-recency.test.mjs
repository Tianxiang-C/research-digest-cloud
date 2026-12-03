import test from "node:test";
import assert from "node:assert/strict";
import { dateBounds, classifyPreviewRecord } from "../src/preview-recency.mjs";

const from = "2026-11-14", through = "2026-11-21";

test("Crossref old article indexed today is not a new publication", () => {
  for (const year of ["2023-09", "2021-03"]) {
    const item = { publishedIssue: year, indexed: "2026-11-20",
      sources: ["Crossref·索引更新"] };
    assert.equal(classifyPreviewRecord(item, from, through).category, "historical");
  }
});

test("New DOI with future issue month remains unverified instead of newly published", () => {
  const item = { publishedOnline: "2026-12", publishedIssue: "2026-12",
    created: "2026-11-20", sources: ["Crossref·新登记 DOI"] };
  const result = classifyPreviewRecord(item, from, through);
  assert.equal(result.category, "review");
  assert.match(result.basis, /未核实/);
});

test("Recent exact first-online date is enough to qualify", () => {
  assert.equal(classifyPreviewRecord({
    publishedOnline: "2026-11-19", publishedIssue: "2026-12",
    created: "2026-11-18",
  }, from, through).category, "new");
  const v = classifyPreviewRecord({
    firstPublication: "2026-11-16", publishedOnline: "2026-12",
    created: "2026-11-19",
  }, from, through);
  assert.equal(v.category, "new");
  assert.equal(v.date, "2026-11-16");
});

test("A historic first-online publication is not renewed by later issue or index dates", () => {
  assert.equal(classifyPreviewRecord({
    publishedOnline: "2021-03-12", publishedIssue: "2026-11-18",
    indexed: "2026-11-20", created: "2026-11-19",
  }, from, through).category, "historical");
  assert.equal(classifyPreviewRecord({
    firstPublication: "2023-09-01", indexed: "2026-11-20",
    publishedOnline: "2026-11-19",
  }, from, through).category, "historical");
});

test("Partial issue dates and unknown first-online dates never prove a publication day", () => {
  assert.equal(classifyPreviewRecord({
    publishedIssue: "2026-11", created: "2026-11-20",
  }, from, through).category, "review");
  assert.equal(classifyPreviewRecord({
    created: "2026-11-20", indexed: "2026-11-20",
  }, from, through).category, "review");
  assert.equal(classifyPreviewRecord({
    indexed: "2026-11-20",
  }, from, through).category, "historical");
});

test("Date boundaries retain month/year precision and reject invalid dates", () => {
  assert.deepEqual(dateBounds("2026-12"), ["2026-12-01", "2026-12-31"]);
  assert.deepEqual(dateBounds("2024-02"), ["2024-02-01", "2024-02-29"]);
  assert.deepEqual(dateBounds("2026"), ["2026-01-01", "2026-12-31"]);
  assert.equal(dateBounds("2026-00"), null);
  assert.equal(dateBounds("2026-02-30"), null);
});

import assert from "node:assert/strict";
import { test } from "node:test";
import { formatDuration, parseDuration, splitDuration } from "../src/duration.ts";

test("parses common duration spellings", () => {
  const cases: [string, number][] = [["30m", 0.5], ["90m", 1.5], ["1h", 1], ["1h30", 1.5], ["1h30m", 1.5], ["1:30", 1.5], ["1.5", 1.5], ["1.5h", 1.5], [".25", 0.25], ["2", 2], ["45min", 0.75]];
  for (const [text, hours] of cases) assert.equal(parseDuration(text), hours, text);
});

test("rejects non-durations, zero and more than a day", () => {
  for (const text of ["", "acme", "0", "0m", "25h", "1:75", "1h75", "-1", "1.2.3"]) assert.equal(parseDuration(text), undefined, text);
});

test("only the last word of a query is a duration", () => {
  assert.deepEqual(splitDuration("acme 30m"), { name: "acme", hours: 0.5 });
  assert.deepEqual(splitDuration("acme design 1:15"), { name: "acme design", hours: 1.25 });
  assert.equal(splitDuration("acme"), undefined);
  assert.equal(splitDuration("30m"), undefined);
  assert.equal(splitDuration("acme design"), undefined);
});

test("formats as hours and minutes", () => {
  assert.equal(formatDuration(0.25), "0:15");
  assert.equal(formatDuration(1.5), "1:30");
});

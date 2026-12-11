import assert from "node:assert/strict";
import { test } from "node:test";
import { request } from "../../src/zen_glasses/api/static/js/api.js";

const memoryModule = "../../src/zen_glasses/api/static/memory/memory.js";

test("last seen wording gives a past time or says there is no sighting", async () => {
  const { lastSeenText } = await import(memoryModule);
  const now = new Date(2026, 11, 10, 12);
  assert.equal(lastSeenText(new Date(2026, 11, 10, 8, 2).toISOString(), now), "Last seen today 08:02");
  assert.equal(lastSeenText(new Date(2026, 11, 9, 14, 2).toISOString(), now), "Last seen 9 Dec, 14:02");
  assert.equal(lastSeenText(null, now), "Not seen yet");
});

test("forget everything accepts only yes after normalising whitespace and case", async () => {
  const { isYes } = await import(memoryModule);
  for (const value of ["yes", " YES ", "\tYes\n"]) assert.equal(isYes(value), true);
  for (const value of ["", "y", "y e s", "yes!", "yes please"]) assert.equal(isYes(value), false);
});

test("an unpaired request from either memory address returns to the memory page after pairing", async (t) => {
  const redirects = [];
  const location = { origin: "https://brain.test", replace: (url) => redirects.push(url) };
  t.mock.method(globalThis, "fetch", async () => {
    throw new Error("No network is available.");
  });
  globalThis.window = { location, localStorage: { getItem: () => null, removeItem() {} } };
  try {
    for (const pathname of ["/memory", "/memory/"]) {
      location.pathname = pathname;
      await assert.rejects(request("/api/entities"), { code: "NOT_PAIRED" });
    }
    assert.deepEqual(redirects, ["/pair/?next=%2Fmemory%2F", "/pair/?next=%2Fmemory%2F"]);
    assert.equal(fetch.mock.callCount(), 0);
  } finally {
    delete globalThis.window;
  }
});

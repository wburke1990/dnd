import assert from "node:assert/strict";
import { test } from "node:test";
import { errorText, patient } from "./src/patient.js";

const limited = { error: { name: "RateLimitHit", message: "too many calls" } };

test("patient waits out the rate limit, then returns the result", async () => {
  let calls = 0;
  const waits = [];
  const api = {
    async move(x) {
      calls += 1;
      if (calls < 3) throw limited;
      return x;
    },
  };
  const wait = async (ms) => waits.push(ms);
  assert.equal(await patient(api, { wait }).move(7), 7);
  assert.deepEqual(waits, [150, 300]);
});

test("patient passes other errors straight through", async () => {
  let calls = 0;
  const api = {
    async move() {
      calls += 1;
      throw new Error("no such item");
    },
  };
  await assert.rejects(patient(api).move(), /no such item/);
  assert.equal(calls, 1);
});

test("errorText reads plain-object rejections", () => {
  assert.equal(errorText(limited), "RateLimitHit: too many calls");
  assert.equal(errorText(new Error("boom")), "Error: boom");
  assert.equal(errorText("plain"), "plain");
});

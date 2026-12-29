// Run with `npm test` (Node's built-in test runner; no extra packages).

import assert from "node:assert/strict";
import { test } from "node:test";
import { envelope, pickScene, refuseReason, rollDice } from "./agent-plugin.js";

const fixed = (...values) => {
  let i = 0;
  return () => values[i++];
};

test("rollDice adds dice and modifiers", () => {
  const r = rollDice("2d6+3", fixed(4, 5));
  assert.equal(r.total, 12);
  assert.equal(r.detail, "2d6(4,5) +3");
});

test("rollDice handles a bare d20 and a minus", () => {
  assert.equal(rollDice("d20-1", fixed(10)).total, 9);
});

test("rollDice keeps the highest for advantage", () => {
  const r = rollDice("2d20kh1+5", fixed(3, 17));
  assert.equal(r.total, 22);
  assert.deepEqual(r.dice[0].kept, [17]);
});

test("rollDice refuses junk", () => {
  assert.throws(() => rollDice("fireball"));
  assert.throws(() => rollDice("2d6 3"));
  assert.throws(() => rollDice(""));
  assert.throws(() => rollDice("1000d6"));
});

const bundle = {
  encounter: { scene: "The game preserve (stand-in battlemap)" },
  scenes: [{ name: "Brauron" }, { name: "The game preserve (stand-in battlemap)" }],
};

test("pickScene defaults to the encounter scene", () => {
  assert.equal(pickScene(bundle).name, bundle.encounter.scene);
  assert.equal(pickScene(bundle, 0).name, "Brauron");
  assert.equal(pickScene(bundle, "brau").name, "Brauron");
  assert.throws(() => pickScene(bundle, 5));
});

test("envelope keeps the token named in the command", () => {
  const sent = envelope({ op: "setHp", id: "Satyr 1", hp: 20 }, "request-1");
  assert.equal(sent.requestId, "request-1");
  assert.equal(sent.cmd.id, "Satyr 1");
});

const req = (remoteAddress, headers) => ({ socket: { remoteAddress }, headers });

test("refuseReason lets only local, origin-less requests through", () => {
  assert.equal(refuseReason(req("127.0.0.1", { host: "127.0.0.1:5173" })), null);
  assert.ok(refuseReason(req("10.0.0.5", { host: "127.0.0.1:5173" })));
  assert.ok(refuseReason(req("127.0.0.1", { host: "evil.example:5173" })));
  assert.ok(
    refuseReason(req("127.0.0.1", { host: "127.0.0.1:5173", origin: "https://evil.example" })),
  );
});

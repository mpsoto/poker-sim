// Run: node --test web/engine.test.js
const test = require("node:test");
const assert = require("node:assert");
const E = require("./engine.js");
const cat = c => Math.floor(E.evaluate(c) / 15 ** 5);

test("category order", () => {
  const hands = {
    8: ["9h", "Th", "Jh", "Qh", "Kh", "2c", "3d"], 7: ["9h", "9s", "9d", "9c", "Kh", "2c", "3d"],
    6: ["9h", "9s", "9d", "Kc", "Kh", "2c", "3d"], 5: ["2h", "7h", "9h", "Jh", "Kh", "2c", "3d"],
    4: ["5h", "6s", "7d", "8c", "9h", "2c", "Kd"], 3: ["9h", "9s", "9d", "4c", "Kh", "2c", "7d"],
    2: ["9h", "9s", "4d", "4c", "Kh", "2c", "7d"], 1: ["9h", "9s", "4d", "5c", "Kh", "2c", "7d"],
    0: ["9h", "Js", "4d", "5c", "Kh", "2c", "7d"],
  };
  for (const [c, cards] of Object.entries(hands)) assert.strictEqual(cat(cards), +c);
});

test("wheel and kickers", () => {
  assert.strictEqual(cat(["Ah", "2s", "3d", "4c", "5h", "9c", "Kd"]), 4);
  assert.ok(E.evaluate(["Ah", "As", "Kd", "7c", "5h", "3c", "2d"]) > E.evaluate(["Ah", "As", "Qd", "7c", "5h", "3c", "2d"]));
  assert.ok(E.evaluate(["6h", "2s", "3d", "4c", "5h"]) > E.evaluate(["Ah", "2s", "3d", "4c", "5h"]));
});

test("AA vs KK about 82%", () => {
  const eq = E.exactEquity(["Ah", "As"], ["Kh", "Ks"], [], E.rng(1));
  assert.ok(eq > 0.79 && eq < 0.85, eq);
});

test("flop exact equity matches Python (AK vs 22 on Q72 rainbow)", () => {
  const eq = E.exactEquity(["Ah", "Kh"], ["2c", "2d"], ["Qs", "7d", "2s"], E.rng(1));
  assert.ok(eq < 0.02, eq);
});

test("hands are deterministic and well formed", () => {
  const a = E.playHand(1, 42), b = E.playHand(1, 42);
  assert.deepStrictEqual(a, b);
  for (let s = 0; s < 60; s++) {
    const h = E.playHand(s, s * 7 + 1);
    assert.ok(h.result.pot >= 1.5);
    assert.ok(Math.abs(h.result.hero_net) <= 100);
    assert.ok(h.events.length >= 1 && typeof h.lesson === "string");
  }
});

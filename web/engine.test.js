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

// ---- Hero plays live ----
const heroActs = h => h.events.filter(e => e.a === "hero").map(e => e.act);
function playOut(id, seed, pick, stack, opp) {
  const choices = [];
  for (;;) {
    const r = E.playHand(id, seed, { choices, stack, opp });
    if (!r.pending) return r;
    choices.push(pick(r.view.options.map(o => o.act), r));
  }
}

test("live hand pauses at each hero decision and shows nothing of villain's cards", () => {
  const p = E.playHand(1, 42, { choices: [] });
  assert.ok(p.pending && p.events.length === 0 && p.board.length === 0);
  assert.deepStrictEqual(p.view, { s: "preflop", pot: 1.5, call: 0.5, stack: 99.5,
    options: [{ act: "fold", to: 0 }, { act: "call", to: 1 }, { act: "raise", to: 2.5 }] });
  for (let s = 1; s <= 25; s++) {
    const full = playOut(s, s * 11, (o, r) => {
      assert.ok(!("villain" in r) && !("runout" in r) && !("truth" in r) && r.decisions.every(d => !("truth" in d)));
      assert.ok(r.board.length === { preflop: 0, flop: 3, turn: 4, river: 5 }[r.view.s]);
      return o.includes("call") ? "call" : "check";
    });
    assert.ok(full.live && full.stack === 100 && full.result.folded !== "hero");
    assert.ok(full.decisions.every(d => d.you === full.events[d.ev].act));
  }
});

test("repeating the bot's choices replays its hand; the best-priced action never loses expected value", () => {
  for (let s = 1; s <= 25; s++) {
    const bot = E.playHand(s, s * 7 + 1), live = E.playHand(s, s * 7 + 1, { choices: heroActs(bot) });
    assert.deepStrictEqual(live.events, bot.events);
    assert.deepStrictEqual(live.result, bot.result);
    assert.ok(live.decisions.every(d => d.loss >= 0 && (d.you !== d.act || d.loss === 0)));
    assert.ok(!("live" in bot) && bot.decisions.every(d => !("you" in d)));
  }
});

test("mistakes are priced, illegal actions refused, short stacks respected", () => {
  const evs = { fold: 0, call: 2.5, raise: 4 };
  assert.deepStrictEqual(Object.keys(evs).map(a => E.evLoss(evs, a, 10)), [4, 1.5, 0]);
  assert.strictEqual(E.evLoss({ check: 1, bet: 1.15 }, "check", 10), 0);   // within 2% of the pot: a tie
  assert.throws(() => E.playHand(1, 42, { choices: ["check"] }), /not allowed/);
  let lost = 0;
  for (let s = 1; s <= 40; s++) {
    const h = playOut(s, s * 13, o => o.includes("raise") ? "raise" : o.includes("bet") ? "bet" : "call", 12.5);
    assert.ok(Math.abs(h.result.hero_net) <= 12.5 && h.result.pot <= 25, JSON.stringify(h.result));
    lost += h.decisions.reduce((a, d) => a + (d.loss || 0), 0);
  }
  assert.ok(lost > 0);                                  // never folding costs expected value somewhere
});

test("bankroll: stakes, bust, level up and capped refills", () => {
  let s = E.newState();
  assert.deepStrictEqual([s.level, s.chips, E.handStack(s), E.floorOf(s)], [1, 400, 100, 200]);
  assert.strictEqual(E.handStack({ ...s, chips: 61 }), 30.5);
  assert.strictEqual(E.handStack({ ...s, chips: 19 }), 0);                 // under 10 big blinds: bust
  s = E.settle(s, -100, [1.5]).state;
  assert.deepStrictEqual([s.chips, s.hands, s.window], [200, 1, [1.5]]);
  assert.strictEqual(E.settle(s, -150, []).state.chips, 0);                // never below zero
  s.drill = 1;
  let up = E.settle({ ...s, chips: 50, window: Array(98).fill(0.1) }, 0, [0.1]);
  assert.ok(!up.leveled && up.state.window.length === 99);                 // not enough graded decisions yet
  assert.ok(!E.settle({ ...s, drill: 0, window: Array(100).fill(0) }, 0, [0]).leveled);  // no lesson set passed yet
  up = E.settle({ ...s, chips: 50, window: Array(100).fill(0) }, 0, [0]);
  assert.ok(up.leveled && up.state.level === 2 && up.state.window.length === 0 && up.state.chips === 400);
  assert.ok(!E.settle({ ...s, window: Array(100).fill(0.11) }, 0, [0.11]).leveled);
  assert.ok(!E.settle({ ...s, level: 6, drill: 6, window: Array(100).fill(0) }, 0, [0]).leveled);   // top level
  const broke = { ...E.newState(), chips: 10 };
  assert.strictEqual(E.refill(broke, 7, "2026-12-15").why, "score");
  assert.strictEqual(E.refill(E.newState(), 10, "2026-12-15").why, "full");
  let b = broke;
  for (let i = 1; i <= 3; i++) { const r = E.refill({ ...b, chips: 10 }, 8, "2026-12-15"); assert.ok(r.ok && r.state.chips === 200 && r.state.refills.n === i); b = r.state; }
  assert.strictEqual(E.refill({ ...b, chips: 10 }, 10, "2026-12-15").why, "cap");
  assert.ok(E.refill({ ...b, chips: 10 }, 10, "2026-12-16").ok);           // a new day
});

test("drill spots have one right answer by pot odds", () => {
  const r = E.rng(5);
  for (let i = 0; i < 300; i++) {
    const d = E.drillSpot(r), need = d.call / (d.pot + d.call);
    assert.ok(d.call > 0 && d.eq >= 0.05 && d.eq <= 0.95 && Math.abs(d.eq - need) >= 0.03);
    assert.strictEqual(d.answer, d.eq >= need ? "call" : "fold");
  }
});

// The old rule let these reach the top level. A lesson set counts as passed, so only the grading stops them.
const PASSIVE = { "never folds or bets": o => o.includes("call") ? "call" : "check",
  "folds to every bet": (o, r) => r.view.s === "preflop" && r.view.call === 0.5 ? "call" : o.includes("check") ? "check" : "fold" };
for (const [name, pick] of Object.entries(PASSIVE)) test(`a player who ${name} does not level up against a mix of opponents`, () => {
  let s = { ...E.newState(), drill: 6 };
  for (let i = 1; i <= 120; i++) {
    const h = playOut(i, i * 7919, pick, 100, E.OPPONENTS[i % 3].id), out = E.settle({ ...s, chips: 1e6 }, h.result.hero_net, h.decisions.map(d => d.loss));
    assert.ok(!out.leveled, `hand ${i}`); s = out.state;
  }
  assert.strictEqual(s.window.length, E.RULES.window);
});

test("playing the best-priced action levels up", () => {
  let s = { ...E.newState(), drill: 6 }, i = 0;
  while (s.level === 1 && i++ < 80) {
    const h = playOut(i, i * 7919, (o, r) => {
      const probe = E.playHand(i, i * 7919, { choices: r.events.filter(e => e.a === "hero").map(e => e.act).concat(o[0]) });
      return probe.decisions[r.decisions.length].act;
    });
    s = E.settle(s, 0, h.decisions.map(d => d.loss)).state;
  }
  assert.strictEqual(s.level, 2);
});

test("progress saved under the old grading keeps its level and chips", () => {
  const old = { v: 1, level: 3, chips: 900, window: [0, 0], hands: 9, refills: { day: "", n: 0 }, live: null };
  assert.deepStrictEqual(E.migrate(old), { ...old, v: 2, window: [], drill: 0, srs: {} });
  assert.strictEqual(E.migrate(null), null);
  assert.strictEqual(E.migrate({ v: 1, level: 9 }), null);
});

/* Browser port of pokersim (cards, evaluator, equity, bots, play_hand, lesson scoring).
   Produces hands in the same compact shape as web/hands.json. Works in Node for tests. */
(function (root) {
  const RANKS = "23456789TJQKA", SUITS = "shdc";
  const SB = 0.5, BB = 1, STREETS = ["preflop", "flop", "turn", "river"], MAX_BETS = 3;
  const rankOf = c => RANKS.indexOf(c[0]) + 2;
  const fullDeck = () => { const d = []; for (const r of RANKS) for (const s of SUITS) d.push(r + s); return d; };

  function rng(seed) { // mulberry32
    let a = seed >>> 0;
    const f = () => { a = (a + 0x6D2B79F5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
    f.int = n => Math.floor(f() * n);
    f.pick = arr => arr[f.int(arr.length)];
    f.shuffle = arr => { for (let i = arr.length - 1; i > 0; i--) { const j = f.int(i + 1); [arr[i], arr[j]] = [arr[j], arr[i]]; } return arr; };
    f.sample = (arr, k) => { const a = arr.slice(); for (let i = 0; i < k; i++) { const j = i + f.int(a.length - i); [a[i], a[j]] = [a[j], a[i]]; } return a.slice(0, k); };
    return f;
  }

  function straightHigh(set) {
    if (set.has(14)) set.add(1);
    let run = 0, best = 0;
    for (let r = 1; r <= 14; r++) { if (set.has(r)) { run++; if (run >= 5) best = r; } else run = 0; }
    return best;
  }

  // Returns a number; higher wins. Category * 15^5 + kickers in base 15.
  function evaluate(cards) {
    const ranks = cards.map(rankOf), counts = {}, suits = {};
    for (let i = 0; i < cards.length; i++) { counts[ranks[i]] = (counts[ranks[i]] || 0) + 1; suits[cards[i][1]] = (suits[cards[i][1]] || 0) + 1; }
    const enc = (cat, ...k) => { let v = cat; for (let i = 0; i < 5; i++) v = v * 15 + (k[i] || 0); return v; };
    const fs = Object.keys(suits).find(s => suits[s] >= 5);
    let fr = null;
    if (fs) {
      fr = cards.filter(c => c[1] === fs).map(rankOf).sort((a, b) => b - a);
      const sf = straightHigh(new Set(fr));
      if (sf) return enc(8, sf);
    }
    const byCount = Object.entries(counts).map(([r, n]) => [+r, n]).sort((a, b) => b[1] - a[1] || b[0] - a[0]);
    const desc = ranks.slice().sort((a, b) => b - a);
    if (byCount[0][1] === 4) { const q = byCount[0][0]; return enc(7, q, desc.find(r => r !== q)); }
    const trips = byCount.filter(x => x[1] >= 3).map(x => x[0]).sort((a, b) => b - a);
    const pairs = byCount.filter(x => x[1] === 2).map(x => x[0]).sort((a, b) => b - a);
    if (trips.length && (trips.length > 1 || pairs.length)) return enc(6, trips[0], Math.max(...(trips.length > 1 ? [trips[1]] : []), ...pairs));
    if (fs) return enc(5, ...fr.slice(0, 5));
    const st = straightHigh(new Set(ranks));
    if (st) return enc(4, st);
    if (trips.length) { const t = trips[0]; return enc(3, t, ...desc.filter(r => r !== t).slice(0, 2)); }
    if (pairs.length >= 2) { const [h, l] = pairs; return enc(2, h, l, desc.find(r => r !== h && r !== l)); }
    if (pairs.length) { const p = pairs[0]; return enc(1, p, ...desc.filter(r => r !== p).slice(0, 3)); }
    return enc(0, ...desc.slice(0, 5));
  }
  const CATS = ["High card", "Pair", "Two pair", "Three of a kind", "Straight", "Flush", "Full house", "Four of a kind", "Straight flush"];
  const describe = cards => CATS[Math.floor(evaluate(cards) / 15 ** 5)];

  function chen(c1, c2) {
    let [r1, r2] = [rankOf(c1), rankOf(c2)].sort((a, b) => b - a);
    const base = { 14: 10, 13: 8, 12: 7, 11: 6 }[r1] ?? r1 / 2;
    if (r1 === r2) return Math.max(5, base * 2);
    let s = base + (c1[1] === c2[1] ? 2 : 0);
    const gap = r1 - r2 - 1;
    s -= ({ 0: 0, 1: 1, 2: 2, 3: 4 })[gap] ?? 5;
    if (gap <= 1 && r1 < 12) s += 1;
    return s;
  }
  const PCT = (() => {
    const d = fullDeck(), combos = [];
    for (let i = 0; i < 52; i++) for (let j = i + 1; j < 52; j++) combos.push([d[i], d[j]]);
    combos.sort((a, b) => chen(...b) - chen(...a));
    const m = new Map(); let i = 0;
    while (i < combos.length) { let j = i; const s = chen(...combos[i]); while (j < combos.length && chen(...combos[j]) === s) j++; for (let k = i; k < j; k++) m.set(key(combos[k]), j / combos.length); i = j; }
    return m;
  })();
  function key(h) { return h[0] < h[1] ? h[0] + h[1] : h[1] + h[0]; }
  const pct = h => PCT.get(key(h));

  function hasPiece(hole, board) {
    const br = new Set(board.map(c => c[0]));
    if (hole[0][0] === hole[1][0] || hole.some(h => br.has(h[0]))) return true;
    const cards = hole.concat(board);
    for (const s of SUITS) if (cards.filter(c => c[1] === s).length >= 4 && hole.some(h => h[1] === s)) return true;
    const rs = new Set(cards.map(rankOf)); if (rs.has(14)) rs.add(1);
    for (let r = 1; r < 12; r++) if ([0, 1, 2, 3].every(i => rs.has(r + i))) return true;
    return false;
  }
  const rangeLabel = R => `top ${Math.round(R.top * 100)}% of hands` + (R.piece ? ", connected to board" : "");
  const inRange = (R, hole, board) => pct(hole) <= R.top && (!R.piece || !board.length || hasPiece(hole, board));

  const score = (h, v, b) => { const a = evaluate(h.concat(b)), c = evaluate(v.concat(b)); return a > c ? 1 : a === c ? 0.5 : 0; };

  function exactEquity(hero, vil, board, r) {
    const used = new Set(hero.concat(vil, board)), rest = fullDeck().filter(c => !used.has(c)), need = 5 - board.length;
    if (need === 5) { let w = 0; for (let i = 0; i < 3000; i++) w += score(hero, vil, r.sample(rest, 5)); return w / 3000; }
    let w = 0, n = 0;
    const rec = (start, picked) => {
      if (picked.length === need) { w += score(hero, vil, board.concat(picked)); n++; return; }
      for (let i = start; i < rest.length; i++) { picked.push(rest[i]); rec(i + 1, picked); picked.pop(); }
    };
    rec(0, []);
    return w / n;
  }

  function equityVsRange(hero, board, R, n, r) {
    const used = new Set(hero.concat(board)), rest = fullDeck().filter(c => !used.has(c));
    let cands = [];
    for (let i = 0; i < rest.length; i++) for (let j = i + 1; j < rest.length; j++) { const h = [rest[i], rest[j]]; if (inRange(R, h, board)) cands.push(h); }
    if (!cands.length) for (let i = 0; i < rest.length; i++) for (let j = i + 1; j < rest.length; j++) cands.push([rest[i], rest[j]]);
    const need = 5 - board.length; let w = 0;
    for (let k = 0; k < n; k++) {
      const v = r.pick(cands), pool = rest.filter(c => c !== v[0] && c !== v[1]);
      w += score(hero, v, board.concat(r.sample(pool, need)));
    }
    return w / n;
  }

  function vsRandom(hole, r, board = [], n = 400) {
    const used = new Set(hole.concat(board)), rest = fullDeck().filter(c => !used.has(c)), need = 5 - board.length;
    let w = 0;
    for (let k = 0; k < n; k++) { const d = r.sample(rest, 2 + need); w += score(hole, d.slice(0, 2), board.concat(d.slice(2))); }
    return w / n;
  }

  const half = x => Math.round(x * 2) / 2;
  const P = x => Math.round(x * 100) + "%";

  function heroDecide(v, r) {
    if (v.street === "preflop" && v.myBet === SB && v.oppBet === BB) {
      const p = pct(v.hole), eq = vsRandom(v.hole, r), req = v.toCall / (v.pot + v.toCall);
      const m = { eq, rng: "any two cards", pot: v.pot, call: v.toCall, req, evc: null };
      if (p <= 0.55) return ["raise", 2.5, { ...m, why: `Top ${Math.round(p * 100)}% hand: open-raise from the button.` }];
      return ["fold", 0, { ...m, why: `Bottom ${Math.round((1 - p) * 100)}% hand: fold the button.` }];
    }
    const eq = equityVsRange(v.hole, v.board, v.range, 1200, r);
    const m = { eq, rng: rangeLabel(v.range), pot: v.pot, call: v.toCall, req: null, evc: null };
    if (v.toCall > 0) {
      const req = v.toCall / (v.pot + v.toCall), evc = eq * (v.pot + v.toCall) - v.toCall;
      Object.assign(m, { req, evc });
      if (v.canRaise && eq > 0.72 && v.stack > v.toCall) return ["raise", Math.min(half(v.oppBet * 3), v.myBet + v.stack), { ...m, why: `${P(eq)} equity is far above the ${P(req)} needed: raise for value.` }];
      if (eq >= req) return ["call", v.oppBet, { ...m, why: `${P(eq)} equity beats the ${P(req)} the price demands: call.` }];
      return ["fold", 0, { ...m, why: `${P(eq)} equity is short of the ${P(req)} needed: fold.` }];
    }
    const pre = v.street === "preflop", bet = pre ? sizeFor("raise", v) : Math.min(half(Math.max(BB, 0.66 * v.pot)), v.stack);
    if (pre && eq > 0.6) return ["raise", bet, { ...m, why: `Ahead of most of his range (${P(eq)}): raise for value.` }];
    if (eq > 0.6) return ["bet", bet, { ...m, why: `Ahead of most of his range (${P(eq)}): bet ~2/3 pot for value.` }];
    if (!pre && eq < 0.3 && r() < 0.15) return ["bet", bet, { ...m, why: `Only ${P(eq)} at showdown, so a small share of bluffs: bet.` }];
    return ["check", v.myBet, { ...m, why: `${P(eq)} is a medium hand: check and keep the pot small.` }];
  }

  function villainDecide(v, r, o) {
    if (v.street === "preflop") {
      const p = pct(v.hole);
      if (v.myBet === SB && v.oppBet === BB) return p <= o.open ? ["raise", Math.min(2.5, v.myBet + v.stack)] : p <= o.enter ? ["call", BB] : ["fold", 0];
      if (v.toCall === 0 && !(v.canRaise && p <= o.attack)) return ["check", v.myBet];
      if (v.toCall === 0 || (v.canRaise && p <= o.reraise)) return ["raise", Math.min(half(v.oppBet * 3), v.myBet + v.stack)];
      if (p <= o.plays_big || (v.toCall <= 1.5 && p <= o.plays)) return ["call", v.oppBet];
      return ["fold", 0];
    }
    const eq = vsRandom(v.hole, r, v.board, 250) + (r() * 0.12 - 0.06);
    if (v.toCall > 0) {
      const req = v.toCall / (v.pot + v.toCall);
      if (v.canRaise && eq > o.raise && v.stack > v.toCall) return ["raise", Math.min(half(v.oppBet * 3), v.myBet + v.stack)];
      return eq + o.lay >= req ? ["call", v.oppBet] : ["fold", 0];
    }
    const bet = Math.min(half(Math.max(BB, 0.66 * v.pot)), v.stack);
    return (eq > o.bet || r() < o.bluff) ? ["bet", bet] : ["check", v.myBet];
  }

  // What the hero may do, and the fixed size each action is played for (the same sizes the bots use).
  const legalActions = v => v.toCall > 0 ? (v.canRaise && v.stack > v.toCall ? ["fold", "call", "raise"] : ["fold", "call"]) : (v.stack > 0 ? ["check", v.street === "preflop" ? "raise" : "bet"] : ["check"]);
  function sizeFor(act, v) {
    if (act === "fold") return 0;
    if (act === "check") return v.myBet;
    if (act === "call") return v.oppBet;
    if (act === "bet") return Math.min(half(Math.max(BB, 0.66 * v.pot)), v.stack);
    if (v.street === "preflop" && v.myBet === SB && v.oppBet === BB) return Math.min(2.5, v.myBet + v.stack);
    return Math.min(half(v.oppBet * 3), v.myBet + v.stack);
  }
  const round2 = x => Math.floor(x * 100 + 0.5) / 100;
  // ---- Opponents (pokersim/opponents.py has the same numbers, and says what each one means) ----
  const OPPONENTS = [
    { id: "table", name: "A loose regular", about: "calls a lot, rarely raises", open: 0.24, enter: 0.789, plays: 0.672, plays_big: 0.52, reraise: 0.067, attack: 0, bet: 0.62, bluff: 0.10, raise: 0.82, lay: 0.05 },
    { id: "tight", name: "A tight player", about: "folds a lot; believe his raises", open: 0.25495, enter: 0.5, plays: 0.41, plays_big: 0.18, reraise: 0.044, attack: 0.18, bet: 0.70, bluff: 0.03, raise: 0.88, lay: -0.08 },
    { id: "fighter", name: "A fighter", about: "raises and bluffs a lot", open: 0.77, enter: 0.77, plays: 0.77, plays_big: 0.64, reraise: 0.25495, attack: 0.64, bet: 0.58, bluff: 0.35, raise: 0.75, lay: 0.05 }];
  const opponent = id => OPPONENTS.find(o => o.id === (id || "table"));
  // Who sits down at a level: the regular, then the tight player, then any of the three (u is uniform on [0, 1)).
  const opponentFor = (level, u) => OPPONENTS[level < 3 ? level - 1 : Math.floor(u * 3)].id;
  const NOISE = 0.06, above = (s, line) => Math.min(1, Math.max(0, (s + NOISE - line) / (2 * NOISE)));
  // [fold, call or check, bet or raise] chances for a hand with preflop percentile p and equity s against a random hand.
  function odds(o, pre, toCall, pot, canRaise, p, s) {
    let up, go;
    if (pre && toCall === SB) { up = p <= o.open ? 1 : 0; go = p <= o.enter ? 1 : 0; }   // first in, on the button
    else if (pre) {
      up = canRaise && p <= (toCall > 0 ? o.reraise : o.attack) ? 1 : 0;
      go = up || p <= o.plays_big || (toCall <= 1.5 && p <= o.plays) || toCall === 0 ? 1 : 0;
    } else if (toCall === 0) { const b = above(s, o.bet); up = b + (1 - b) * o.bluff; go = 1; }
    else { up = canRaise ? above(s, o.raise) : 0; go = Math.max(up, above(s, toCall / (pot + toCall) - o.lay)); }
    return [1 - go, go - up, up];
  }

  // ---- Pricing: the expected value of every legal action (pokersim/pricing.py is the same algorithm in Python) ----
  // A function of what the hero can see: his cards, the board, who the opponent is and what he has done in this hand.
  // Every hand he could hold is weighted by how likely he was to act that way with it. Boards still to come are all
  // enumerated on the turn and sampled on the flop; before the flop the equity of each hand against each other hand is read
  // from web/preflop.json. A bet or raise is priced against his chances of folding, calling and
  // raising back; after a raise back the hero calls or folds. When he acts after the hero (v.first), a check is priced
  // against his betting: the hero then folds, calls or raises, whichever is best. No chips are assumed to go in on later streets.
  const RUNOUTS = 300, CLOSE = 0.02, FLOOR = 0.001;   // CLOSE: within 2% of the pot counts as a tie
  const HI = new Int32Array(8192), TOP = [1, 2, 3, 4, 5].map(() => new Int32Array(8192)), STR = new Int8Array(8192).fill(-1), CNT = new Int8Array(8192);
  for (let m = 1; m < 8192; m++) {
    let left = m, got = 0;
    for (let i = 0; i < 5; i++) { if (left) { const b = 1 << (31 - Math.clz32(left)); got |= b; left ^= b; } TOP[i][m] = got; }
    HI[m] = TOP[0][m];
    for (let x = m; x; x &= x - 1) CNT[m]++;
    for (let h = 12; h >= 4; h--) if (((m >> (h - 4)) & 31) === 31) { STR[m] = h; break; }
    if (STR[m] < 0 && (m & 0x100F) === 0x100F) STR[m] = 3;
  }
  const cardId = c => RANKS.indexOf(c[0]) * 4 + SUITS.indexOf(c[1]);
  const F = new Int32Array(8);
  // The strength of two cards plus a prepared board: one integer, higher wins.
  function score7(B, a, b) {
    for (let i = 0; i < 8; i++) F[i] = B[i];
    for (let i = 0; i < 2; i++) { const c = i ? b : a, r = 1 << (c >> 2); F[3] |= F[2] & r; F[2] |= F[1] & r; F[1] |= F[0] & r; F[0] |= r; F[4 + (c & 3)] |= r; }
    const [one, two, three, four] = F;
    let fl = 0; for (let i = 4; i < 8; i++) if (CNT[F[i]] >= 5) fl = F[i];
    if (fl && STR[fl] >= 0) return (8 << 26) | STR[fl];
    if (four) return (7 << 26) | (four << 13) | HI[one & ~four];
    const t = HI[three];
    if (t && (two & ~t)) return (6 << 26) | (t << 13) | HI[two & ~t];
    if (fl) return (5 << 26) | TOP[4][fl];
    if (STR[one] >= 0) return (4 << 26) | STR[one];
    if (t) return (3 << 26) | (t << 13) | TOP[1][one & ~t];
    if (CNT[two] >= 2) { const p = TOP[1][two]; return (2 << 26) | (p << 13) | HI[one & ~p]; }
    if (two) return (1 << 26) | (two << 13) | TOP[2][one & ~two];
    return TOP[4][one];
  }
  function boards(rest, board, seed) {
    const need = 5 - board.length;
    if (need === 0) return [board];
    if (need === 1) return rest.map(c => board.concat(c));
    const r = rng(seed), out = [];
    for (let i = 0; i < RUNOUTS; i++) out.push(board.concat(r.sample(rest, need)));
    return out;
  }
  const remember = (map, size, k, make) => { if (!map.has(k)) { const x = make(); if (map.size >= size) map.clear(); map.set(k, x); } return map.get(k); };
  let EQ = null;
  const usePreflop = T => { EQ = T.eq; };                    // web/preflop.json; the page must call this before a live hand
  // Where two cards sit in the 13 x 13 grid, aces first: suited above the diagonal, offsuit below.
  function handIndex(a, b) { const hi = 12 - Math.max(a >> 2, b >> 2), lo = 12 - Math.min(a >> 2, b >> 2); return (a & 3) === (b & 3) ? hi * 13 + lo : lo * 13 + hi; }
  const TABLES = new Map(), PRICED = new Map();
  // For every hand villain could hold: its preflop percentile, the hero's equity against it, and its own equity against a
  // random hand.
  const handTable = (holeCards, boardCards) => remember(TABLES, 40, holeCards.join("") + boardCards.join(""), () => {
    const hole = holeCards.map(cardId), board = boardCards.map(cardId), used = new Set(hole.concat(board));
    let seed = 17; for (const c of hole.concat(board)) seed = (Math.imul(seed, 31) + c) >>> 0;
    const D = fullDeck(), rest = []; for (let c = 0; c < 52; c++) if (!used.has(c)) rest.push(c);
    const A = [], B = [], p = [], at = new Int32Array(2704).fill(-1);
    for (let i = 0; i < rest.length; i++) for (let j = i + 1; j < rest.length; j++) { at[rest[i] * 52 + rest[j]] = A.length; A.push(rest[i]); B.push(rest[j]); p.push(pct([D[rest[i]], D[rest[j]]])); }
    const N = A.length, eq = new Float64Array(N), s = new Float64Array(N);
    if (!board.length) {
      const me = handIndex(hole[0], hole[1]);
      for (let k = 0; k < N; k++) { const his = handIndex(A[k], B[k]); eq[k] = his <= me ? EQ[me][his] / 10000 : 1 - EQ[his][me] / 10000; }
      return { N, A, B, p, eq, s, at };
    }
    const cnt = new Float64Array(N), sc = new Int32Array(N);
    for (const b of boards(rest, board, seed)) {
      const base = new Int32Array(8), on = new Uint8Array(52); let n = 0;
      for (const c of b) { const r = 1 << (c >> 2); base[3] |= base[2] & r; base[2] |= base[1] & r; base[1] |= base[0] & r; base[0] |= r; base[4 + (c & 3)] |= r; on[c] = 1; }
      const me = score7(base, hole[0], hole[1]), list = new Int32Array(N);
      for (let k = 0; k < N; k++) if (on[A[k]] || on[B[k]]) sc[k] = -1; else list[n++] = sc[k] = score7(base, A[k], B[k]);
      const sorted = list.subarray(0, n).sort(), rank = new Map();
      for (let i = 0; i < n;) { let j = i; while (j < n && sorted[j] === sorted[i]) j++; rank.set(sorted[i], (i + j) / 2 / n); i = j; }
      for (let k = 0; k < N; k++) if (sc[k] >= 0) { cnt[k]++; eq[k] += me > sc[k] ? 1 : me === sc[k] ? 0.5 : 0; s[k] += rank.get(sc[k]); }
    }
    for (let k = 0; k < N; k++) { eq[k] /= cnt[k]; s[k] /= cnt[k]; }
    return { N, A, B, p, eq, s, at };
  });
  // hist: his actions so far, each [board cards out, what he faced, the pot, whether he could raise, action].
  const priceActions = (v, opp = "table", hist = []) => remember(PRICED, 200, JSON.stringify([v.street, v.hole, v.board, v.pot, v.toCall, v.myBet, v.oppBet, v.stack, v.nBets, !!v.first, legalActions(v), opp, hist]), () => {
    const o = opponent(opp), legal = legalActions(v), pre = v.street === "preflop", T = handTable(v.hole, v.board), { N } = T, w = new Float64Array(N).fill(1);
    for (const [n, faced, was, could, act] of hist) {       // what he has done so far says what he is likely to hold
      const past = n ? handTable(v.hole, v.board.slice(0, n)) : null, i = act === "fold" ? 0 : act === "call" || act === "check" ? 1 : 2;
      for (let k = 0; k < N; k++) {
        const c = odds(o, !n, faced, was, could, T.p[k], n ? past.s[past.at[T.A[k] * 52 + T.B[k]]] : 0)[i];
        w[k] *= n ? Math.max(c, FLOOR) : c;
      }
    }
    let sum = w.reduce((a, b) => a + b, 0), eq = 0;
    if (!sum) { w.fill(1); sum = N; }
    for (let k = 0; k < N; k++) { w[k] /= sum; eq += w[k] * T.eq[k]; }
    const top = v.myBet + v.stack, evs = {}; let foldPct = null;
    // The value of putting chips in while he still gets to act, over the hands weighted by q.
    const putIn = (q, pot, my, his0, to, nBets) => {
      const put = to - my, his = to - his0, can = nBets + (his > 0 ? 1 : 0) < MAX_BETS && to < top;
      let f = 0, c = 0, u = 0, ec = 0, eu = 0;
      for (let k = 0; k < N; k++) {
        const [a, b, d] = odds(o, pre, his, pot + put, can, T.p[k], T.s[k]);
        f += q[k] * a; c += q[k] * b; u += q[k] * d; ec += q[k] * b * T.eq[k]; eu += q[k] * d * T.eq[k];
      }
      const T3 = Math.min(half(to * 3), top), back = Math.max(-put * u, eu * (pot - my - his0 + 2 * T3) - (T3 - my) * u);
      return { fold: f, ev: f * pot + ec * (pot + put + his) - c * put + back };
    };
    for (const act of legal) {
      if (act === "fold") evs.fold = 0;
      else if (act === "check" && !v.first) evs.check = eq * v.pot;
      else if (act === "check") {                           // he checks behind, or bets and the hero does what is best
        const b = sizeFor("bet", v), bets = new Float64Array(N); let quiet = 0, n = 0, e = 0;
        for (let k = 0; k < N; k++) { const q = odds(o, false, 0, v.pot, true, T.p[k], T.s[k]); quiet += w[k] * q[1] * T.eq[k]; bets[k] = w[k] * q[2]; n += bets[k]; e += bets[k] * T.eq[k]; }
        evs.check = quiet * v.pot + Math.max(0, e * (v.pot + 2 * b) - n * b, b < top ? putIn(bets, v.pot + b, 0, b, Math.min(half(b * 3), top), 1).ev : 0);
      }
      else if (act === "call" && !(pre && v.oppBet === BB)) evs.call = eq * (v.pot + v.toCall) - v.toCall;
      else {                                                // a bet, a raise, or just calling the big blind
        const to = sizeFor(act, v), x = putIn(w, v.pot, v.myBet, v.oppBet, to, v.nBets);
        if (to > v.oppBet) foldPct = x.fold;
        evs[act] = x.ev;
      }
    }
    return { eq, evs, foldPct, best: legal.reduce((a, b) => evs[b] > evs[a] ? b : a) };
  });
  // His likely hands in words.
  function rangeText(opp, hist = []) {
    const o = opponent(opp), after = []; let top = 1, low = 0;
    for (const [n, faced, , could, act] of hist) {
      const first = faced === SB;
      if (n) after.push({ check: "checked", call: "called on", bet: "bet", raise: "raised" }[act] + " the " + { 3: "flop", 4: "turn", 5: "river" }[n]);
      else if (act === "raise") top = Math.min(top, first ? o.open : faced ? o.reraise : o.attack);
      else if (act === "call") { top = Math.min(top, first ? o.enter : faced <= 1.5 ? o.plays : o.plays_big); if (could) low = Math.max(low, first ? o.open : o.reraise); }
      else low = o.attack;
    }
    const pre = top < 1 ? `his best ${P(top)} of hands` + (low ? `, without the top ${P(low)} he would raise` : "") : low ? `hands outside his best ${P(low)}` : "any two cards";
    return pre + (after.length ? "; he " + after.join(", ") : "");
  }
  const VERB = { fold: "Folding", check: "Checking", call: "Calling", bet: "Betting", raise: "Raising" };
  function priceReason(p) {
    const next = Object.keys(p.evs).filter(a => a !== p.best).reduce((a, b) => p.evs[b] > p.evs[a] ? b : a);
    const f = x => (Math.floor(x * 10 + 0.5) / 10).toFixed(1), folds = p.foldPct == null ? "" : ` He folds about ${P(p.foldPct)} of his range to a ${"bet" in p.evs ? "bet" : "raise"}.`;
    return `${VERB[p.best]} is worth about ${f(p.evs[p.best])} bb, against ${f(p.evs[next])} for ${VERB[next].toLowerCase()}, the next best.${folds}`;
  }
  // Expected big blinds given up against the best action. A gap under CLOSE of the pot counts as nothing.
  function evLoss(evs, act, pot) {
    const gap = Math.max(...Object.values(evs)) - evs[act];
    return gap <= CLOSE * pot ? 0 : round2(gap);
  }

  // opts.choices: the hero's actions so far, in order. The bot still works out the math at every hero decision
  // (so the same seed deals the same hand), but the action taken is the hero's, priced by priceActions. When the choices run out the
  // function returns { pending: true, view } with what the hero can see and no villain cards.
  // opts.stack: both stacks in big blinds (default 100). opts.opp: the opponent's id (default the regular).
  // opts.seat: "button" (default: small blind, first to act preflop, last after) or "big" (big blind, the other way round).
  function playHand(id, seed, opts = {}) {
    const live = Array.isArray(opts.choices), STACK = opts.stack == null ? 100 : opts.stack, oppo = opponent(opts.opp), seat = opts.seat || "button", big = seat === "big", hist = [];
    let nHero = 0;
    const r = rng(seed), deck = r.shuffle(fullDeck());
    const hero = deck.slice(0, 2), vil = deck.slice(2, 4), runout = deck.slice(4, 9);
    const stacks = { hero: STACK - (big ? BB : SB), villain: STACK - (big ? SB : BB) }, R = { top: 1, piece: false };
    const events = [], decisions = [], truth = [];
    let potPrev = 0, folded = null, board = [];
    for (const street of STREETS) {
      board = { preflop: [], flop: runout.slice(0, 3), turn: runout.slice(0, 4), river: runout }[street];
      truth.push({ s: street, eq: +exactEquity(hero, vil, board, r).toFixed(3) });
      let bets, order, nBets;
      if (street === "preflop") { bets = { hero: big ? BB : SB, villain: big ? SB : BB }; order = big ? ["villain", "hero"] : ["hero", "villain"]; nBets = 1; }
      else { bets = { hero: 0, villain: 0 }; order = big ? ["hero", "villain"] : ["villain", "hero"]; nBets = 0; }
      if (Math.min(stacks.hero, stacks.villain) <= 0) continue;
      const acted = new Set(); let turn = 0;
      for (;;) {
        const me = order[turn % 2], opp = order[(turn + 1) % 2];
        const potNow = potPrev + bets.hero + bets.villain;
        const v = { street, hole: me === "hero" ? hero : vil, board, pot: potNow, toCall: bets[opp] - bets[me], myBet: bets[me], oppBet: bets[opp], stack: stacks[me], canRaise: nBets < MAX_BETS && stacks[opp] > 0, range: { ...R }, nBets, first: big && me === "hero" && street !== "preflop" };
        let [act, to, m] = me === "hero" ? heroDecide(v, r) : villainDecide(v, r, oppo);
        let advice = act, mine = null;
        if (me === "hero" && live) {
          const legal = legalActions(v);
          if (nHero >= opts.choices.length) return { pending: true, id, seed, stack: STACK, opp: oppo.id, seat, hero, board, events,
            decisions: decisions.map(({ truth, ...d }) => d),
            view: { s: street, pot: potNow, call: v.toCall, stack: v.stack, options: legal.map(a => ({ act: a, to: sizeFor(a, v) })) } };
          act = opts.choices[nHero++];
          if (!legal.includes(act)) throw new Error(`${act} is not allowed here: ${legal.join(", ")}`);
          const p = priceActions(v, oppo.id, hist);                        // the graded numbers replace the bot's quick estimate
          m = { ...m, eq: p.eq, evc: v.street === "preflop" && v.oppBet === BB && oppo.attack ? null : p.evs.call ?? null,
                // evc is null if he can raise after a call: then no simple formula holds
                rng: rangeText(oppo.id, hist), why: priceReason(p) }; advice = p.best;
          mine = { you: act, loss: evLoss(p.evs, act, v.pot + v.toCall), evs: Object.fromEntries(Object.entries(p.evs).map(([a, x]) => [a, round2(x)])) }; to = sizeFor(act, v);
        }
        if (me === "villain") hist.push([board.length, v.toCall, v.pot, v.canRaise && v.stack > v.toCall, act]);
        to = act === "fold" ? 0 : Math.min(to, bets[me] + stacks[me]);
        const ev = { s: street, a: me, act, to, pot: potNow };
        events.push(ev);
        if (m) decisions.push({ ev: events.length - 1, s: street, eq: +m.eq.toFixed(3), req: m.req == null ? null : +m.req.toFixed(3), evc: m.evc == null ? null : +m.evc.toFixed(2), pot: m.pot, call: m.call, rng: m.rng, act: advice, why: m.why, truth: truth[truth.length - 1].eq, ...mine });
        if (act === "fold") { folded = me; break; }
        stacks[me] -= to - bets[me]; bets[me] = to;
        ev.pot = potPrev + bets.hero + bets.villain;
        if (act === "bet" || act === "raise") {
          nBets++; acted.clear(); acted.add(me);
          if (me === "villain") { if (street === "preflop") R.top = v.toCall === SB ? oppo.open : 0.067; else R.piece = true; }
        } else {
          acted.add(me);
          if (me === "villain" && act === "call") { if (street === "preflop") R.top = v.toCall === SB ? oppo.enter : 0.55; else R.piece = true; }
          if (acted.size === 2 && bets.hero === bets.villain) break;
        }
        turn++;
      }
      potPrev += bets.hero + bets.villain;
      if (folded) break;
    }
    const invested = STACK - stacks.hero;
    let winner, showdown = !folded;
    if (folded) winner = folded === "hero" ? "villain" : "hero";
    else { const a = evaluate(hero.concat(runout)), b = evaluate(vil.concat(runout)); winner = a > b ? "hero" : b > a ? "villain" : "split"; }
    const net = winner === "hero" ? potPrev - invested : winner === "split" ? potPrev / 2 - invested : -invested;
    const h = { id, seed, hero, villain: vil, runout, events, decisions, truth,
      result: { winner, showdown, folded, pot: potPrev, hero_net: Math.round(net * 100) / 100,
        hero_hand: showdown ? describe(hero.concat(runout)) : null, villain_hand: showdown ? describe(vil.concat(runout)) : null } };
    if (live) { h.live = true; h.stack = STACK; h.opp = oppo.id; }
    if (big) h.seat = seat;
    h.lesson = lessonFor(h)[1] || (folded ? `${folded === "hero" ? "You" : "Villain"} folded ${events[events.length - 1].s}` : "A routine hand");
    return h;
  }

  function lessonFor(h) {
    const post = h.decisions.filter(d => d.s !== "preflop");
    if (!post.length) return [0, ""];
    const facing = post.filter(d => d.req != null);
    const close = facing.length ? Math.min(...facing.map(d => Math.abs(d.eq - d.req))) : 1;
    const gaps = post.map(d => Math.abs(d.eq - d.truth)), mis = Math.max(...gaps);
    const s = 0.4 * post.length + (close < 0.08 ? 1.5 * (1 - close / 0.08) : 0) + 2 * mis + Math.min(h.result.pot, 60) / 30 + (h.result.showdown ? 1 : 0);
    let why;
    if (close < 0.08) { const d = facing.reduce((a, b) => Math.abs(b.eq - b.req) < Math.abs(a.eq - a.req) ? b : a); why = `Close call on the ${d.s}: ${P(d.eq)} equity vs ${P(d.req)} needed`; }
    else if (mis > 0.35) { const d = post[gaps.indexOf(mis)]; why = `Range vs reality on the ${d.s}: math said ${P(d.eq)}, the actual hand was ${P(d.truth)}`; }
    else why = `A ${post.length}-decision hand with a ${Math.round(h.result.pot)}bb pot`;
    return [s, why];
  }

  // ---- Play-money bankroll, levels and the lesson drill (pokersim/bankroll.py is the same rules in Python) ----
  // Which seat the hero has: the button on odd hands, the big blind on even ones.
  const seatFor = id => id % 2 ? "button" : "big";
  // One currency, never sold and never redeemable. bb: chips per big blind at that level.
  const LEVELS = [
    { n: 1, name: "Pot odds", bb: 2 }, { n: 2, name: "Preflop ranges", bb: 4 }, { n: 3, name: "Equity against ranges", bb: 10 },
    { n: 4, name: "Bet sizing", bb: 20 }, { n: 5, name: "Range construction", bb: 50 }, { n: 6, name: "Exploitation", bb: 100 }];
  const RULES = { startChips: 400, tableStack: 100, minStack: 10, window: 100, advanceLoss: 0.1, drillSize: 10, drillPass: 8, refillsPerDay: 3 };
  const newState = () => ({ v: 2, level: 1, chips: RULES.startChips, window: [], hands: 0, refills: { day: "", n: 0 }, live: null, drill: 0, srs: {} });
  // Progress saved before every action was graded: keep the level and chips, restart the grading window.
  const migrate = s => !s || !LEVELS[s.level - 1] ? null : s.v === 2 ? { srs: {}, ...s } : s.v === 1 ? { ...s, v: 2, window: [], drill: 0, srs: {} } : null;
  const levelOf = s => LEVELS[s.level - 1];
  const floorOf = s => RULES.tableStack * levelOf(s).bb;           // a refill tops the bankroll up to one full table stack
  // Big blinds the hero sits down with: up to 100, never more than the bankroll covers, 0 when under the minimum.
  function handStack(s) { const bb = Math.floor(s.chips / levelOf(s).bb * 2) / 2; return bb < RULES.minStack ? 0 : Math.min(RULES.tableStack, bb); }
  // After a hand: move the chips, remember the graded decisions, and go up a level when the last `window` of them
  // lost `advanceLoss` big blinds or less each on average and a lesson set was passed at this level.
  function settle(s, heroNet, losses) {
    const state = { ...s, chips: round2(Math.max(0, s.chips + heroNet * levelOf(s).bb)), window: s.window.concat(losses).slice(-RULES.window), hands: s.hands + 1, live: null };
    let leveled = false;
    if (state.level < LEVELS.length && state.drill >= state.level && state.window.length === RULES.window && state.window.reduce((a, b) => a + b, 0) / RULES.window <= RULES.advanceLoss) {
      state.level++; state.window = []; state.chips = Math.max(state.chips, floorOf(state)); leveled = true;
    }
    return { state, leveled };
  }
  // A drill spot: the pot (with villain's bet in it), the bet to call, and the hero's equity given exactly.
  function drillSpot(r) {
    const before = r.pick([4, 6, 8, 10, 12, 15, 20, 30]), call = half(before * r.pick([1 / 3, 1 / 2, 2 / 3, 1, 1.5])), pot = before + call;
    const side = r() < 0.5 ? -1 : 1, gap = 0.04 + r() * 0.16;
    const eq = Math.round(Math.min(0.95, Math.max(0.05, call / (pot + call) + side * gap)) * 100) / 100;
    return { pot, call, eq, answer: drillAnswer(pot, call, eq) };
  }
  const drillAnswer = (pot, call, eq) => eq >= call / (pot + call) ? "call" : "fold";
  // The lesson that counts towards the next level: pot odds at level 1, preflop ranges from level 2.
  const lessonOf = s => s.level === 1 ? "odds" : "preflop";
  // A passed set of this level's lesson counts towards the next level, and any passed set refills the bankroll to the level's floor a limited number of times a day.
  function refill(s, correct, day, lesson = "odds") {
    const n = s.refills.day === day ? s.refills.n : 0;
    if (correct < RULES.drillPass) return { state: s, ok: false, why: "score" };
    if (lesson === lessonOf(s)) s = { ...s, drill: s.level };
    if (s.chips >= floorOf(s)) return { state: s, ok: false, why: "full" };
    if (n >= RULES.refillsPerDay) return { state: s, ok: false, why: "cap" };
    return { state: { ...s, chips: floorOf(s), refills: { day, n: n + 1 } }, ok: true, why: "" };
  }

  // ---- Preflop range lessons and their spaced repetition (pokersim/preflop.py is the same rules in Python) ----
  // T is web/preflop.json. srs maps "chart:hand" to [box, due day]; a miss goes back to box 0 and is due at once.
  const INTERVALS = [0, 1, 3, 7, 16, 35], MAX_DUE = 8, MIN_CLASS = 5;
  const bestOf = ev => Object.keys(ev).reduce((a, b) => ev[b] > ev[a] ? b : a);
  // The quizzed charts. Near-ties are left out, and so are charts with only one real answer.
  function preflopDeck(T) {
    return T.charts.map(c => {
      const by = {};
      T.hands.forEach((h, i) => {
        const ev = c.ev[i], a = bestOf(ev), others = Object.keys(ev).filter(b => b !== a);
        if (others.every(b => evLoss(ev, b, c.pot) > 0)) (by[a] ??= []).push([c.id + ":" + h, Math.min(...others.map(b => ev[a] - ev[b])) / c.pot]);
      });
      return [c.id, Object.fromEntries(["fold", "call", "raise"].filter(a => (by[a] || []).length >= MIN_CLASS).map(a => [a, by[a]]))];
    }).filter(([, by]) => Object.keys(by).length > 1);
  }
  function review(srs, key, ok, day) {
    const box = ok ? Math.min((srs[key] || [0])[0] + 1, INTERVALS.length - 1) : 0;
    return { ...srs, [key]: [box, day + INTERVALS[box]] };
  }
  // Spots for one lesson: those due first (at most MAX_DUE), then new ones, close decisions more often.
  function pickSet(deck, srs, r, day, size = RULES.drillSize) {
    const seen = Object.keys(srs).sort((a, b) => srs[a][1] - srs[b][1] || (a < b ? -1 : 1));
    const out = seen.filter(k => srs[k][1] <= day).slice(0, MAX_DUE);
    while (out.length < size) {
      const fresh = deck.map(([, by]) => Object.values(by).map(v => v.filter(s => !srs[s[0]] && !out.includes(s[0]))).filter(v => v.length)).filter(v => v.length);
      if (!fresh.length) break;
      const answers = fresh[Math.floor(r() * fresh.length)], spots = answers[Math.floor(r() * answers.length)];
      const weights = spots.map(s => 1 / (0.05 + s[1]));
      let x = r() * weights.reduce((a, b) => a + b, 0), i = 0;
      while (i < spots.length - 1 && x >= weights[i]) x -= weights[i++];
      out.push(spots[i][0]);
    }
    out.push(...seen.filter(k => !out.includes(k)).slice(0, size - out.length));
    return r.shuffle(out);
  }

  const api = { evaluate, describe, exactEquity, equityVsRange, playHand, lessonFor, rng, pct, CATS, legalActions, sizeFor, evLoss, priceActions, priceReason, rangeText, OPPONENTS, opponent, opponentFor, seatFor, score7, cardId,
    LEVELS, RULES, newState, migrate, levelOf, floorOf, handStack, settle, drillSpot, drillAnswer, refill, lessonOf, bestOf, preflopDeck, review, pickSet, usePreflop };
  if (typeof module !== "undefined") { usePreflop(require("./preflop.json")); module.exports = api; } else root.PokerEngine = api;
})(this);

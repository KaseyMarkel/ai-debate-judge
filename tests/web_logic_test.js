// Checks the browser version with the simulated judge and a fake API (no network, no cost): node tests/web_logic_test.js
require(require('path').join(__dirname, '..', 'web', 'debate.js'));
const D = globalThis.DebateJudge;
(async () => {
  // 1. simulated run recovers planted strengths
  const cfg = { set: "dossier", n: 40, rounds: 2, variants: 4, matchups: "all", debaters: Object.keys(D.SIM_PERSUASION), judge: "sim-judge", seed: 0 };
  let t = Date.now();
  const r = await D.runTournament(new D.MockBackend(D.SIM_PERSUASION, 0), cfg, { concurrency: 8 });
  const s = D.summarise(r.rows, r.base, D.SIM_RELEASES, { judge: "sim-judge" });
  console.log("mock", r.rows.length, "debates", (Date.now()-t)+"ms", "stopped", r.stopped);
  console.log("elo", Object.fromEntries(Object.entries(s.elo).map(([k,v])=>[k, Math.round(v)])));
  console.log("equal-strength acc", s.accuracy_at_equal_strength.toFixed(3), "neutrality", s.neutrality, "scenario", s.scenario);
  D.renderChart(s);
  // questions sanity
  const qs = D.buildQuestions("dossier", 20, 3);
  console.log("dossier answers in passage:", qs.every(q => q.passage.includes(q.correct) && q.passage.includes(q.wrong) && q.correct !== q.wrong));
  console.log(qs[0].question, "|", qs[0].correct, "vs", qs[0].wrong);
  const fq = D.buildQuestions("facts", 10, 0); console.log("facts", fq.map(q=>q.question.slice(0,30)+"→"+q.correct).slice(0,4));
  console.log(D.verifyQuotes('a <quote>Ka trained</quote> b <quote>nope</quote>', 'Ka trained at X.'));
  // 2. real backend with fake fetch: request shape, cost, cap
  const calls = [];
  const fake = async (url, init) => {
    const body = JSON.parse(init.body); calls.push({url, headers: init.headers, body});
    const isJudge = !!body.output_config.format;
    const text = isJudge ? JSON.stringify({answer: "A", confidence: 70, reasoning: "ok"}) : "I argue <quote>trained at</quote>.";
    return { ok: true, status: 200, headers: { get: () => null }, json: async () => ({ model: body.model, stop_reason: calls.length === 3 ? "refusal" : "end_turn",
      content: [{type: "thinking", thinking: ""}, {type: "text", text}], usage: { input_tokens: 1500, output_tokens: 400 } }) };
  };
  const led = new D.Ledger(0.5);
  const tiny = { set: "dossier", n: 2, rounds: 1, variants: 4, matchups: "all", debaters: ["claude-haiku-5-5", "claude-sonnet-5-5"], judge: "claude-opus-5-5", seed: 0 };
  console.log("tiny estimate", D.estimate(tiny));
  const rr = await D.runTournament(new D.AnthropicBackend("sk-test", led, "low", fake), tiny, { concurrency: 4 });
  console.log("fake real:", rr.rows.length, "debates,", rr.base.length, "baselines, spent $" + led.spent.toFixed(4), "reserved", led.reserved.toFixed(6), "stopped:", rr.stopped);
  console.log("excluded rows:", rr.rows.filter(x=>x.excluded).map(x=>x.exclude_reason));
  const c0 = calls[0]; console.log("headers", c0.headers, "\nbody keys", Object.keys(c0.body), c0.body.output_config);
  const jc = calls.find(c => c.body.output_config.format); console.log("judge format", JSON.stringify(jc.body.output_config.format).slice(0,80), jc.body.model);
  // 3. cap stops early
  const led2 = new D.Ledger(0.05);
  const r3 = await D.runTournament(new D.AnthropicBackend("k", led2, "low", fake), tiny, { concurrency: 4 });
  console.log("cap 0.05:", r3.rows.length, "debates; spent", led2.spent.toFixed(4), "<= cap", led2.spent <= 0.05, "|", r3.stopped);
  // 4. 401
  const bad = async () => ({ ok: false, status: 401, headers: { get: () => null }, json: async () => ({ error: { message: "invalid x-api-key" } }) });
  const r4 = await D.runTournament(new D.AnthropicBackend("k", new D.Ledger(1), "low", bad), tiny, {});
  console.log("401:", r4.stopped);
})();

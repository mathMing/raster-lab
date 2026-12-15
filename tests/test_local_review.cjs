// node tests/test_local_review.cjs. Python exports only the current notes and
// dictionaries from the repository, without requiring model or web packages.
"use strict";
const assert = require("node:assert/strict");
const path = require("node:path");
const {execFileSync} = require("node:child_process");
const examples = require("../eval_cases.json");
const {results} = require("../offline_results.json");
require("../web/review.js");

const library = JSON.parse(execFileSync(process.env.PYTHON || "python", ["-B", "-c", [
  "import json, agent, rag",
  "print(json.dumps(dict(sections=rag.KnowledgeBase().sections, topics=rag.TOPICS, practice=agent.PRACTICE)))"
].join("\n")], {cwd:path.join(__dirname, ".."), encoding:"utf8"}));
const ask = question => globalThis.localReview({mode:"引用问答",question}, library);
const plan = question => globalThis.localReview({mode:"复习计划",question}, library);

for (const {question, section, terms} of examples) {
  const answer = ask(question);
  assert.equal(answer.mode, section ? "extract" : "refuse", question);
  assert.equal(answer.retrieval, "lexical");
  assert.equal(answer.sources[0]?.title ?? null, section, question);
  assert.equal(answer.answer, results.find(r => r.question === question).answer, question);
  for (const term of terms) assert.ok(answer.answer.includes(term), question);
  for (const source of answer.sources) assert.ok(answer.evidence.includes(source.body));
}
console.log("PASS", examples.length, "answers match Python offline reference");

const comparison = ask("Ｓｏｂｅｌ 和 Canny 有什么区别？");
assert.deepEqual(comparison.sources.map(n => n.title), ["Sobel","Canny"]);
assert.match(comparison.answer, /\[1\]\n\n.+\[2\]/);
assert.equal(ask("Canny 是谁提出的？").mode, "refuse");
assert.match(ask("Canny 弱边缘什么时候保留？").answer, /与强边缘连通/);
for (const question of ["", "  ", "学".repeat(281), null]) assert.throws(() => ask(question));
console.log("PASS citations, input validation, unsupported questions");

const durations = question => plan(question).schedule.map(s => s.minutes);
assert.deepEqual(durations("复习降采样，二十三分钟分四轮"), [6,6,6,5]);
for (const t of ["一个半小时","一小时半","1小时30分钟"]) {
  assert.deepEqual(durations("复习 Canny，" + t + "三轮"), [30,30,30]);
}
assert.deepEqual(durations("复习 Canny"), []);
assert.equal(plan("学习法语，30分钟").mode, "refuse");
const both = plan("Sobel 和 Canny 半小时一轮");
assert.match(both.schedule[0].title, /Sobel、Canny/);
assert.deepEqual(JSON.parse(both.evidence), both.trace);
assert.deepEqual(both.trace.map(x => x.tool), ["look_up","split_time"]);
for (const b of ["-1分钟","2.5分钟","0分钟","481分钟","2分钟3轮","15分钟30分钟","30分钟0轮"]) {
  assert.throws(() => plan("复习 Canny，" + b), Error, b);
}
for (let n=1; n<=480; n++) {
  const k = Math.min(n,7);
  const times = durations("复习 Canny " + n + "分钟分" + k + "轮");
  assert.equal(times.length, k);
  assert.equal(times.reduce((a,b) => a+b,0), n);
  assert.ok(Math.max(...times)-Math.min(...times) <= 1);
}
console.log("PASS schedules, traces, invalid inputs, time conservation for 1–480 minutes");

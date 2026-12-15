// node tests/test_local_review.cjs. Compare both local implementations
// without loading any model or web packages.
"use strict";
const assert = require("node:assert/strict");
const path = require("node:path");
const {execFileSync} = require("node:child_process");
const examples = require("../eval_cases.json");
const {results} = require("../offline_results.json");
require("../web/review.js");

const turns = [
  "Canny 怎么保留弱边缘？它的默认阈值是多少？缩小图像前为什么要低通？",
  "Sobel 的 Gx 对哪种走向的边更敏感？把导数存成无符号数有什么风险？",
  "中值滤波适合哪种噪声？窗口过大有什么风险？为什么要固定随机种子？",
  "Canny 和 Sobel 有何区别？它的时间复杂度呢？",
  "Canny 怎么调阈值；Sobel 和 Canny 如何比较；Sobel 的负梯度如何保存",
  "Canny 是哪位发明的？SSIM 怎么算？",
  "高斯平滑的 sigma 为 1.5 会怎样，另外为什么要缩小图像前低通？",
  "  缩图出现混叠怎么办？\n\n  直方图均衡会偏色吗？  ",
  "Sobel 有什么作用？它的默认参数呢？它有什么缺点？",
  "锐化；中值滤波；高斯平滑；二值化；形态学；降采样",
  "？？？",
  "椒盐噪声很多。哪种滤波适合？",
  "先说 Sobel，再讲 Canny， 再解释降采样",
  "PSNR 的公式是什么？代入求具体数值",
  "比较高斯平滑。窗口影响大吗？怎么选？",
];
const cases = [...examples.map(e => e.question), ...turns];
const {library, reference} = JSON.parse(execFileSync(process.env.PYTHON || "python", ["-B", "-c", [
  "import sys, json, agent, rag, evidence, course_model",
  "course_model.available = lambda _: False",
  "kb = rag.KnowledgeBase()",
  "library = dict(sections=kb.sections, topics=rag.TOPICS, practice=agent.PRACTICE)",
  "reference = [evidence.answer_parts(kb, q.strip()) for q in json.load(sys.stdin.buffer)]",
  "print(json.dumps(dict(library=library, reference=reference)))"
].join("\n")], {cwd:path.join(__dirname, ".."), encoding:"utf8", input:JSON.stringify(cases)}));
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

for (const [index, question] of cases.entries()) {
  const {evidence, ...response} = ask(question);
  assert.deepEqual(response, reference[index], question);
  for (const part of response.parts) {
    if (part.status === "missing") {
      assert.deepEqual(part.quotes, []);
      assert.deepEqual(part.source_ids, []);
      assert.doesNotMatch(part.answer, /\[\d+\]/);
    } else {
      assert.ok(part.quotes.length > 0);
      for (const {source_id, text} of part.quotes) {
        assert.ok(part.source_ids.includes(source_id));
        assert.ok(response.sources[source_id-1].body.includes(text));
        assert.ok(part.answer.includes(text));
        assert.ok(evidence.includes(text));
      }
    }
  }
}
const partial = ask(turns[0]);
assert.equal(partial.mode, "partial");
assert.deepEqual(partial.parts.map(p => p.status), ["supported","missing","supported"]);
assert.deepEqual(partial.parts.map(p => p.source_ids), [[1],[],[2]]);
assert.deepEqual(ask(turns[1]).parts.map(p => p.inherited), ["","Sobel"]);
assert.deepEqual(ask(turns[3]).parts.map(p => p.inherited), ["",""]);
assert.deepEqual(ask(turns[4]).parts.map(p => p.source_ids), [[1],[2,1],[2]]);
assert.equal(ask(turns[5]).retrieval, "none");
assert.equal(ask(turns[6]).parts.length, 2);
assert.equal(ask(turns[8]).parts[2].inherited, "");
assert.equal(ask(turns[9]).parts.length, 6);
assert.equal(ask(turns[11]).parts[0].question, turns[11]);
assert.equal(ask(turns[12]).parts.length, 3);
assert.equal(ask(turns[13]).parts[1].retrieval, "none");
assert.equal(ask(turns[14]).parts[1].inherited, "高斯平滑");
assert.throws(() => ask(turns[9] + "；插值"), /最多提 6/);
console.log("PASS", cases.length, "Python/browser answer traces, partial coverage, context and citation checks");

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

"""Build a self-contained, offline review of two paired runs in each mode."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from statistics import median
import json

from study_eval import assess, summarize

ROOT = Path(__file__).resolve().parent


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def verified():
    suite = read("study_cases.json")
    notes = read("data/image_notes.txt")
    questions = json.loads(suite)
    data = {}
    for mode in ["model", "offline"]:
        pair = []
        for ver in ["v4", "v5"]:
            result = json.loads(read(f"study_{ver}_{mode}.json"))
            assert result["requested_mode"] == mode
            assert result["suite_sha256"] == sha256(suite.encode()).hexdigest()
            assert result["notes_sha256"] == sha256(notes.encode()).hexdigest()
            for case, row in zip(questions, result["cases"], strict=True):
                assert all(case[k] == row[k] for k in ["id", "question", "category"])
                assert row["checks"] == assess(case, row["response"])
                assert row["passed"] == all(c["passed"] for c in row["checks"])
            assert result["overall"] == summarize(result["cases"])
            counts = Counter(p["mode"] for x in result["cases"] for p in x["response"].get("parts", []))
            print(mode, ver, "parts", dict(counts), "median per request",
                  median(x["seconds"] for x in result["cases"]), "s")
            pair.append(dict(overall=result["overall"], cases=[
                {**{k: x[k] for k in ["id","question","category","passed","checks","seconds"]},
                 "answer": x["response"]["answer"],
                 "titles": [s["title"] for s in x["response"]["sources"]]}
                for x in result["cases"]]))
        print("changes", Counter((x["passed"], y["passed"]) for x, y in zip(pair[0]["cases"], pair[1]["cases"])))
        data[mode] = pair
    return data


PAGE = """<!doctype html>
<html lang="zh-CN"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>光栅实验室 · 20 道题的前后对照</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f5f7fa;color:#162944;font:15px/1.75 system-ui,"Microsoft YaHei",sans-serif}
main{max-width:1080px;margin:auto;padding:40px 24px 76px}header,section,article{background:white;padding:24px 28px;border:1px solid #dbe2ed;border-radius:16px;margin-bottom:20px}
header{border-top:5px solid #215ad8}h1{font-size:clamp(23px,4vw,34px);line-height:1.4;margin:8px 0}small,p{color:#52617d}h2{font-size:20px;margin:0 0 12px}
a,button{color:#154bb5}select,button{padding:9px 12px;font:inherit;border:1px solid #cbd7eb;background:white;border-radius:8px;cursor:pointer}
.controls,nav,.pills{display:flex;gap:10px;flex-wrap:wrap;align-items:center}nav{margin:22px 0}
button{min-width:56px}button[aria-pressed=true]{outline:3px solid #214cc1;outline-offset:2px}
.good{background:#e4f5f0;color:#056655}.bad{background:#fff2db;color:#905115}
.pills span{font-size:13px;border-radius:6px;padding:4px 9px}#scores,#pair{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}
#pair{grid-template-columns:1fr 1fr}article{margin:0;padding:18px}article div+div{margin-top:12px}.response{white-space:pre-line;overflow-wrap:anywhere}
strong{font-size:20px;display:block;margin-bottom:6px}section{padding:20px}meter{display:block;width:100%;height:18px}
.gauge{height:7px;border-radius:5px;margin:5px 0 8px;background:#edf1f8;overflow:hidden}.gauge b{display:block;height:100%;background:#9eafc9}
.gauge:last-child b{background:#2864db}.foot{font-size:14px;margin-top:24px}
@media(max-width:710px){#scores,#pair{grid-template-columns:1fr}main{padding:16px 12px}header,section{padding:16px}#scores{gap:8px;margin-bottom:12px}section{margin:0}nav{gap:8px}button{min-width:52px;padding:7px}}
</style></head><body><main>
<header><small>光栅实验室　/　引用问答评测</small><h1>一条消息问三件事，答全了吗？</h1>
<p>两版使用相同的 14 节笔记和 20 道固定题。每题的所有检查项通过，才算整题通过。可切换推理方式，点题号逐条核对。</p>
<div class="controls"><select id="mode" aria-label="推理方式"><option value="model">模型版 · BGE 与 Qwen</option><option value="offline">轻量版 · 关键词与摘录</option></select>
<button id="example">查看轻量版的漏答</button></div></header>
<div id="scores"></div><b>选择题号</b>　<small>绿色表示新版通过，橙色表示仍有遗漏</small>
<nav id="nav" aria-label="题号"></nav><div id="question" aria-live="polite"></div><div id="pair"></div>
<div class="foot"><b>如何解读</b>
<p>有依据的子问须在预期章节对应的引文和原文中同时找到预设关键词。混合题要求缺资料的子问有单独提示、保留提问线索且无引用。两版输出结构不同，整组拒答无法通过混合题。测试包含三主题、混合提问等专门挑战旧版限制的情形，不能据此推算实际使用的准确率。题目与标记在新版运行前固定，由 AI 辅助编写。未测量学习效果。</p>
<a href="study_cases.json">全部题目</a>　<a href="study_eval.py">评分代码</a>　<a href="docs/research.md">论文与方法</a></div>
</main><script>
const data=PAYLOAD;
const id=k=>document.getElementById(k);
const el=(tag,text,cls="")=>{const x=document.createElement(tag);x.textContent=text;x.className=cls;return x};
let selected=4;
function draw(){
 const runs=data[id("mode").value];
 id("scores").replaceChildren();
 for(const [key,label] of [["questions","整题通过"],["evidence","有据子问覆盖"],["abstention","无据子问明确拒答"]]){
   const card=el("section","");card.append(el("strong",label));
   runs.forEach((r,i)=>{
     const {passed,count}=r.overall[key], bar=el("div","","gauge"),fill=el("b","");
     fill.style.width=100*passed/count+"%";bar.append(fill);
     card.append(el("div",(i?"v5":"v4")+"　"+passed+" / "+count),bar);
   });
   id("scores").append(card);
 }
 id("nav").replaceChildren();
 runs[1].cases.forEach((c,i)=>{
   const b=el("button",c.id,c.passed?"good":"bad");
   b.setAttribute("aria-pressed",String(i===selected));
   b.onclick=()=>{selected=i;draw();id("nav").children[i].focus({preventScroll:true})};
   id("nav").append(b);
 });
 const q=runs[1].cases[selected];
 id("question").replaceChildren(el("small",q.id+"　/　"+q.category),el("h2",q.question));
 id("pair").replaceChildren();
 runs.forEach((r,i)=>{
   const c=r.cases[selected], card=el("article",""),checks=el("div","","pills");
   card.append(el("strong",(i?"v5":"v4")+"　"+(c.passed?"整题通过":"未通过")));
   for (const t of c.checks) checks.append(el("span",(t.passed?"✓ ":"× ")+(t.source?t.source+" · "+t.terms.join("、"):"缺少资料 · "+t.anchor),t.passed?"good":"bad"));
   card.append(checks,el("div",c.answer,"response"),el("p",c.titles.map((s,i)=>"["+(i+1)+"] "+s).join("　")||"没有引用"));
   id("pair").append(card);
 });
}
id("mode").onchange=draw;
id("example").onclick=()=>{id("mode").value="offline";selected=data.offline[1].cases.findIndex(x=>!x.passed);if(selected<0)selected=0;draw();id("question").scrollIntoView({block:"center"})};
draw();
</script></body></html>"""


if __name__ == "__main__":
    payload = json.dumps(verified(), ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    (ROOT / "STUDY.html").write_text(PAGE.replace("PAYLOAD", payload), encoding="utf-8")

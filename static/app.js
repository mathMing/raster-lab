"use strict";

const $ = id => document.getElementById(id);
const callService = window.browserService || window.fetch.bind(window);
const all = selector => Array.from(document.querySelectorAll(selector));
const views = ["lab", "ask", "plan", "history"];
const names = {Canny:"Canny 边缘检测", Sobel:"Sobel 梯度", 中值滤波:"中值滤波", 高斯平滑:"高斯平滑", 降采样:"降采样", 直方图均衡:"直方图均衡"};
const questions = {
  Canny:"Canny 的强边缘和弱边缘如何区分？", Sobel:"Sobel 为什么要保留负梯度？",
  中值滤波:"椒盐噪声优先尝试哪种滤波？", 高斯平滑:"高斯平滑的标准差怎样影响细节？",
  降采样:"缩小图像前如何降低混叠？", 直方图均衡:"直方图均衡适合哪些图像？"
};
const historyKey = "guangshan.history.v1";
let records = [];
try {
  const stored = JSON.parse(localStorage.getItem(historyKey) || "[]");
  if (Array.isArray(stored)) records = stored.filter(r => r && views.includes(r.page) && r.page !== "history");
} catch { /* Read-only sessions can still run the experiments. */ }

function el(tag, text = "", className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

function action(title, click, cls = "link") {
  const button = el("button", title, cls);
  button.type = "button";
  button.onclick = click;
  return button;
}

let toastTimer;
function toast(text) {
  clearTimeout(toastTimer);
  $("toast").textContent = text;
  $("toast").hidden = false;
  toastTimer = setTimeout(() => $("toast").hidden = true, 3200);
}

function saveRecords() {
  records = records.slice(0, 50);
  try {
    localStorage.setItem(historyKey, JSON.stringify(records));
    return true;
  } catch {
    toast("无法写入浏览器存储，本次记录仅在当前页面可用。");
    return false;
  }
}

function remember(record) {
  record.date = Date.now();
  records.unshift(record);
  return saveRecords();
}

function modal(title, ...children) {
  $("dialogTitle").textContent = title;
  $("dialogBody").replaceChildren(...children);
  $("modal").showModal();
}
$("close").onclick = () => $("modal").close();
$("modal").onclose = () => {
  if ($("dialogBody").contains($("stage"))) $("stageHost").append($("stage"));
};
$("enlarge").onclick = () => modal("完整预览", $("stage"));
$("help").onclick = () => modal("使用帮助",
  el("h3","做一组对照实验"),el("p","在示例中选图，或选择 8 MB、1600 万像素以内的静态 JPEG、PNG、WebP。左右拖动分隔线或用方向键移动。放大预览可看完整图片。"),
  el("h3","查原理，定计划"),el("p","点击「查看原理」查找相关笔记。问答结果会标明原文出处和实际使用的检索方式。计划支持一句话设定时长，逐轮打勾保存进度。"),
  el("h3","数据保存在哪里？"),el("p","图片直接在浏览器内计算，页面不向服务器上传图片。问答、计划与主动保存的实验参数保存在本浏览器，可随时删除。个人图片复做时需重新选择。"));
$("retry").onclick = () => location.reload();

let methods = {}, notes = [];
let method = "Canny", params = {}, sample = "kyoto", file = null;
let previewURL = "", uploadURL = "", stats = {};
let generation = 0, previewTimer, requestController;

function navigate() {
  $("toast").hidden = true;
  const page = views.includes(location.hash.slice(1)) ? location.hash.slice(1) : "lab";
  for (const id of views) $(id).hidden = id !== page;
  for (const a of all("nav a")) {
    if (a.hash === "#" + page) a.setAttribute("aria-current","page");
    else a.removeAttribute("aria-current");
  }
  if (page === "history") showHistory();
  window.scrollTo(0, 0);
}
window.addEventListener("hashchange", navigate);
navigate();

function setView(mode) {
  $("stage").dataset.view = mode;
  for (const b of all("[data-view][type=button], #views button")) {
    b.setAttribute("aria-pressed", String(b.dataset.view === mode));
  }
}
for (const b of all("#views button")) b.onclick = () => setView(b.dataset.view);
$("split").oninput = () => $("stage").style.setProperty("--cut", $("split").value + "%");

function renderControls(values = {}) {
  $("controls").replaceChildren();
  $("method").value = method;
  $("hint").textContent = methods[method].hint;
  params = {};
  for (const spec of methods[method].params) {
    const {key,label,min,max,step} = spec;
    const group = el("div","","control");
    const row = el("div","","spread");
    const title = el("label",label);
    title.htmlFor = "range-" + key;
    const slider = Object.assign(el("input"),{type:"range",min,max,step,id:title.htmlFor});
    const number = Object.assign(el("input"),{type:"number",min,max,step,id:"num-" + key});
    number.setAttribute("aria-label", label + "数值");
    const update = (value, submit) => {
      let v = Math.max(min, Math.min(max, min + Math.round((value-min)/step)*step));
      if (key === "low" && params.high !== undefined) v = Math.min(v, params.high-1);
      if (key === "high") v = Math.max(v, params.low+1);
      params[key] = v;
      slider.value = number.value = v;
      slider.style.setProperty("--pct", 100*(v-min)/(max-min) + "%");
      if (submit) preview(155);
    };
    update(values[key] ?? spec.default, false);
    slider.oninput = () => update(Number(slider.value), true);
    number.onchange = () => update(number.value === "" ? params[key] : Number(number.value), true);
    number.onkeydown = e => { if (e.key === "Enter") number.blur(); };
    row.append(title,number);
    const bounds = el("div","","spread");
    bounds.append(el("small",min),el("small",max));
    group.append(row,slider,bounds);
    $("controls").append(group);
  }
}
$("method").onchange = e => {
  method = e.target.value;
  renderControls();
  preview();
};
$("reset").onclick = () => {
  renderControls();
  $("split").value = 60;
  $("split").oninput();
  setView("both");
  preview();
};
function chooseImage(id, upload = null) {
  clearComparison();
  if (uploadURL) URL.revokeObjectURL(uploadURL);
  sample = id;
  file = upload;
  uploadURL = file ? URL.createObjectURL(file) : "";
  $("original").src = uploadURL || new URL(sample + ".jpg", document.querySelector("[data-img=kyoto] img").src).href;
  $("stage").classList.toggle("custom", Boolean(file));
  $("filename").textContent = file ? file.name : document.querySelector('[data-img="' + id + '"] img').alt;
  for (const b of all("[data-img]")) b.setAttribute("aria-pressed", String(b.dataset.img === id));
  setView("both");
  preview();
}
for (const b of all("[data-img]")) b.onclick = () => chooseImage(b.dataset.img);
$("upload").onclick = () => $("file").click();
function uploadFile(selected) {
  if (!selected) return;
  if (selected.size > 8388608 || !selected.size) return toast("请选择不超过 8 MB 的非空图片。");
  if (!/image\/(jpeg|png|webp)$/.test(selected.type)) return toast("支持静态 JPEG、PNG、WebP 文件。");
  chooseImage("",selected);
}
$("file").onchange = e => { uploadFile(e.target.files[0]); e.target.value = ""; };
$("stage").ondragover = e => e.preventDefault();
$("stage").ondrop = e => { e.preventDefault(); uploadFile(e.dataTransfer.files[0]); };

async function checked(response) {
  if (response.ok) return response;
  const info = await response.json().catch(() => ({}));
  throw new Error(info.error || "服务暂时不可用，请稍后重试。");
}
function errorText(e) {
  if (e.name === "TimeoutError") return "请求超时，请稍后重试。";
  return e instanceof TypeError ? "暂时无法连接服务，请检查网络后重试。" : e.message;
}

function preview(delay = 0) {
  if (!methods[method]) return;
  const revision = ++generation;
  clearTimeout(previewTimer);
  requestController?.abort();
  $("save").disabled = $("download").disabled = true;
  $("labError").hidden = true;
  $("progress").hidden = false;
  $("metrics").replaceChildren();
  if (!delay) $("output").hidden = true;
  $("tag").textContent = names[method];
  previewTimer = setTimeout(async () => {
    const data = new FormData();
    data.set("method",method);
    data.set("params",JSON.stringify(params));
    if (file) data.set("file",file);
    else data.set("sample",sample);
    requestController = new AbortController();
    const timer = setTimeout(() => requestController.abort(), 30000);
    let url;
    try {
      const response = await checked(await callService("/api/process",{method:"POST",body:data,signal:requestController.signal}));
      const png = await response.blob();
      url = URL.createObjectURL(png);
      const image = new Image();
      image.src = url;
      await image.decode();
      if (generation !== revision) return;
      if (previewURL) URL.revokeObjectURL(previewURL);
      previewURL = url;
      $("output").src = url;
      $("output").hidden = false;
      stats = JSON.parse(response.headers.get("X-Stats"));
      Object.entries(stats).forEach(([key,value],i) => {
        $("metrics").append(el(i ? "em" : "span",key), el("b",value));
      });
      $("save").disabled = $("download").disabled = false;
      if (!$("design").hasAttribute("aria-busy")) $("compareNow").disabled = false;
    } catch (error) {
      if (generation !== revision) return;
      $("labError").hidden = false;
      $("output").hidden = true;
      $("labError").replaceChildren(el("p", error.name === "AbortError" ? "处理超时。" : errorText(error)),
        action("重新处理", () => { setView("both"); preview(); }));
      setView("before");
    } finally {
      clearTimeout(timer);
      if (url && previewURL !== url) URL.revokeObjectURL(url);
      if (generation === revision) $("progress").hidden = true;
    }
  },delay);
}
$("download").onclick = () => {
  const link = el("a");
  link.href = previewURL;
  link.download = method + "-" + Object.values(params).join("-") + ".png";
  link.click();
};
$("save").onclick = () => {
  const info = methods[method].params.map(p => p.label + " " + params[p.key]).join(" · ");
  if (remember({page:"lab",title:names[method]+" · "+$("filename").textContent, method,
                params:{...params},sample,info,stats})) toast("已保存到学习记录");
};
$("why").onclick = () => ask(questions[method]);

function showNotes() {
  const term = $("search").value.toLowerCase().trim();
  const list = $("notes");
  list.replaceChildren();
  for (const note of notes) {
    if (!(note.title + note.body).toLowerCase().includes(term)) continue;
    list.append(sourceBlock(note));
  }
  if (!list.children.length) list.append(el("p","没有匹配的笔记，请换一个关键词。","note-text"));
}

function sourceBlock(note, index) {
  const box = el("details");
  const prefix = index ? "[" + index + "] " : "";
  box.append(el("summary",prefix + note.title), el("p",note.body));
  if (Object.hasOwn(methods,note.title)) {
    box.append(action("去做实验", () => {
      method = note.title;
      renderControls();
      setView("both");
      preview();
      location.hash = "lab";
    }));
  }
  box.append(action("加入复习", () => {
    $("topic").value = note.title;
    $("free").open = false;
    syncFree();
    location.hash = "plan";
    $("schedule").replaceChildren(el("h2","准备复习 " + note.title), el("p","调整时长和轮数，生成本次安排。"));
  }));
  return box;
}
$("search").oninput = showNotes;
function ask(text) {
  $("question").value = text;
  location.hash = "ask";
  $("askForm").requestSubmit();
}
function suggestions() {
  const chips = el("div","","chips");
  for (const q of [questions.Canny,questions.中值滤波,questions.降采样,"Sobel 和 Canny 有什么区别？"]) {
    chips.append(action(q,()=>ask(q),""));
  }
  $("answer").replaceChildren(el("h2","常见实验问题"),chips);
}
$("question").onkeydown = e => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    $("askForm").requestSubmit();
  }
};

function syncFree() {
  for (const id of ["topic","minutes","rounds"]) $(id).disabled = $("free").open;
  $("request").required = $("free").open;
  for (const b of all("[data-min]")) b.disabled = $("free").open;
}
$("free").ontoggle = syncFree;
for (const b of all("[data-min]")) b.onclick = () => $("minutes").value = b.dataset.min;

function renderResult(record) {
  const {page,result,title} = record;
  const box = page === "plan" ? $("schedule") : $("answer");
  const retrieval = result.retrieval === "hybrid" ? "BGE + 关键词检索" : "关键词检索";
  const methodLabel = result.mode === "model" ? (page === "plan" ? "Qwen 提取参数" : "Qwen 选句") :
      result.mode === "refuse" ? "资料不足" : (page === "plan" ? "规则解析" : "原文摘录");
  box.replaceChildren(el("h2",title),el("div",retrieval + " · " + methodLabel,"meta"),
                      el("div",result.answer,"answer-text"));
  if (result.schedule?.length) {
    const meter = el("progress");
    const count = el("small");
    meter.max = result.schedule.length;
    meter.setAttribute("aria-label","已完成轮次");
    const update = () => {
      meter.value = record.done.length;
      count.textContent = "已完成 " + meter.value + " / " + meter.max + " 轮";
    };
    update();
    box.append(count,meter);
    result.schedule.forEach((item,i) => {
      const row = el("label","","lesson");
      const check = Object.assign(el("input"),{type:"checkbox",checked:record.done.includes(i)});
      check.onchange = () => {
        record.done = record.done.filter(n => n !== i);
        if (check.checked) record.done.push(i);
        update();
        if (records.includes(record)) saveRecords();
      };
      const desc = el("span");
      desc.append(el("strong",(i+1) + ". " + item.title),item.detail);
      row.append(check,desc,el("b",item.minutes+" 分钟"));
      box.append(row);
    });
  }
  if (result.sources.length) box.append(el("h3","笔记依据","note-text"));
  result.sources.forEach((s,i) => {
    const item = sourceBlock(s,i+1);
    item.open = i === 0 && page === "ask";
    box.append(item);
  });
  if (result.trace) {
    const details = el("details");
    details.append(el("summary","查看工具调用记录"),el("pre",JSON.stringify(result.trace,null,2)));
    box.append(details);
  }
  if (page === "ask") {
    const actions = el("div","","chips");
    actions.append(action("复制答案与来源",async () => {
      try {
        await navigator.clipboard.writeText(result.answer + "\n" + result.evidence);
        toast("已复制");
      } catch {
        const range = document.createRange();
        range.selectNodeContents(box);
        window.getSelection().removeAllRanges();
        window.getSelection().addRange(range);
        toast("已选中，请使用系统复制功能");
      }
    },""),action("换个问题", () => { suggestions(); $("question").focus(); $("question").select(); },""));
    box.append(actions);
  }
}

const pending = {};
async function submit(page, text) {
  const box = page === "ask" ? $("answer") : $("schedule");
  if (!text.trim()) return toast("请填写想复习的内容。");
  pending[page]?.abort();
  const controller = pending[page] = new AbortController();
  const timeout = setTimeout(() => controller.abort(),90000);
  const btn = $(page+"Form").querySelector(".primary");
  btn.disabled = true;
  box.setAttribute("aria-live","polite");
  box.replaceChildren(el("p","正在检索笔记，请稍候…"));
  try {
    const response = await checked(await callService("/review",{
      method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({mode:page === "ask" ? "引用问答" : "复习计划",question:text}),
      signal:controller.signal
    }));
    const result = await response.json();
    if (pending[page] !== controller) return;
    const record = {page,title:text,result,done:[]};
    if (result.mode !== "refuse") remember(record);
    renderResult(record);
  } catch (e) {
    if (pending[page] === controller) {
      const error = el("div",e.name === "AbortError" ? "等待超时，请重新提交。" : errorText(e));
      error.setAttribute("role","alert");
      box.replaceChildren(error,action("重试",()=>submit(page,text)));
    }
  } finally {
    clearTimeout(timeout);
    if (pending[page] === controller) {
      btn.disabled = false;
      delete pending[page];
      if (location.hash === "#history") showHistory();
      if (!$(page).hidden && innerWidth < 881) box.scrollIntoView({block:"nearest"});
    }
  }
}
$("askForm").onsubmit = e => { e.preventDefault(); submit("ask",$("question").value); };
$("planForm").onsubmit = e => {
  e.preventDefault();
  if (!$("free").open && !$("topic").value.trim()) {
    $("topic").focus();
    return toast("请填写复习主题。");
  }
  const text = $("free").open ? $("request").value :
    "复习" + $("topic").value.trim() + "，" + $("minutes").value + "分钟分" + $("rounds").value + "轮";
  submit("plan",text);
};

function recall(record) {
  const {page} = record;
  if (page === "lab") {
    if (!record.sample) {
      const picker = el("input");
      picker.type = "file";
      picker.accept = $("file").accept;
      picker.onchange = () => {
        const picked = picker.files[0];
        if (!picked) return;
        if (!picked.size || picked.size > 8388608 || !/^image\/(jpeg|png|webp)$/.test(picked.type))
          return toast("请选择 8 MB 以内的 JPEG、PNG 或 WebP 图片。");
        method = record.method;
        renderControls(record.params);
        chooseImage("", picked);
        $("modal").close();
        location.hash = "lab";
      };
      modal("重新选择图片", el("p","记录保留了实验参数。请选择原始图片，或使用相同参数处理另一张图片。"),
            action("选择图片", () => picker.click(), "primary full"));
      return;
    }
    method = record.method;
    renderControls(record.params);
    chooseImage(record.sample);
  } else {
    pending[page]?.abort();
    delete pending[page];
    $(page+"Form").querySelector(".primary").disabled = false;
    if (page === "ask") $("question").value = record.title;
    else {
      $("free").open = true;
      $("request").value = record.title;
      syncFree();
    }
    renderResult(record);
  }
  location.hash = page;
}
function showHistory() {
  const box = $("records");
  box.replaceChildren();
  $("clear").disabled = !records.length;
  if (!records.length) {
    const empty = el("div","","empty");
    empty.append(el("h3","还没有学习记录"),el("p","保存一组实验参数，或完成一次问答和复习计划。"),
                 action("打开实验台",()=>location.hash="lab","primary"));
    empty.firstChild.style.justifyContent = "center";
    box.append(empty);
  }
  for (const record of records) {
    const row = el("div","","row");
    const open = action(record.title,()=>recall(record),"open");
    const label = {lab:"图像实验",ask:"知识问答",plan:"复习计划"}[record.page];
    open.prepend(el("small",label+" · "+new Date(record.date).toLocaleString("zh-CN")));
    if (record.info) open.append(el("small",record.info+" · "+Object.values(record.stats).join(" · ")));
    if (record.result?.schedule?.length) open.append(el("small","已完成 "+record.done.length+" / "+record.result.schedule.length+" 轮"));
    row.append(open,action("删除",()=>confirmDelete(record),"bare"));
    box.append(row);
  }
}
function confirmDelete(record) {
  modal(record ? "删除这条记录？" : "清空全部学习记录？",el("p","删除后无法恢复。"),
    action("确认删除",()=>{
      records = record ? records.filter(r=>r !== record) : [];
      saveRecords();
      $("modal").close();
      showHistory();
      for (const page of ["ask","plan"]) {
        if (!record || record.page === page) {
          if (page === "ask") { $("question").value = ""; suggestions(); }
          else { $("schedule").replaceChildren(el("p","生成计划后，可以在这里逐轮打勾。")); $("request").value = ""; }
        }
      }
    },"primary full"));
}
$("clear").onclick = () => confirmDelete(null);

async function init() {
  try {
    const response = await checked(await callService("/api/library"));
    const info = await response.json();
    methods = info.methods;
    notes = info.sections;
    for (const key of Object.keys(methods)) $("method").add(new Option(names[key] || key,key));
    for (const note of notes) $("subjects").append(new Option(note.title,note.title));
    renderControls();
    preview();
    showNotes();
    suggestions();
    const previous = records.find(r => r.page === "plan");
    if (previous) renderResult(previous);
    else $("schedule").append(el("h2","今天想复习什么？"),el("p","从一个主题开始，计划会列出每轮的时间和练习内容。"),
        action("试试 23 分钟的降采样练习",()=>{
          $("topic").value="降采样";
          $("minutes").value=23;
          $("rounds").value=4;
          $("free").open=false;
          syncFree();
          $("planForm").requestSubmit();
        }));
  } catch { $("init").hidden = false; }
}
init();

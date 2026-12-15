"use strict";
// A run owns its previews. A newer run or another source cancels the old one.
let batch = null;
function clearComparison() {
  if (batch) {
    batch.controller.abort();
    batch.urls.forEach(u => URL.revokeObjectURL(u));
  }
  batch = null;
  $("benchResult").replaceChildren();
  $("benchMode").textContent = "单变量 · 同一张图";
  $("design").removeAttribute("aria-busy");
  $("compareNow").disabled = false;
}
function exportCSV(spec, rows) {
  const first = rows[0].stats;
  const table = [["算法",spec.label,"固定参数",...Object.keys(first)]];
  for (const row of rows) {
    table.push([spec.method,row.value,JSON.stringify(spec.fixed),...Object.values(row.stats)]);
  }
  const csv = table.map(row=>row.map(v=>'"'+String(v).replace(/"/g,'""')+'"').join(",")).join("\r\n");
  const a = el("a");
  a.href = URL.createObjectURL(new Blob(["\ufeff",csv],{type:"text/csv;charset=utf-8"}));
  a.download = spec.method+"-"+spec.key+".csv";
  a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),3000);
}

function displayBatch(run, {spec,source,mode}, rows) {
  const box = $("benchResult");
  const fixed = methods[spec.method].params.filter(p=>p.key!==spec.key).map(p=>p.label+" "+spec.fixed[p.key]).join(" · ");
  const head = el("div","","spread");
  head.append(el("h3",names[spec.method]+" · "+spec.label), action("导出 CSV",()=>exportCSV(spec,rows)));
  const grid = el("div","","runs");
  for (const row of rows) {
    const tile = action("",()=>{
      if (batch!==run) return;
      for(const b of grid.children) b.setAttribute("aria-pressed",String(b===tile));
      method = spec.method;
      renderControls(row.params);
      setView("both");
      preview();
      $("stageHost").scrollIntoView({block:"center"});
    },"run");
    const img = el("img");
    img.src=row.url;
    img.alt=spec.label+" "+row.value+" 的处理结果";
    tile.append(img,el("b",spec.label+" "+row.value));
    for (const [k,v] of Object.entries(row.stats)) tile.append(el("small",k+" "+v));
    grid.append(tile);
  }
  const evidence=sourceBlock(source,1);
  $("benchMode").textContent=mode==="model"?"Qwen 选工具 · OpenCV 实测":"规则选工具 · OpenCV 实测";
  const download=head.lastElementChild;
  download.remove();
  const host=el("div");
  box.replaceChildren(head,host);
  const reveal=()=>{
    if(batch!==run || grid.isConnected) return;
    head.append(download);
    box.append(el("p","同一张原图"+(fixed?" · 固定"+fixed:"")+" · 选择下图可应用参数","notice"),
      grid,el("p",spec.note,"observation"),evidence);
  };
  if(run.predict) window.predictExperiment(host,spec,rows,reveal);
  else reveal();
}
async function compare(question) {
  clearComparison();
  const run = batch = {controller:new AbortController(), urls:[],predict:$("predictMode").checked};
  const {signal} = run.controller;
  const timer=setTimeout(()=>run.controller.abort(),120000);
  const box = $("benchResult");
  $("design").setAttribute("aria-busy","true");
  $("compareNow").disabled=true;
  box.textContent="正在确定实验变量…";
  try {
    const response = await checked(await callService("/api/experiment",{
      method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({question,method}),signal
    }));
    const result = await response.json();
    if (batch!==run) return;
    const spec = result.spec, rows=[];
    for (const value of spec.values) {
      if (batch!==run) return;
      box.textContent="正在计算第 "+(rows.length+1)+" / 3 组…";
      const values={...spec.fixed,[spec.key]:value};
      const data = new FormData();
      data.set("method",spec.method);
      data.set("params",JSON.stringify(values));
      if (file) data.set("file",file);
      else data.set("sample",sample);
      const res=await checked(await callService("/api/process",{method:"POST",body:data,signal}));
      const png=await res.blob();
      if (batch!==run) return;
      const url=URL.createObjectURL(png);
      run.urls.push(url);
      rows.push({value,params:values,url,stats:JSON.parse(res.headers.get("X-Stats"))});
    }
    displayBatch(run,result,rows);
    if (!$("lab").hidden) $("bench").scrollIntoView({block:"nearest"});
  } catch(e) {
    if(batch!==run) return;
    run.urls.forEach(url=>URL.revokeObjectURL(url));
    run.urls.length=0;
    box.replaceChildren(el("p",e.name==="AbortError"?"实验超时，请重试。":errorText(e),"notice"));
  } finally {
    clearTimeout(timer);
    if(batch===run) {
      $("compareNow").disabled=false;
      $("design").removeAttribute("aria-busy");
    }
  }
}
$("quickCompare").onclick=()=>{
  $("goal").value="";
  $("bench").scrollIntoView({block:"center"});
  compare("");
};
$("design").onsubmit=e=>{e.preventDefault();compare($("goal").value.trim())};
for(const b of all("#presets button")) b.onclick=()=>{
  $("goal").value=b.textContent;
  compare(b.textContent);
};

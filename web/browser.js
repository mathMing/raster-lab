"use strict";
// GitHub Pages entry point. Route requests only within this application.
(() => {
  const schema=fetch("./library.json?v=5").then(r=>r.json());
  let worker=null, serial=0;
  const pending=new Map();
  function getWorker(){
    if (!worker) {
      worker=new Worker("./image-worker.js");
      worker.onmessage=({data:{id,png,stats,error}})=>{
        if(!pending.has(id))return;
        const {resolve,reject}=pending.get(id);
        pending.delete(id);
        if(error)reject(new Error(error));
        else resolve(new Response(png,{headers:{
          "Content-Type":"image/png",
          "X-Stats":JSON.stringify(stats).replace(/[^\x00-\x7f]/g,c=>"\\u"+c.charCodeAt(0).toString(16).padStart(4,"0"))
        }}));
      };
      worker.onerror=()=>{
        for(const p of pending.values())p.reject(new Error("图像组件加载失败，请检查网络后刷新。"));
        pending.clear();
        worker.terminate();
        worker=null;
      };
    }
    return worker;
  }
  async function processImage(data,signal){
    const sample=data.get("sample");
    const blob=data.get("file") || await (await fetch("./static/"+sample+".jpg",{signal})).blob();
    signal.throwIfAborted();
    const id=++serial;
    const w=getWorker();
    return new Promise((resolve,reject)=>{
      const cancel=()=>{pending.delete(id);reject(signal.reason)};
      signal.addEventListener("abort",cancel,{once:true});
      pending.set(id,{
        resolve(v){signal.removeEventListener("abort",cancel);resolve(v)},
        reject(e){signal.removeEventListener("abort",cancel);reject(e)}
      });
      w.postMessage({id,blob,method:data.get("method"),params:JSON.parse(data.get("params"))});
    });
  }
  function design({question,method},lib){
    const q=question.normalize("NFKC").toLowerCase().replace(/\s/g,"");
    const match=lib.tools.filter(t=>q?new RegExp(t.cues,"i").test(q):t.method===method);
    const spec=(q && match.find(t=>[2,5,8].includes(t.id)))||match[0];
    if (!spec || /天气|股票|股价|人脸识别|论文|doi/.test(q)) throw new Error("没有匹配的对照实验。试试“去除椒盐噪声”。");
    return {spec,mode:"rule",source:lib.sections.find(s=>s.title===spec.method)};
  }
  window.browserService=async(path,options={})=>{
    const lib=await schema;
    if(path==="/api/library")return Response.json(lib);
    if(path==="/api/process")return processImage(options.body,options.signal);
    const input=JSON.parse(options.body);
    return Response.json(path==="/review"?globalThis.localReview(input,lib):design(input,lib));
  };
  document.getElementById("runtime").textContent="v5 浏览器轻量版 · 图片在本机处理 · 关键词检索与规则解析";
  document.querySelector("#lab .heading p").textContent="v5 浏览器轻量版 · 图片在本机计算，不上传。";
  document.getElementById("upload").lastChild.textContent="选择图片";
})();

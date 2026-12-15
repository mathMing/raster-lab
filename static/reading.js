"use strict";
// The browser also renders older, saved single-answer records without parts.
function showReading(box, result) {
  const article=box.querySelector(".answer-text");
  const details=Array.from(box.querySelectorAll("details"));
  const {parts,sources}=result;
  const multiple=parts.length>1;
  const count=parts.filter(p=>p.status==="supported").length;
  if(multiple) {
    const meter=el("div","","parts-summary");
    meter.append(el("strong",count+" / "+parts.length+" 项有引文"));
    for(const p of parts) {
      const segment=el("span","",p.status);
      segment.setAttribute("aria-hidden","true");
      meter.append(segment);
    }
    box.querySelector(".meta").after(meter);
  }
  article.replaceChildren();
  article.classList.add("parts");
  const buttons=[];
  for(const [i,part] of parts.entries()) {
    const row=el("div","","part "+part.status);
    if(multiple) {
      const title=el("div","","part-heading");
      title.append(el("b",String(i+1).padStart(2,"0")),el("strong",part.question));
      row.append(title);
      const label=part.mode==="model"?"Qwen 选句":part.mode==="refuse"?"未找到依据":"原文摘录";
      row.append(el("small",label+(part.inherited?" · 承接上问的 "+part.inherited:"")));
    }
    row.append(el("div",part.answer,"excerpt"));
    if(part.source_ids.length) {
      const links=el("div","","citation-links");
      for(const id of part.source_ids) {
        const source=sources[id-1], target=details[id-1];
        if(!source || !target) continue;
        const jump=action("["+id+"] "+source.title+" · 定位原句",()=>{
          for(const el of buttons) el.setAttribute("aria-pressed",String(el===jump));
          for(const [j,d] of details.entries()) d.querySelector("p").textContent=sources[j].body;
          const content=target.querySelector("p");
          const selected=part.quotes.filter(q=>q.source_id===id).map(q=>q.text);
          content.replaceChildren();
          for(const s of source.body.match(/[^。！？]+[。！？]?/g)||[source.body]) {
            content.append(selected.includes(s)?el("mark",s):document.createTextNode(s));
          }
          target.open=true;
          target.querySelector("summary").focus({preventScroll:true});
          target.scrollIntoView({block:"center"});
        },"citation");
        jump.setAttribute("aria-pressed","false");
        buttons.push(jump);
        links.append(jump);
      }
      row.append(links);
    }
    article.append(row);
  }
}
function showPapers() {
  const list=el("div","","paper-list");
  for(const [title,desc,url] of [
    ["问题拆分 · ACL SRW 2025","每个子问分开检索，再合并同一章节的编号。","https://aclanthology.org/2025.acl-srw.32/"],
    ["上下文是否充分 · ICLR 2025","笔记提到算法，也可能没有记录它的默认值。遇到此类问题时单独提示缺口。","https://research.google/pubs/sufficient-context-a-new-lens-on-retrieval-augmented-generation-systems-2/"],
    ["子问依赖 · Findings of EMNLP 2026","仅当上一个子问指向单一章节，才尝试为省略主题的追问补充上下文。","https://aclanthology.org/2026.findings-emnlp.1468/"],
    ["回答覆盖 · NAACL 2025","逐问检查证据。界面的计数表示引文数量覆盖了几项，无法保证结论正确。","https://aclanthology.org/2025.naacl-long.301/"],
    ["学习反馈 · BEA 2026","预测练习依据三组图像的实测值判定，并用观察题提示下一步。","https://aclanthology.org/2026.bea-1.56/"]
  ]) {
    const a=el("a",title+" ↗");
    Object.assign(a,{href:url,target:"_blank",rel:"noreferrer"});
    list.append(a,el("p",desc));
  }
  modal("方法与论文",el("p","以下功能借鉴了论文思路，针对 14 节图像笔记做了简化。"),list);
}

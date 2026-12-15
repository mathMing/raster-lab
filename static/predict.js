"use strict";
(() => {
  // Judge only the metric shown by both engines. Never infer a winner from
  // the algorithm name or from the expected behaviour of a sample photo.
  const prompts = {
    low: ["边缘占比", "最高",
      "降低低阈值可以让更多弱响应进入候选集。只有沿候选边缘与强边缘相连的部分才会留下，孤立的弱响应仍会被舍弃。",
      "边缘像素变多，能说明轮廓更准确吗？"],
    high: ["边缘占比", "最高",
      "高阈值决定哪些位置能作为强边缘的起点。提高它时，一些弱边缘也可能因失去连接而消失。",
      "观察同一段轮廓，强边缘减少后哪些细线也消失了？"],
    gain: ["平均梯度幅值", "最大",
      "实验先计算梯度幅值并取平均，再用增益把幅值映射到画面上。增益能让弱变化更显眼，也可能让亮处饱和。",
      "图像变亮时，原先测到的梯度改变了吗？"],
    ksize: ["平均绝对误差", "最小",
      "窗口边长为 1 时只加噪。扩大窗口能让孤立噪点更难影响中位数，也可能抹掉细线。这里比较的是各像素相对干净原图的平均偏差。",
      "找到一处细节，误差最小的那组保留了它吗？"],
    noise: ["平均绝对误差", "最小",
      "窗口大小固定时，噪点越密集，局部中位数越容易受影响。整幅图的平均误差还包含原有纹理被平滑掉的影响。",
      "哪块区域最先出现残留噪点？"],
    blur: ["平均绝对变化", "最大",
      "标准差增大时，高斯权重通常分布得更宽。平坦区域可能几乎没变，明暗交界处却会发生明显变化。",
      "同样的平滑强度下，哪一处的变化更大？"],
    factor: ["保留像素比例", "最低",
      "缩小倍数同时作用于宽和高。两个方向的取样步长都加倍时，像素总数约为之前的四分之一。尺寸不能整除时会有取整差异。",
      "保留的像素更少时，哪些纹理最难辨认？"],
    smooth: ["保留像素比例", "最高",
      "预平滑改变取样前的像素值，固定的缩小倍数决定取样位置和数量。像素数量相同的两幅图仍可能有不同的混叠程度。",
      "哪些锯齿减少了？哪些原本清晰的纹理也变模糊了？"],
    strength: ["灰度标准差", "最大",
      "均衡强度调节原灰度与均衡结果的混合比例。标准差描述灰度的整体分散程度，暗部噪声也可能拉大这个数值。",
      "哪一组的阴影细节容易辨认，同时噪点又比较少？"]
  };

  const node = (tag, cls, text = "") => {
    const element = document.createElement(tag);
    element.className = cls;
    element.textContent = text;
    return element;
  };
  const button = (cls, label, click) => {
    const b = node("button", cls, label);
    b.type = "button";
    b.addEventListener("click", click);
    return b;
  };

  function download(text) {
    const link = document.createElement("a");
    link.download = "光栅实验室-预测笔记.txt";
    link.href = URL.createObjectURL(new Blob(["\ufeff", text], {type:"text/plain;charset=utf-8"}));
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 10000);
  }

  window.predictExperiment = (host, spec, rows, reveal) => {
    const key = spec.key === "sigma" ? (spec.method === "降采样" ? "smooth" : "blur") : spec.key;
    const recipe = prompts[key];
    if (!Array.isArray(recipe) || rows.length !== 3) {
      reveal();
      return;
    }
    const [metric, target, explanation, reflection] = recipe;
    const measured = rows.map(row => Number.parseFloat(row.stats[metric]));
    if (!measured.every(Number.isFinite)) {
      reveal();
      return;
    }
    const labels = rows.map(({value}) => {
      if (key === "ksize") return value + " × " + value;
      if (key === "noise" || key === "strength") return value + "%";
      if (key === "factor") return value + " 倍";
      return String(value);
    });
    const label = spec.label.replace(/\s*\(%\)$/, "");
    const extreme = (target === "最低" || target === "最小" ? Math.min : Math.max)(...measured);
    const leaders = measured.map((n,i) => n === extreme ? i : -1).filter(i => i >= 0);
    const expected = leaders.length > 1 ? "tie" : String(leaders[0]);
    const question = "改变" + label + "后，哪一组的" + metric + target + "？";
    const choices = [...labels, "有并列"];
    const fixedNames = {low:"低阈值", high:"高阈值", ksize:"窗口边长", noise:"椒盐噪声", sigma:"预平滑标准差", factor:"缩小倍数"};
    const constants = Object.entries(spec.fixed).map(([k,v]) =>
      (fixedNames[k] || k) + " " + v + (k === "noise" ? "%" : "")).join("，");
    const condition = spec.method + " · " + (constants ? "固定" + constants + "，" : "") + "只改变" + label;
    host.classList.add("predict-exercise");
    const title = node("h4", "predict-title", question);
    const top = node("div","predict-top");
    top.append(title,button("predict-skip link","直接查看",()=>answer(null)));
    const options = node("div","predict-options");
    options.setAttribute("role","group");
    options.setAttribute("aria-label", question);
    choices.forEach((text,i)=>{
      const pick = i < 3 ? String(i) : "tie";
      const b = button("predict-choice",text,()=>answer(pick));
      b.dataset.choice = pick;
      if (i < 3) b.setAttribute("aria-label",label + " " + text);
      options.append(b);
    });
    const hint = node("small","predict-hint","按画面显示的精度判断。若两组或三组同时" + target + "，请选择“有并列”。");
    host.replaceChildren(top,options,hint);

    let finished = false;
    function answer(pick) {
      if (finished) return;
      finished = true;
      const skipped = pick === null;
      const correct = pick === expected;
      const outcome = skipped ? "已跳过预测" : correct ? "预测与实测一致" : "预测与实测有差异";
      const predicted = skipped ? "未作答" : pick === "tie" ? "有并列" : label + " " + choices[Number(pick)];
      const winners = leaders.map(i=>labels[i]).join("、");
      const result = label + "为 " + winners + " 时，" + metric
        + (leaders.length > 1 ? "并列" : "") + target + "（" + rows[leaders[0]].stats[metric] + "）。";
      const feedback = node("div","predict-feedback");
      feedback.dataset.result = skipped ? "skipped" : correct ? "correct" : "incorrect";
      const headline = node("h4","predict-title",outcome);
      headline.tabIndex = -1;
      feedback.append(headline,node("p","predict-result",(skipped ? "" : "你选了“" + predicted + "”。") + result));
      const strip = node("div","predict-strip");
      const peak = Math.max(...measured);
      const log = [];
      rows.forEach((row,i)=>{
        const line = node("div","predict-value");
        if (leaders.includes(i)) line.classList.add("is-extreme");
        const rail = node("span","predict-rail");
        rail.setAttribute("aria-hidden","true");
        const fill = node("span","predict-fill");
        fill.style.width = (peak === 0 ? 0 : 100 * measured[i] / peak) + "%";
        rail.append(fill);
        line.append(node("span","",labels[i]),rail,node("b","",row.stats[metric]));
        strip.append(line);
        log.push([label+" "+labels[i],metric+" "+row.stats[metric],"输出尺寸 "+row.stats["输出尺寸"]].join(" · "));
      });
      const rounding = leaders.length > 1 && key !== "gain" && key !== "smooth"
        ? "这里按显示精度判为并列，更小的差异可能被舍入。" : "";
      const takeaway = explanation + rounding + "单项指标不能代替对画面细节的判断。";
      feedback.append(strip,node("p","predict-reason",takeaway));
      const wrap = node("div","predict-notebook");
      const noteLabel = node("label","predict-note-label","写一句观察（选填）");
      const field = node("textarea","predict-reflection");
      field.rows = 2;
      field.maxLength = 360;
      field.placeholder = reflection;
      field.autocomplete = "off";
      noteLabel.append(field);
      wrap.append(noteLabel,button("predict-export secondary","导出预测笔记",()=>{
        download(["光栅实验室 · 单变量对照",condition,question,"我的预测 · "+predicted,outcome,"",
          ...log,"",result,takeaway,"",reflection,field.value.trim() || "尚未填写"].join("\n"));
      }));
      feedback.append(wrap,node("small","predict-hint","观察只保留在当前对照中，切换图片或重新实验前可导出文字笔记。"));
      host.replaceChildren(feedback);
      reveal();
      headline.focus({preventScroll:true});
    }
  };
})();

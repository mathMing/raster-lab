/* Browser-only counterpart of the Python lexical fallback. Uses the same notes,
   topic patterns and practice prompts. No model, network or browser storage. */
(() => {
  "use strict";

  const normalize = text => text.normalize("NFKC").toLowerCase().replace(/\s+/g, "");
  const firstSentence = note => note.body.split("。")[0] + "。";
  const names = notes => notes.map(s => s.title).join("、");

  function tokens(text) {
    const words = new Set(text.match(/[a-z]+|σ/g));
    for (const phrase of text.match(/[\u4e00-\u9fff]+/g) || []) {
      for (let i = 1; i < phrase.length; ++i) words.add(phrase.slice(i - 1, i + 1));
    }
    return words;
  }

  // Calculate inverse document frequencies once per library.
  const indexes = new WeakMap();
  function indexOf(library) {
    if (indexes.has(library)) return indexes.get(library);
    const idf = new Map();
    const docs = library.sections.map(note => {
      const terms = tokens(normalize(note.title + note.body));
      for (const t of terms) idf.set(t, (idf.get(t) || 0) + 1);
      return {note, terms, patterns:library.topics?.[note.title]};
    });
    for (const [term, n] of idf) idf.set(term, Math.log((docs.length + 1) / n));
    const index = {idf, docs};
    indexes.set(library, index);
    return index;
  }

  function search(question, library, limit) {
    const {idf, docs} = indexOf(library);
    const query = normalize(question);
    const terms = Array.from(tokens(query));
    const overlap = words => terms.filter(t => words.has(t));
    const weight = words => words.reduce((sum, t) => sum + (idf.get(t) ?? 1), 0);
    const candidates = [];
    for (const doc of docs) {
      const mention = doc.patterns ? query.search(new RegExp(doc.patterns[0])) :
        query.indexOf(normalize(doc.note.title));
      const clues = doc.patterns ? query.match(new RegExp(doc.patterns[1], "g")) : null;
      const shared = overlap(doc.terms);
      if (mention < 0 && !clues && shared.length < 3) continue;
      const score = weight(shared) + (mention >= 0 ? 12 : 0) + 3 * Math.min(clues?.length || 0, 3);
      candidates.push({note:doc.note, mention, score});
    }
    // Explicit comparisons preserve the user's reading order.
    const direct = candidates.filter(c => c.mention >= 0);
    const ranked = direct.length > 1 ? direct.sort((a,b) => a.mention - b.mention) :
      candidates.sort((a,b) => b.score - a.score).slice(0,1);
    return {
      sources:ranked.slice(0,limit).map(c => c.note),
      scoreSentence:text => weight(overlap(tokens(normalize(text))))
    };
  }

  // Same scope and evidence rules as the server-side lexical mode.
  const unsupported = [
    /发明人|创始人|谁提出|提出者|发明者|哪年|哪一年|源代码|实现代码|写代码|示例代码|作者是谁|起源/,
    /默认|缺省|参数名|参数顺序|函数签名|返回值|调用格式|接口文档|cv2\.|api用法|源码/,
    /ssim|结构相似|双边滤波|双边平滑|bilateral|非局部均值|nlmeans|拉普拉斯|laplacian/,
    /傅里叶|fourier|霍夫变换|hough|prewitt|scharr|小波变换|梯度下降/
  ];
  const conditions = {
    Sobel:[/无符号|有符号|uint8|负梯度|负响应|截断|负值/, "截断负梯度"],
    Canny:[/阈值|弱边|强边|连通|断/, "与强边缘连通"],
    降采样:[/./, "低通滤波压制"],
    直方图均衡:[/彩色|彩照|颜色|色彩|偏色|色偏|变色|色度|rgb|通道/, "亮度通道"],
    边界填充:[/边界|填充|复制|镜像|延拓|反射|对称|补边|边缘像素|延伸|扩展|其他方法|替代|除了/, "复制填充"],
    形态学:[/断口|孔洞|先后|先膨胀|先腐蚀|开运算|闭运算|填洞|小孔/, "闭运算"],
    中值滤波:[/窗口|细线|细节|过大|核大小|模糊|纹理|线条/, "抹掉细线"]
  };

  function extract(question, library) {
    const result = search(question, library, 2);
    const query = normalize(question);
    const absentFormula = /公式|数学表达式|推导|常数项|归一化常数/.test(query) &&
      !/psnr|峰值信噪比|梯度幅值/.test(query);
    const sources = absentFormula ? [] : result.sources;
    const paragraphs = sources.map((note, i) => {
      const sentences = note.body.match(/[^。！？]+[。！？]?/g) || [note.body];
      const scores = sentences.map(result.scoreSentence);
      const ids = sentences.map((_, k) => k).sort((a,b) => scores[b] - scores[a]);
      // Preserve conditions that are easy to omit when selecting short excerpts.
      const guard = conditions[note.title];
      if (guard && guard[0].test(query)) {
        const selected = sentences.findIndex(text => text.includes(guard[1]));
        if (selected >= 0) ids.unshift(selected);
      }
      if (note.title==="Sobel" && /gx|gy|走向|竖直|方向敏感|水平边缘/.test(query)) {
        const direction=sentences.findIndex(text=>text.includes("竖直边缘"));
        if(direction>=0)ids.unshift(direction);
      }
      const ordered = [...new Set(ids)].slice(0,2).sort((a,b) => a - b);
      return ordered.map(k => sentences[k]).join("") + " [" + (i + 1) + "]";
    });
    return {answer:paragraphs.join("\n\n"), sources};
  }

  // Keep the turn-level rules in sync with evidence.py. Topic hints are valid
  // only when the preceding part cited exactly one section.
  const boundary = /[?？;；。！!\r\n]+|(?<!\d)\.(?=\s|$)|[，,]\s*(?=另外|还有|同时|再问|再解释|再讲|再说|以及|接着|此外|然后再|顺便|第二|第三)/;
  const follow = /它|该算法|这种方法|上述|这里|这个|那[么它]|其中|这一步|前者|后者|哪种滤波|如何选|怎样选|怎么选|无符号|有符号|uint8|浮点|导数|强度过大|负值|窗口|核尺寸|阈值|先后顺序|再[把将]|如果|为什么|有什么|会怎样|怎么算|怎么做|怎么办|适用|优缺点|注意什么/;
  const absent = /代入|算出来|具体数值|精确数值|哪位|谁(最早|发明|设计)|何时发明|出版|发表于|论文链接|版本号|时间复杂度|空间复杂度|运行时间|帧率|显存|安装命令|许可证|专利|硬件要求|天气|股票|汇率|菜谱|足球|最优参数|最佳参数|最佳阈值|最优阈值|准确率|召回率|耗时|多少毫秒/;

  function splitQuestions(text) {
    // An observation followed by a request can form one question.
    const joined = text.replace(/。(?=\s*(?:哪种|为什么要|除了|窗口|怎么办|怎么选|如何选|怎样选|有什么))/g, "，");
    const pieces = joined.split(boundary).map(item => item.trim()).filter(Boolean);
    if (pieces.length > 6) throw new Error("每次最多提 6 个问题，请分批提问。");
    return pieces.length > 1 ? pieces : [text];
  }

  function contextFor(piece, previous, library) {
    const query = normalize(piece);
    if (!previous || !follow.test(query)) return "";
    const explicit = Object.values(library.topics || {}).some(([primary]) => new RegExp(primary).test(query));
    return explicit ? "" : previous;
  }

  // Check the local numbering and exact sentence order before renumbering
  // citations for the whole turn. Repeated text needs distinct occurrences.
  function checkedQuotes(raw, corpus) {
    const paragraphs = raw.answer.split("\n\n");
    if (paragraphs.length !== raw.sources.length) return [];
    const checked = [];
    for (const [i, source] of raw.sources.entries()) {
      const suffix = " [" + (i + 1) + "]";
      if (!corpus.includes(source) || !paragraphs[i].endsWith(suffix)) return [];
      const text = paragraphs[i].slice(0, -suffix.length);
      const quoted = text.match(/[^。！？]+[。！？]?/g) || [];
      if (!quoted.length || quoted.join("") !== text) return [];
      const sentences = source.body.match(/[^。！？]+[。！？]?/g) || [];
      let position = -1;
      for (const sentence of quoted) {
        position = sentences.indexOf(sentence, position + 1);
        if (position < 0) return [];
      }
      checked.push(quoted);
    }
    return checked;
  }

  function answer(question, library) {
    const parts = [], sources = [];
    let previous = "";
    for (const piece of splitQuestions(question)) {
      const inherited = contextFor(piece, previous, library);
      const query = (inherited + " " + piece).trim();
      const normalized = normalize(query);
      const restricted = unsupported.some(pattern => pattern.test(normalized)) || absent.test(normalized);
      const raw = restricted ? null : extract(query, library);
      const checked = raw?.sources.length ? checkedQuotes(raw, library.sections) : [];
      const part = {
        question:piece, source_ids:[], quotes:[], inherited, status:"missing", mode:"refuse",
        answer:"当前笔记中没有足够依据。可以改问算法原理、适用条件或实验现象。",
        retrieval:raw ? "lexical" : "none"
      };
      previous = "";
      if (checked.length) {
        const lines = checked.map((sentences, i) => {
          const source = raw.sources[i];
          if (!sources.includes(source)) sources.push(source);
          const number = sources.indexOf(source) + 1;
          part.source_ids.push(number);
          for (const text of sentences) part.quotes.push({source_id:number, text});
          return sentences.join("") + " [" + number + "]";
        });
        Object.assign(part, {status:"supported", mode:"extract", answer:lines.join("\n\n")});
        if (checked.length === 1) previous = raw.sources[0].title;
      } else if (restricted) {
        part.answer = "当前笔记中没有足够依据。此项涉及未收录的资料，请另查原始文献或对应版本的文档。";
      } else if (raw.sources.length) {
        part.answer = "原句与引用未能对应，已停止展示此项答案。";
      }
      parts.push(part);
    }
    return {
      answer:parts.length === 1 ? parts[0].answer :
        parts.map((p,i) => (i+1) + ". " + p.question + "\n" + p.answer).join("\n\n"),
      parts, sources,
      mode:!sources.length ? "refuse" : parts.some(p => p.mode === "refuse") ? "partial" : "extract",
      retrieval:parts.some(p => p.retrieval === "lexical") ? "lexical" : "none",
      evidence:sources.map((n,i) => "[" + (i+1) + "] " + n.title + "：" + n.body).join("\n")
    };
  }

  function integer(token) {
    if (/^\d+$/.test(token)) return Number(token);
    const digits = "零一二三四五六七八九";
    const t = token.replace(/两/g,"二").replace(/〇/g,"零");
    if (t.length === 1 && digits.includes(t)) return digits.indexOf(t);
    const m = /^(?:([一二三四五六七八九])百)?零?(?:([一二三四五六七八九]?)十)?([一二三四五六七八九])?$/.exec(t);
    if (!m) throw new Error("请使用整数表示分钟数和轮数。");
    const tens = m[2] === undefined ? 0 : digits.indexOf(m[2] || "一");
    return digits.indexOf(m[1] || "零") * 100 + tens * 10 + digits.indexOf(m[3] || "零");
  }

  function budget(question) {
    const number = /([+-]?(?:\d+(?:\.\d+)?|\.\d+)|[零〇一二两三四五六七八九十百]+)/.source;
    const text = normalize(question)
      .replace(new RegExp(number + "(?:个?半小时|个?小时半)", "g"), "$1小时30分钟")
      .replace(new RegExp(number + "个小时", "g"), "$1小时")
      .replace(/半小时/g, "30分钟");
    const units = new RegExp(number + "(小时|分钟|轮次|轮|分(?!钟)|组|次)", "g");
    const values = {};
    for (const match of text.matchAll(units)) {
      const [, token, unit] = match;
      const key = unit === "小时" ? "hours" : unit[0] === "分" ? "minutes" : "blocks";
      if (key in values || /[负−点/]/.test(text[match.index - 1])) {
        throw new Error("请给出一组明确的正整数时间和轮数。");
      }
      values[key] = integer(token);
    }
    if (!Object.keys(values).length) {
      if (/小时|分钟|\d+轮/.test(text)) throw new Error("请写明时长，例如「复习 Canny，30 分钟分 3 轮」。");
      return null;
    }
    const minutes = (values.hours || 0) * 60 + (values.minutes || 0);
    const blocks = values.blocks ?? Math.min(minutes, 3);
    if (!(1 <= blocks && blocks <= minutes && minutes <= 480)) {
      throw new Error("总时长须为 1–480 分钟，轮数须为正整数且不超过总分钟数。");
    }
    return {minutes, blocks};
  }

  function schedule(sources, durations, practice) {
    const exercise = note => practice?.[note.title] || firstSentence(note);
    return durations.map((minutes, i) => {
      const note = sources[i % sources.length];
      const stage = Math.floor(i / sources.length);
      const row = (title, detail, topic = note.title) => ({minutes, title:title + " · " + topic, detail});
      if (durations.length <= sources.length) {
        const group = sources.filter((_, j) => j % durations.length === i);
        return row("重点练习", group.map(exercise).join(" "), names(group));
      }
      if (i === durations.length - 1) {
        return row("自测回顾", "合上资料，复述 " + names(sources) + " 的关键步骤和适用条件，对照引用补上容易漏掉的一点。", names(sources));
      }
      if (stage === 0) return row("梳理原理", firstSentence(note));
      if (stage % 2) return row("对照练习", exercise(note));
      return row("解释现象", "写出一个使用" + note.title + "时可能出现的异常，结合笔记解释原因和调整方法。");
    });
  }

  function plan(question, library) {
    const input = budget(question);
    const {sources} = search(question, library, library.sections.length);
    const topic = names(sources);
    const trace = [{tool:"look_up", input:{topic:question},
      output:sources.map(n => ({section:n.title, excerpt:n.body}))}];
    const result = {topic, sources, trace, schedule:[], mode:"extract", retrieval:"lexical"};
    if (!sources.length) {
      result.mode = "refuse";
      result.answer = "笔记中没有匹配的复习主题。请从知识库选择一个主题再试。";
    } else if (!input) {
      result.answer = sources.map((n,i) => firstSentence(n) + " [" + (i+1) + "]").join("\n\n");
    } else {
      const {minutes, blocks} = input;
      const durations = Array.from({length:blocks}, (_, i) =>
        Math.floor(minutes / blocks) + Number(i < minutes % blocks));
      trace.push({tool:"split_time", input, output:durations});
      result.schedule = schedule(sources, durations, library.practice);
      result.answer = topic + " · 共 " + minutes + " 分钟，分 " + blocks + " 轮。";
    }
    result.evidence = JSON.stringify(trace,null,2);
    return result;
  }

  globalThis.localReview = function ({mode, question}, library) {
    if (!["引用问答","复习计划"].includes(mode) || typeof question !== "string") {
      throw new Error("请选择模式并输入文字。");
    }
    if (!question.trim() || [...question].length > 280 || /[\ud800-\udfff]/u.test(question)) {
      throw new Error("请输入 1–280 个有效字符。");
    }
    if (!library?.sections?.length) throw new Error("未能读取实验笔记，请刷新后重试。");
    return mode === "引用问答" ? answer(question.trim(), library) : plan(question.trim(), library);
  };
})();

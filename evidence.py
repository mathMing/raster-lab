"""Turn-level question planning and citation checks for the image notebook."""
import re

from rag import normalize, TOPICS, UNSUPPORTED

LIMIT = 6
BOUNDARY = re.compile(
    r"[?？;；。！!\r\n]+|(?<!\d)\.(?=\s|$)|"
    r"[，,]\s*(?=另外|还有|同时|再问|再解释|再讲|再说|以及|接着|此外|然后再|顺便|第二|第三)"
)
FOLLOW = re.compile(
    r"它|该算法|这种方法|上述|这里|这个|那[么它]|其中|这一步|前者|后者|"
    r"哪种滤波|如何选|怎样选|怎么选|无符号|有符号|uint8|浮点|导数|强度过大|负值|窗口|核尺寸|阈值|先后顺序|"
    r"再[把将]|如果|为什么|有什么|会怎样|怎么算|怎么做|怎么办|适用|优缺点|注意什么"
)
ABSENT = re.compile(
    r"代入|算出来|具体数值|精确数值|哪位|谁(最早|发明|设计)|何时发明|出版|发表于|论文链接|版本号|时间复杂度|空间复杂度"
    r"|运行时间|帧率|显存|安装命令|许可证|专利|硬件要求|天气|股票|汇率|菜谱|足球"
    r"|最优参数|最佳参数|最佳阈值|最优阈值|准确率|召回率|耗时|多少毫秒"
)
MISSING = "当前笔记中没有足够依据。可以改问算法原理、适用条件或实验现象。"


def split_questions(text):
    original = text
    # Keep an observation and its follow-up together, e.g. “照片有黑点。选哪种滤波？”.
    text = re.sub(r"。(?=\s*(?:哪种|为什么要|除了|窗口|怎么办|怎么选|如何选|怎样选|有什么))", "，", text)
    pieces = [item.strip() for item in BOUNDARY.split(text) if item.strip()]
    if len(pieces) > LIMIT:
        raise ValueError("每次最多提 6 个问题，请分批提问。")
    return pieces if len(pieces) > 1 else [original]


def context_for(piece, previous):
    query = normalize(piece)
    if not previous or not FOLLOW.search(query):
        return ""
    if any(re.search(primary, query) for primary, _ in TOPICS.values()):
        return ""
    return previous


def checked_quotes(result, corpus):
    """Require one locally numbered paragraph per source, in-order verbatim sentences."""
    paragraphs = result["answer"].split("\n\n")
    if len(paragraphs) != len(result["sources"]):
        return []
    checked = []
    for i, (paragraph, source) in enumerate(zip(paragraphs, result["sources"]), 1):
        suffix = f" [{i}]"
        if source not in corpus or not paragraph.endswith(suffix):
            return []
        sentences = re.findall(r"[^。！？]+[。！？]?", source["body"])
        quoted = re.findall(r"[^。！？]+[。！？]?", paragraph[:-len(suffix)])
        if not quoted or "".join(quoted) != paragraph[:-len(suffix)]:
            return []
        remaining = iter(sentences)
        if any(sentence not in remaining for sentence in quoted):
            return []
        checked.append(quoted)
    return checked


def answer_parts(kb, question):
    parts, sources = [], []
    previous = ""
    for piece in split_questions(question):
        inherited = context_for(piece, previous)
        query = f"{inherited} {piece}".strip()
        restricted = UNSUPPORTED.search(normalize(query)) or ABSENT.search(normalize(query))
        raw = None if restricted else kb.answer(query)
        checked = checked_quotes(raw, kb.sections) if raw and raw["sources"] else []
        part = dict(question=piece, source_ids=[], quotes=[], inherited=inherited,
                    status="missing", mode="refuse", answer=MISSING,
                    retrieval=raw["retrieval"] if raw else "none")
        previous = ""
        if checked:
            lines = []
            for source, sentences in zip(raw["sources"], checked):
                if source not in sources:
                    sources.append(source)
                number = sources.index(source) + 1
                part["source_ids"].append(number)
                part["quotes"].extend(dict(source_id=number, text=s) for s in sentences)
                lines.append("".join(sentences) + f" [{number}]")
            part.update(status="supported", mode=raw["mode"], answer="\n\n".join(lines))
            if len(checked) == 1:
                previous = raw["sources"][0]["title"]
        elif restricted:
            part["answer"] = "当前笔记中没有足够依据。此项涉及未收录的资料，请另查原始文献或对应版本的文档。"
        elif raw and raw["sources"]:
            part["answer"] = "原句与引用未能对应，已停止展示此项答案。"
        parts.append(part)
    modes = {p["mode"] for p in parts}
    retrieval = {p["retrieval"] for p in parts}
    mode = ("refuse" if not sources else "partial" if "refuse" in modes else
            "model" if modes == {"model"} else "extract" if modes == {"extract"} else "mixed")
    return dict(answer=parts[0]["answer"] if len(parts) == 1 else "\n\n".join(
                    f"{i}. {p['question']}\n{p['answer']}" for i, p in enumerate(parts, 1)),
                parts=parts, sources=sources, mode=mode,
                retrieval="hybrid" if "hybrid" in retrieval else "lexical" if "lexical" in retrieval else "none")

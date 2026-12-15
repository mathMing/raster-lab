"""Notebook search and evidence-constrained answer generation."""
import math
import re
import unicodedata
from collections import Counter
from pathlib import Path
from threading import Lock

import course_model

DATA = Path(__file__).resolve().parent / "data"
# The first group identifies a topic directly, the second describes phenomena.
TOPICS = {
    "Canny": ("canny|双阈值|强边缘|弱边缘|非极大值抑制|滞后阈值",
              "边缘断|边缘不连|轮廓断|边缘检测|断边|边缘太多|断开的边缘|高低阈值|两个阈值"),
    "Sobel": ("sobel|水平梯度|垂直梯度|梯度幅值|负梯度|梯度分量", "梯度|求导|竖直边缘|负响应"),
    "中值滤波": ("中值|中位数|median|椒盐|脉冲噪声", "黑白点|黑白噪点|黑白亮点|孤立|雪花点|盐和胡椒|小白点|细线消失|抹掉细线"),
    "高斯平滑": ("高斯|gaussian|sigma|标准差|σ", "平滑|模糊|中心权重|中心像素权重|权重更大"),
    "降采样": ("降采样|下采样|缩小|缩图|混叠|摩尔纹|莫尔纹|低通|隔点取样",
             "缩放|锯齿|波纹|条纹|缩略图|采样频率"),
    "直方图均衡": ("直方图|clahe|均衡化|均衡|累积分布", "对比度低|低对比度|提升对比度|提高对比度|增强对比度|灰蒙蒙|发灰|灰度集中|偏色|色偏"),
    "均值滤波": ("均值滤波|算术平均|平均滤波|盒式滤波|均值平滑|boxfilter", "相同权重|权重相同|等权|均值和"),
    "锐化": ("锐化|usm|高频增强", "光晕|白边|更锐利|增强细节"),
    # A binary image or mask is often the input to a morphological operation.
    "二值化": ("二值(?!图|掩|蒙|区域|前景|结果)|otsu|大津|自适应阈值|全局阈值|阈值分割|类间方差",
             "二值图|二值掩|黑白两色|文字分割|前景和背景|光照不均"),
    "形态学": ("形态学|腐蚀|膨胀|开运算|闭运算|结构元素|断口|填洞|孔洞|小孔", "黑洞|小洞|补洞|断线|断笔|空洞|粘连"),
    "PSNR": ("psnr|峰值信噪比|均方误差|mse", "分贝|图像质量|去噪效果|信噪比"),
    "实验控制": ("实验控制|随机种子|控制变量|对照实验|复现|公平比较", "公平|可比性|实验条件|固定变量|对比实验|实验参数"),
    "边界填充": ("边界填充|零填充|镜像填充|复制填充|补零|边界处理|边缘填充|边界扩展|镜像补|反射填充|边界延拓|复制边界",
               "黑框|黑边|越界|边界条件|图像边界|补边|镜像|边界像素"),
    "插值": ("最近邻|最邻近|双线性|双三次|插值|放大图像|图像放大|离散标签|像素分类结果|类别编号", "标签图|放大|像素块|马赛克"),
}


# An algorithm name can be present in the notes without its implementation
# details. Keep this gate separate from subject ranking.
UNSUPPORTED = re.compile(
    r"发明人|创始人|谁提出|提出者|发明者|哪年|哪一年|源代码|实现代码|写代码|示例代码|作者是谁|起源"
    r"|默认|缺省|参数名|参数顺序|函数签名|返回值|调用格式|接口文档|cv2\.|api用法|源码"
    r"|ssim|结构相似|双边滤波|双边平滑|bilateral|非局部均值|nlmeans|拉普拉斯|laplacian"
    r"|傅里叶|fourier|霍夫变换|hough|prewitt|scharr|小波变换|梯度下降"
)
FORMULA = re.compile(r"公式|数学表达式|推导|常数项|归一化常数")

# Map the intent to the sentence containing the necessary condition. Other
# sentences remain ranked by the model and lexical overlap.
CONDITIONS = {
    "Sobel": ("无符号|有符号|uint8|负梯度|负响应|截断|负值", "截断负梯度"),
    "Canny": ("阈值|弱边|强边|连通|断", "与强边缘连通"),
    "降采样": (".", "低通滤波压制"),
    "直方图均衡": ("彩色|彩照|颜色|色彩|偏色|色偏|变色|色度|rgb|通道", "亮度通道"),
    "边界填充": ("边界|填充|复制|镜像|延拓|反射|对称|补边|边缘像素|延伸|扩展|其他方法|替代|除了", "复制填充"),
    "形态学": ("断口|孔洞|先后|先膨胀|先腐蚀|开运算|闭运算|填洞|小孔", "闭运算"),
    "中值滤波": ("窗口|细线|细节|过大|核大小|模糊|纹理|线条", "抹掉细线"),
}


def normalize(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text).casefold())


def tokens(text):
    """Chinese character bigrams and whole English terms need no tokenizer files."""
    terms = set(re.findall(r"[a-z]+|σ", text))
    for phrase in re.findall(r"[\u4e00-\u9fff]+", text):
        terms.update(phrase[i:i+2] for i in range(len(phrase)-1))
    return terms


def unit(vector):
    norm = math.sqrt(sum(x*x for x in vector))
    if not norm or not math.isfinite(norm):
        raise ValueError("向量无效")
    return [x/norm for x in vector]


def dot(left, right):
    return sum(a*b for a, b in zip(left, right, strict=True))


class KnowledgeBase:
    def __init__(self, corpus=DATA):
        self.sections = []
        for path in sorted(Path(corpus).glob("*.txt")):
            for part in re.split(r"\n\s*\n", path.read_text(encoding="utf-8-sig").strip()):
                title, _, body = part.partition("\n")
                if not body.strip() or any(s["title"] == title for s in self.sections):
                    raise ValueError("笔记章节缺少正文或标题重复")
                self.sections.append({"title": title, "body": body.strip()})
        if not self.sections:
            raise ValueError("知识库为空")
        self.terms = [tokens(normalize(s["title"] + " " + s["body"])) for s in self.sections]
        freq = Counter(term for group in self.terms for term in group)
        self.idf = {term: math.log((len(self.sections)+1) / count) for term, count in freq.items()}
        self._vectors = None
        self._index_lock = Lock()

    def _semantic_scores(self, query):
        with self._index_lock:
            if self._vectors is None:
                texts = [s["title"] + "：" + s["body"] for s in self.sections]
                vectors = [unit(v) for v in course_model.embed(texts)]
                if len(vectors) != len(texts):
                    raise ValueError("笔记向量数量不符")
                self._vectors = vectors
        vector = unit(course_model.embed(["为这个句子生成表示以用于检索相关文章：" + query])[0])
        return [dot(vector, v) for v in self._vectors]

    def search(self, question, limit=2):
        """Use domain cues to gate retrieval, then rank by content and cosine score."""
        query = normalize(question)
        terms = tokens(query)
        candidates = []
        for i, section in enumerate(self.sections):
            title = section["title"]
            primary, related = TOPICS.get(title, (re.escape(normalize(title)), r"(?!)"))
            mentions = list(re.finditer(primary, query))
            clues = list(re.finditer(related, query))
            overlap = self.terms[i] & terms
            # A semantic nearest neighbour exists even for unrelated questions.
            # Require a subject cue or unusually specific overlap before accepting it.
            if not mentions and not clues and len(overlap) < 3:
                continue
            score = sum(self.idf[t] for t in overlap)
            score += 12 * bool(mentions) + min(3, len(clues)) * 3
            position = (mentions or clues)[0].start() if mentions or clues else len(query)
            candidates.append((i, score, bool(mentions), position))
        if not candidates:
            return [], "lexical"
        retrieval = "lexical"
        try:
            semantic = self._semantic_scores(question)
            retrieval = "hybrid"
        except (AttributeError, RuntimeError, ValueError, TypeError, IndexError, OSError, ImportError):
            semantic = [0.0] * len(self.sections)
        direct = [c for c in candidates if c[2]]
        if len(direct) > 1:
            # Keep explicit comparisons in reading order.
            ranked = sorted(direct, key=lambda c: c[3])
        else:
            ranked = sorted(candidates, key=lambda c: c[1] + 8*semantic[c[0]], reverse=True)
            ranked = ranked[:1]
        return [self.sections[i] for i, *_ in ranked[:limit]], retrieval

    def answer(self, question):
        sources, retrieval = self.search(question)
        query = normalize(question)
        if UNSUPPORTED.search(query) or (FORMULA.search(query) and
                not re.search(r"psnr|峰值信噪比|梯度幅值", query)):
            sources = []
        if not sources:
            return {"answer": "当前笔记中没有足够依据。可以改问图像滤波、边缘检测、采样或实验评价。",
                    "sources": [], "mode": "refuse", "retrieval": retrieval}

        sentences = []
        for source_id, section in enumerate(sources, 1):
            for sentence in re.findall(r"[^。！？]+[。！？]?", section["body"]):
                sentences.append((source_id, sentence))
        selected = self._select_sentences(question, sentences)
        mode = "model" if selected else "extract"
        query_terms = tokens(normalize(question))
        paragraphs = []
        for source_id, section in enumerate(sources, 1):
            ids = [i for i, (n, _) in enumerate(sentences, 1) if n == source_id]
            scores = {}
            for i in ids:
                overlap = query_terms & tokens(normalize(sentences[i-1][1]))
                scores[i] = sum(self.idf.get(t, 1.0) for t in overlap)
            relevant = max(ids, key=scores.get)
            chosen = [i for i in selected if i in ids]
            # A model may omit a subject when two methods are compared.
            if not chosen or scores[relevant] >= 2:
                chosen.insert(0, relevant)
            chosen = list(dict.fromkeys(chosen))
            if len(chosen) == 1 and len(ids) > 1:
                chosen.append(max((i for i in ids if i != chosen[0]), key=scores.get))
            condition = CONDITIONS.get(section["title"])
            if condition and re.search(condition[0], query):
                for i in ids:
                    if condition[1] in sentences[i-1][1]:
                        chosen.insert(0, i)
                        break
            # A compound question can ask about both orientation and storage.
            if section["title"] == "Sobel" and re.search("gx|gy|走向|竖直|方向敏感|水平边缘", query):
                chosen[:0] = [i for i in ids if "竖直边缘" in sentences[i-1][1]]
            ordered = sorted(list(dict.fromkeys(chosen))[:2])
            text = "".join(sentences[i-1][1] for i in ordered)
            paragraphs.append(f"{text} [{source_id}]")
        return {"answer": "\n\n".join(paragraphs), "sources": sources,
                "mode": mode, "retrieval": retrieval}

    @staticmethod
    def _select_sentences(question, sentences):
        """Let the LLM select sentence IDs, never directly generate quoted facts."""
        prompt = "\n".join(f"[{i}] {text}" for i, (_, text) in enumerate(sentences, 1))
        instruction = (
            "你是图像处理助教。阅读编号资料并选出最直接回答问题的原句编号，按相关性从高到低排列。"
            "比较两种算法时每种至少选一句。只写编号，用半角逗号分隔，不写其他内容。"
            "示例：资料 [1] 原图尺寸为 512。 [2] 均值会扩散噪声。问题：均值会怎样？输出：2"
        )
        try:
            output = course_model.chat(f"资料：\n{prompt}\n问题：{question}\n输出：", instruction, limit=24)
        except (RuntimeError, ValueError, OSError, ImportError):
            return []
        if not isinstance(output, str) or not re.fullmatch(r"[\s\d,\[\]，、]+", output):
            return []
        ids = [int(n) for n in re.findall(r"\d+", output)]
        if not 1 <= len(ids) <= 4 or any(i < 1 or i > len(sentences) for i in ids):
            return []
        return ids

"""Plan a study session with checked inputs and a trace of the two allowed tools."""
import json
import re
import unicodedata

import course_model

NUMBER = r"(?:[+-]?(?:\d+(?:\.\d+)?|\.\d+)|[零〇一二两三四五六七八九十百]+)"
UNITS = re.compile(rf"({NUMBER})(小时|分钟|轮次|轮|分(?!钟)|组|次)")
PRACTICE = {
    "Canny": "固定高阈值，逐步下调低阈值，记录哪些断开的轮廓变连续，哪些背景噪声开始出现。",
    "Sobel": "分别画一条水平线和竖直线，预测 Gx 与 Gy 哪个方向的响应更强。",
    "中值滤波": "在同一幅椒盐噪声图上比较 3×3 和 5×5 窗口，标出被抹掉的细线。",
    "高斯平滑": "保持核大小不变，增大 σ，对比平坦区域的噪点和边缘的清晰度。",
    "降采样": "找一幅条纹图，比较直接缩小与先低通再缩小的波纹差别。",
    "直方图均衡": "选取一张低对比度图像，观察均衡前后暗部细节和噪声。",
    "均值滤波": "给单个白点周围填零，手算 3×3 均值滤波后中心像素的值。",
    "锐化": "增大锐化系数，找出轮廓两侧出现光晕的位置。",
    "二值化": "在有阴影的纸面照片上比较全局阈值和局部阈值，检查笔画断裂。",
    "形态学": "画一个带小孔的白色方块，推演开运算与闭运算的不同结果。",
    "PSNR": "用同一张图片作参考，计算均方误差变为原来两倍后 PSNR 的变化。",
    "实验控制": "设计一组只改变一个参数的对照，写下其余固定条件和随机种子。",
    "边界填充": "对比零填充和镜像填充，观察亮色图像边缘是否有额外黑框。",
    "插值": "把同一标签图分别用最近邻和双线性插值放大，检查是否出现新的灰度值。",
}


def split_time(total, blocks):
    if type(total) is not int or type(blocks) is not int or not 1 <= blocks <= total <= 480:
        raise ValueError("总时长须为 1–480 分钟，轮数须为正整数且不超过总分钟数。")
    base, extra = divmod(total, blocks)
    return [base + (i < extra) for i in range(blocks)]


def _number(token):
    if token.isdecimal():
        return int(token)
    digits = "零一二三四五六七八九"
    normalized = token.replace("两", "二").replace("〇", "零")
    if normalized in digits and len(normalized) == 1:
        return digits.index(normalized)
    match = re.fullmatch(r"(?:([一二三四五六七八九])百)?零?(?:([一二三四五六七八九]?)十)?([一二三四五六七八九])?", normalized)
    if not match or not any(v is not None for v in match.groups()):
        raise ValueError("请使用整数表示分钟数和轮数。")
    hundreds, tens, ones = match.groups()
    return (digits.index(hundreds or "零") * 100
            + (digits.index(tens or "一") * 10 if tens is not None else 0)
            + digits.index(ones or "零"))


def _budget(question):
    text = re.sub(r"\s+", "", unicodedata.normalize("NFKC", question))
    text = re.sub(rf"({NUMBER})(?:个?半小时|个?小时半)", r"\g<1>小时30分钟", text)
    text = re.sub(rf"({NUMBER})个小时", r"\g<1>小时", text)
    text = text.replace("半小时", "30分钟")
    values = {}
    for match in UNITS.finditer(text):
        token, unit = match.groups()
        key = "hours" if unit == "小时" else "minutes" if unit.startswith("分") else "blocks"
        if key in values or text[max(0, match.start()-1):match.start()] in ("负", "−", "点", "/"):
            raise ValueError("请给出一组明确的正整数时间和轮数。")
        values[key] = _number(token)
    if not values:
        if re.search(r"小时|分钟|\d+轮", text):
            raise ValueError("请写明时长，例如「复习 Canny，30 分钟分 3 轮」。")
        return None, None
    total = values.get("hours", 0) * 60 + values.get("minutes", 0)
    blocks = values.get("blocks", min(total, 3))
    split_time(total, blocks)
    return total, blocks


def _extract_plan(question, total, blocks):
    """Only allow the LLM to fill parameters that agree with the written budget."""
    system = (
        "提取复习主题 topic、总分钟数 minutes、轮数 blocks。输出一个 JSON 对象，不解释。"
        "如果没有时间，两个数字均为 null；有时间未写轮数时默认 3 轮，最多每分钟一轮。"
        '例：复习 Canny，半小时三轮 → {"topic":"Canny","minutes":30,"blocks":3}。'
        '例：复习 Sobel 和锐化 → {"topic":"Sobel 和锐化","minutes":null,"blocks":null}。'
    )
    try:
        output = course_model.chat(question, system, limit=100)
        plan = json.loads(output)
        topic = plan["topic"]
        if not isinstance(topic, str) or not topic.strip():
            return None
        for key, expected in (("minutes", total), ("blocks", blocks)):
            if type(plan[key]) is not type(expected) or plan[key] != expected:
                return None
        return {"topic": topic.strip(), "minutes": plan["minutes"], "blocks": plan["blocks"]}
    except (RuntimeError, ValueError, OSError, ImportError, KeyError, TypeError):
        return None


def _schedule(sources, minutes):
    result = []
    for index, duration in enumerate(minutes):
        source = sources[index % len(sources)]
        topic = source["title"]
        lesson = source["body"].split("。")[0] + "。"
        stage = index // len(sources)
        if len(minutes) <= len(sources):
            group = sources[index::len(minutes)]
            topic = "、".join(s["title"] for s in group)
            title = "重点练习"
            detail = " ".join(PRACTICE.get(s["title"], s["body"].split("。")[0] + "。") for s in group)
        elif index == len(minutes) - 1:
            topic = "、".join(s["title"] for s in sources)
            title, detail = "自测回顾", f"合上资料，复述 {topic} 的关键步骤和适用条件，对照引用补上容易漏掉的一点。"
        elif stage == 0:
            title, detail = "梳理原理", lesson
        elif stage % 2 == 1:
            title, detail = "对照练习", PRACTICE.get(topic, lesson)
        else:
            title, detail = "解释现象", f"写出一个使用{topic}时可能出现的异常，结合笔记解释原因和调整方法。"
        result.append({"minutes": duration, "title": f"{title} · {topic}", "detail": detail})
    return result


def look_up(kb, topic):
    return kb.search(topic, limit=len(kb.sections))


def agent(question, kb):
    total, blocks = _budget(question)
    sources, retrieval = look_up(kb, question)
    topic = "、".join(s["title"] for s in sources)
    extracted = _extract_plan(question, total, blocks) if sources else None
    # Validate extracted topic against the knowledge base so a generated topic
    # cannot replace one of the student's requested subjects.
    if extracted:
        selected, method = look_up(kb, extracted["topic"])
        if selected == sources:
            sources, retrieval = selected, method
            total, blocks = extracted["minutes"], extracted["blocks"]
        else:
            extracted = None
    trace = [{"tool": "look_up", "input": {"topic": extracted["topic"] if extracted else question},
              "output": [{"section": s["title"], "excerpt": s["body"]} for s in sources]}]
    result = {"topic": topic, "sources": sources, "schedule": [], "trace": trace,
              "mode": "model" if extracted else "extract", "retrieval": retrieval}
    if not sources:
        return {**result, "mode": "refuse", "answer": "笔记中没有匹配的复习主题。请从知识库选择一个主题再试。"}
    if total is None:
        result["answer"] = "\n\n".join(f"{s['body'].split('。')[0]}。 [{i}]" for i, s in enumerate(sources, 1))
        return result
    durations = split_time(total, blocks)
    trace.append({"tool": "split_time", "input": {"minutes": total, "blocks": blocks}, "output": durations})
    result["schedule"] = _schedule(sources, durations)
    result["answer"] = f"{topic} · 共 {total} 分钟，分 {blocks} 轮。"
    return result

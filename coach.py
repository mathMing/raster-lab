"""Ground an experimental question in a small, audited menu of OpenCV tools."""
import json
import re

import course_model
from rag import normalize

TOOLS = json.loads((course_model.ROOT / "experiments.json").read_text(encoding="utf-8"))


def plan_experiment(question, method, kb):
    if not isinstance(question, str) or len(question) > 180 or any(
            0xd800 <= ord(c) <= 0xdfff for c in question):
        raise ValueError("请用 180 字以内描述实验目标。")
    query = normalize(question)
    if query:
        results, retrieval = kb.search(question)
        found = {s["title"] for s in results}
        candidates = [t for t in TOOLS if re.search(t["cues"], query)]
        # Some observations match both a topic and a specific tool. Prefer
        # the named variable when an algorithm and its parameter are both present.
        if candidates:
            specific = [t for t in candidates if t["id"] in (2, 5, 8)]
            if specific:
                candidates = specific
            else:
                candidates = [t for t in candidates if t["method"] in found] or candidates
        else:
            candidates = [t for t in TOOLS if t["method"] in found]
        if not candidates or re.search("日期|发明|作者|哪年|天气|股票|股价|人脸识别|论文|doi", query):
            raise ValueError("没有匹配的对照实验。试试“去除椒盐噪声”或“观察预平滑对混叠的影响”。")
    else:
        candidates = [t for t in TOOLS if t["method"] == method]
        retrieval = "menu"
        if not candidates:
            raise ValueError("请选择实验方法。")

    selected, mode = candidates[0], "rule"
    if query:
        # Offer related controls to the model. The selected tool still needs
        # to agree with the explicit experimental variable from the question.
        related = {t["method"] for t in candidates}
        menu = "\n".join(f"{t['id']} {t['method']} 改变{t['label']}"
                          for t in TOOLS if t["method"] in related)
        try:
            answer = course_model.chat(f"菜单：\n{menu}\n问题：{question}\n编号：",
                                       "选择一项对照实验。只输出对应菜单编号，不解释。", limit=6)
            match = next((t for t in candidates if str(t["id"]) == answer.strip()), None)
            if match:
                selected, mode = match, "model"
        except (RuntimeError, ValueError, OSError, ImportError, AttributeError):
            pass
    note = next(s for s in kb.sections if s["title"] == selected["method"])
    return {"spec": selected, "source": note, "mode": mode, "retrieval": retrieval}

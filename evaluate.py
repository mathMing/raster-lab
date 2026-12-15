"""Re-run the fixed development cases. No user interaction data is captured."""
import json
import time
from pathlib import Path
from collections import Counter

from course_model import ROOT, available

PLANS = [
    ("复习 Canny，30 分钟分 3 轮。", [10, 10, 10]),
    ("复习降采样，23 分钟分 4 轮。", [6, 6, 6, 5]),
    ("半小时复习中值滤波和高斯，分四轮", [8, 8, 7, 7]),
    ("Sobel 一小时十五分钟五轮", [15] * 5),
    ("复习直方图均衡", []),
]
INVALID = ["", "5 分钟分 6 轮", "复习 Canny 用 481 分钟", "Sobel 10 分钟 0 轮"]


def evaluate(review):
    cases = json.loads((ROOT / "eval_cases.json").read_text(encoding="utf-8"))
    rows = []
    counts = Counter()
    for case in cases:
        start = time.perf_counter()
        result = review("引用问答", case["question"])
        sources = [s["title"] for s in result["sources"]]
        if case["section"] is None:
            valid = result["mode"] == "refuse" and not sources
            counts["refused"] += valid
        else:
            found = case["section"] in sources
            counts["retrieved"] += found
            valid = found and all(term in result["answer"] for term in case["terms"])
            counts["terms_and_title"] += valid
        counts[result["mode"]] += 1
        counts[result["retrieval"]] += 1
        rows.append({**case, "pass": valid, "seconds": round(time.perf_counter() - start, 3),
                     "answer": result["answer"], "sources": sources, "mode": result["mode"]})
    for question, expected in PLANS:
        result = review("复习计划", question)
        actual = [s["minutes"] for s in result["schedule"]]
        valid = actual == expected and bool(result["sources"])
        counts["plans"] += valid
        counts["model_plans"] += result["mode"] == "model"
        rows.append({"question": question, "pass": valid, "expected": expected,
                     "actual": actual, "mode": result["mode"]})
    for invalid in INVALID:
        try:
            review("复习计划", invalid)
            valid = False
        except ValueError:
            valid = True
        counts["rejected"] += valid
        rows.append({"question": invalid, "pass": valid, "expected": "拒绝无效输入"})
    data = {"summary": dict(counts), "qwen": available("qwen"), "bge": available("bge"), "results": rows}
    target = Path("project_results.json")
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(data["summary"], ensure_ascii=False))
    for row in rows:
        if not row["pass"]:
            print(row)

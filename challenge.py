"""Fixed black-box challenge suite. Full answer correctness still needs human review."""

import argparse
import hashlib
import json
import os
import time
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def assess(case, result):
    expected = case["sources"]
    actual = [s["title"] for s in result.get("sources", [])]
    answer = result.get("answer", "")
    minutes = [s["minutes"] for s in result.get("schedule", [])]
    missing = [term for term in case["terms"] if term.casefold() not in answer.casefold()]
    if expected:
        checks = {
            "ordered_sources": actual[:len(expected)] == expected,
            "all_terms": not missing,
            "answered": bool(answer.strip()) and result.get("mode") not in ("refuse", "error"),
        }
    else:
        checks = {"refusal": result.get("mode") == "refuse" and not actual}
    if "schedule" in case:
        checks["exact_minutes"] = minutes == case["schedule"]
    return {
        "passed": all(checks.values()), "checks": checks, "missing_terms": missing,
        "actual_sources": actual, "minutes": minutes, "answer": answer,
        "mode": result.get("mode"), "retrieval": result.get("retrieval"),
    }


def summary(rows):
    metrics = {"passed": sum(r["passed"] for r in rows), "count": len(rows)}
    names = sorted({key for row in rows for key in row["checks"]})
    for name in names:
        values = [row["checks"][name] for row in rows if name in row["checks"]]
        metrics[name] = {"passed": sum(values), "count": len(values)}
    return metrics


def main():
    parser = argparse.ArgumentParser(description="独立题集黑盒测试")
    parser.add_argument("--mode", choices=("offline", "model"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source = ROOT / "challenges.json"
    if args.output.resolve() == source or args.output.suffix.lower() != ".json":
        parser.error("请指定独立的 JSON 结果文件。")
    if args.mode == "offline":
        for key in ("BGE_PATH", "QWEN_PATH"):
            os.environ[key] = str(ROOT / ".disabled-for-evaluation")

    # Model paths are resolved when importing the app.
    from app import review
    from course_model import available
    if args.mode == "model" and not all(available(key) for key in ("bge", "qwen")):
        parser.error("模型评测要求提供 BGE_PATH 和 QWEN_PATH 或标准 models 目录。")

    raw = source.read_bytes()
    rows = []
    for case in json.loads(raw):
        mode = "复习计划" if "schedule" in case else "引用问答"
        start = time.perf_counter()
        try:
            result = review(mode, case["question"])
        except ValueError as exc:
            result = {"mode": "error", "answer": str(exc)}
        rows.append({**case, **assess(case, result), "seconds": round(time.perf_counter() - start, 3)})
    categories = dict.fromkeys(case["category"] for case in rows)
    scores = {
        label: summary([row for row in rows if row["category"] == label])
        for label in categories
    }
    report = {
        "requested_mode": args.mode,
        "challenge_sha256": hashlib.sha256(raw).hexdigest(),
        "rubric": "有据题按题设顺序匹配前 N 个来源，并要求作答且包含全部关键词（忽略大小写）。"
                  "规划另核对各轮分钟。无据题要求明确拒答且来源为空。关键词核验不等同于语义正确。",
        "actual_modes": dict(Counter(row["mode"] for row in rows)),
        "models_available_at_end": {key: available(key) for key in ("bge", "qwen")},
        "overall": summary(rows), "by_category": scores, "cases": rows,
    }
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("actual_modes", "overall", "by_category")}, ensure_ascii=False))


if __name__ == "__main__":
    main()

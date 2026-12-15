"""Fixed capability probe for compound questions. No LLM is used as judge.

Run from the directory containing study_cases.json. --root selects which
application to test; it does not change the frozen case set.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
from time import perf_counter
import unicodedata


SUITE = Path(__file__).resolve().with_name("study_cases.json")
REF = re.compile(r"\[(\d+)\]")


def normalized(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text).casefold())


def evidence_rows(answer, sources, parts):
    """Attach only the cited span to each source, never the entire answer."""
    rows = []
    # v4 exposes trailing citations per paragraph. v5 can attach a source
    # index to a structured part without rendering the brackets inside it.
    for part in (parts or [{"answer": answer}]):
        if part.get("status") == "missing":
            continue
        text = part.get("answer", "")
        spans = []
        pos = 0
        for number in REF.finditer(text):
            spans.append((int(number.group(1)), text[pos:number.start()]))
            pos = number.end()
        if not spans and len(part.get("source_ids", [])) == 1:
            spans = [(part["source_ids"][0], text)]
        for label, fragment in spans:
            if type(label) is int and 1 <= label <= len(sources):
                s = sources[label - 1]
                rows.append((s["title"], normalized(fragment), normalized(s["body"]), label))
    return rows


def assess(case, result):
    aspects = case["aspects"]
    sources = result.get("sources") or []
    parts = result.get("parts") or []
    answer = result.get("answer", "")
    rows = evidence_rows(answer, sources, parts)
    total_refusal = (all(a["source"] is None for a in aspects)
                     and result.get("mode") == "refuse" and bool(answer.strip())
                     and not sources and not REF.search(answer))
    checks = []
    for expected in aspects:
        if expected["source"] is not None:
            # Multiple questions on one topic can legitimately share one citation.
            terms = [normalized(t) for t in expected["terms"]]
            matching = [index for title, span, body, index in rows
                        if expected["source"] == title
                        and all(t in span and t in body for t in terms)]
            checks.append({**expected, "passed": bool(matching), "citation_ids": matching})
        else:
            # Refusing the entire mixed query must not earn selective refusal credit.
            anchor = normalized(expected["anchor"])
            blocked = [i for i, part in enumerate(parts, 1)
                       if part.get("status") == "missing"
                       and anchor in normalized(part.get("question", ""))
                       and part.get("answer", "").strip()
                       and not part.get("source_ids") and not REF.search(part["answer"])]
            checks.append({**expected, "passed": bool(blocked or total_refusal),
                           "missing_part_ids": blocked, "all_missing_refusal": total_refusal})
    return checks


def tally(values):
    return {"passed": sum(values), "count": len(values)}


def summarize(records):
    checks = [a for row in records for a in row["checks"]]
    return {"questions": tally([row["passed"] for row in records]),
            "evidence": tally([a["passed"] for a in checks if a["source"] is not None]),
            "abstention": tally([a["passed"] for a in checks if a["source"] is None])}


def main():
    parser = argparse.ArgumentParser(description="复合问题证据覆盖与局部拒答评测")
    parser.add_argument("--root", type=Path, default=SUITE.parent)
    parser.add_argument("--mode", choices=("model", "offline"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    if not (root / "app.py").is_file():
        parser.error("--root 须包含 app.py")
    if args.output.suffix.lower() != ".json" or args.output.resolve() == SUITE:
        parser.error("请提供独立的 .json 输出文件")
    if args.output.exists():
        parser.error("为保留旧结果，请使用新的输出文件名")
    if args.mode == "offline":
        for name in ("BGE_PATH", "QWEN_PATH"):
            os.environ[name] = str(root / ".disabled-for-study")
    os.environ["HF_HUB_OFFLINE"] = "1"
    sys.path.insert(0, str(root))
    from app import review
    from course_model import available
    if args.mode == "model" and not all(available(k) for k in ("qwen", "bge")):
        parser.error("模型模式需要本地 Qwen 和 BGE 权重")
    # Normalize newlines for comparing Windows and Linux checkouts.
    raw = SUITE.read_text(encoding="utf-8")
    notes = (root / "data/image_notes.txt").read_text(encoding="utf-8")
    cases = json.loads(raw)
    if len({c["id"] for c in cases}) != len(cases):
        parser.error("题号重复")
    records = []
    for case in cases:
        start = perf_counter()
        try:
            result = review("引用问答", case["question"])
        except (ValueError, RuntimeError) as exc:
            result = {"mode": "error", "answer": str(exc), "sources": []}
        elapsed = round(perf_counter() - start, 3)
        checks = assess(case, result)
        records.append({"id": case["id"], "category": case["category"],
                        "question": case["question"], "passed": all(c["passed"] for c in checks),
                        "checks": checks, "seconds": elapsed, "response": result})
    scores = {key: summarize([r for r in records if r["category"] == key])
              for key in dict.fromkeys(row["category"] for row in records)}
    report = {
        "requested_mode": args.mode,
        "suite_sha256": sha256(raw.encode()).hexdigest(),
        "notes_sha256": sha256(notes.encode()).hexdigest(),
        "rubric": "有据子问要求预期章节的同一引用片段与原文均含全部标记。混合题中，无据子问需保留原问锚点、结构化标明缺少依据、给出非空提示且无引用。全无据题可整体拒答。所有子问同时通过才计整题通过。此规则检查证据和界面行为，不能判定完整语义或学习效果。",
        "modes": dict(Counter(r["response"].get("mode", "unknown") for r in records)),
        "models_available_at_end": {k: available(k) for k in ("bge", "qwen")},
        "overall": summarize(records), "by_category": scores, "cases": records,
    }
    with args.output.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(json.dumps({k: report[k] for k in ("overall", "by_category", "modes")},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()

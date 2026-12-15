"""光栅实验室 · HTTP service and reproducible evaluation."""
import argparse
import json
import os
from threading import BoundedSemaphore
from time import perf_counter

import cv2
from flask import Flask, request, jsonify, Response
from werkzeug.exceptions import HTTPException
from waitress import serve

import agent
import coach
import course_model
import lab
from evidence import answer_parts
from rag import KnowledgeBase

cv2.setNumThreads(1)
app = Flask(__name__)
app.json.ensure_ascii = False
app.json.sort_keys = False
app.config.update(MAX_CONTENT_LENGTH=lab.MAX_BYTES + 65536, MAX_FORM_PARTS=6,
                  MAX_FORM_MEMORY_SIZE=128 * 1024)
knowledge = KnowledgeBase()
image_slots = BoundedSemaphore(2)
review_slots = BoundedSemaphore(2)
SAMPLES = ("kyoto", "lake", "bridge", "cat")


@app.after_request
def headers(response):
    response.headers.update({
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "X-Frame-Options": "DENY",
        "Content-Security-Policy": "default-src 'self'; img-src 'self' blob: data:; "
                                   "style-src 'self' 'unsafe-inline'; object-src 'none'; "
                                   "frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        "Cache-Control": "no-store" if request.method != "GET" else "no-cache"
    })
    return response


@app.errorhandler(HTTPException)
def http_error(error):
    message = {400: "请求格式有误。", 404: "没有找到这个地址。", 405: "请求方式有误。",
               413: "文件过大，图片上限为 8 MB。", 415: "请检查请求格式。"}
    return jsonify(error=message.get(error.code, "请求失败。")), error.code


@app.errorhandler(500)
def server_error(_error):
    return jsonify(error="服务暂时不可用，请稍后重试。"), 500


@app.get("/")
def home():
    return app.send_static_file("index.html")


@app.get("/health")
def health():
    return jsonify(status="ok", sections=len(knowledge.sections),
                   qwen=course_model.available("qwen"), bge=course_model.available("bge"))


@app.get("/api/library")
def library():
    return jsonify(methods=lab.METHODS, sections=knowledge.sections)


def review(mode, question):
    if mode not in ("引用问答", "复习计划") or not isinstance(question, str):
        raise ValueError("请选择模式并输入文字。")
    if not question.strip() or len(question) > 280 or any(0xd800 <= ord(c) <= 0xdfff for c in question):
        raise ValueError("请输入 1–280 个有效字符。")
    question = question.strip()
    if mode == "引用问答":
        result = answer_parts(knowledge, question)
        evidence = "\n".join(f"[{i}] {s['title']}：{s['body']}"
                             for i, s in enumerate(result["sources"], 1))
    else:
        result = agent.agent(question, knowledge)
        evidence = json.dumps(result["trace"], ensure_ascii=False, indent=2)
    return {**result, "evidence": evidence}


def interact(mode, question):
    try:
        result = review(mode, question)
        return result["answer"], result["evidence"]
    except ValueError as exc:
        return str(exc), ""


@app.post("/api/experiment")
@app.post("/review")
def review_request():
    if (request.content_length or 0) > 4096:
        return jsonify(error="问题过长，请精简后重试。"), 413
    request.max_content_length = 4096
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="请使用 JSON 对象。"), 400
    if not review_slots.acquire(blocking=False):
        return jsonify(error="助教正在处理其他问题，请稍后再试。"), 429
    try:
        if request.path == "/api/experiment":
            return jsonify(coach.plan_experiment(data.get("question"), data.get("method"), knowledge))
        return jsonify(review(data.get("mode"), data.get("question")))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    finally:
        review_slots.release()


@app.post("/api/process")
def process():
    if not image_slots.acquire(blocking=False):
        return jsonify(error="实验台繁忙，请稍后重试。"), 429
    try:
        method = request.form.get("method", "")
        try:
            params = json.loads(request.form.get("params", "{}"))
        except (ValueError, RecursionError):
            return jsonify(error="参数格式有误。"), 400
        sample = request.form.get("sample")
        if "file" in request.files:
            data = request.files["file"].read(lab.MAX_BYTES + 1)
        elif sample in SAMPLES:
            data = (course_model.ROOT / "static" / (sample + ".jpg")).read_bytes()
        else:
            return jsonify(error="请选择示例或上传图片。"), 400
        start = perf_counter()
        output, stats = lab.process(data, method, params)
        response = Response(output, mimetype="image/png")
        response.headers["X-Stats"] = json.dumps(stats, ensure_ascii=True)
        response.headers["Server-Timing"] = f"compute;dur={(perf_counter()-start)*1000:.1f}"
        return response
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    finally:
        image_slots.release()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default=os.getenv("HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("PORT", "7867")))
    parser.add_argument("--evaluate", action="store_true")
    args = parser.parse_args()
    if args.evaluate:
        from evaluate import evaluate
        evaluate(review)
    else:
        print(f"光栅实验室  http://{args.host}:{args.port}", flush=True)
        serve(app, host=args.host, port=args.port, threads=6, connection_limit=80,
              max_request_body_size=9*1024*1024, channel_timeout=120)

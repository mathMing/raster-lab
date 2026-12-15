"""Offline regression checks for the public HTTP contract, retrieval and planner."""
from io import BytesIO
import json
import unittest
from unittest.mock import patch

from PIL import Image

import agent
import app
import course_model
from rag import KnowledgeBase


class OfflineTest(unittest.TestCase):
    """Never load weights, including on a developer machine with models installed."""

    def setUp(self):
        for name in ("embed", "chat"):
            mock = patch.object(course_model, name, side_effect=RuntimeError("offline"))
            setattr(self, name, mock.start())
            self.addCleanup(mock.stop)
        self.kb = KnowledgeBase()
        scope = patch.object(app, "knowledge", self.kb)
        scope.start()
        self.addCleanup(scope.stop)
        self.client = app.app.test_client()


class ServiceTests(OfflineTest):
    def test_home_health_and_library(self):
        with self.client.get("/") as response:
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.mimetype, "text/html")
        status = self.client.get("/health").get_json()
        library = self.client.get("/api/library").get_json()
        self.assertEqual(status["status"], "ok")
        self.assertEqual(status["sections"], len(library["sections"]))
        self.assertIn("Canny", library["methods"])

    def test_review_response_contains_citations_and_no_store(self):
        response = self.client.post("/review", json={"mode": "引用问答", "question": "Sobel 负梯度"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.cache_control.no_store)
        result = response.get_json()
        self.assertIn("[1]", result["answer"])
        self.assertIn(result["sources"][0]["body"], result["evidence"])
        self.assertEqual(result["retrieval"], "lexical")
        self.assertEqual(result["mode"], "extract")

    def test_invalid_request_bodies(self):
        for payload in ([], {}, {"mode": "引用问答", "question": 3},
                        {"mode": "未知", "question": "Sobel"},
                        {"mode": "引用问答", "question": "  "},
                        {"mode": "复习计划", "question": "学" * 281}):
            with self.subTest(payload=payload):
                self.assert_error(self.client.post("/review", json=payload), 400)
        self.assert_error(self.client.post("/review", data="{", content_type="application/json"), 400)
        self.assert_error(self.client.post("/review", data=b"x" * 4097), 413)
        self.assert_error(self.client.get("/review"), 405)
        self.chat.assert_not_called()

    def assert_error(self, response, code):
        self.assertEqual(response.status_code, code)
        self.assertTrue(response.get_json()["error"])

    def test_busy_then_retry(self):
        payload = {"mode": "引用问答", "question": "中值滤波"}
        with patch.object(app.review_slots, "acquire", return_value=False):
            self.assert_error(self.client.post("/review", json=payload), 429)
        self.assertEqual(self.client.post("/review", json=payload).status_code, 200)

    def test_uploaded_jpeg_to_png(self):
        stream = BytesIO()
        Image.new("RGB", (72, 48), "gray").save(stream, "JPEG")
        stream.seek(0)
        response = self.client.post("/api/process", data={
            "method": "Canny", "file": (stream, "example.jpg"),
            "params": json.dumps({"low": 35, "high": 110})})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.cache_control.no_store)
        self.assertEqual(response.mimetype, "image/png")
        with Image.open(BytesIO(response.data)) as image:
            self.assertEqual(image.format, "PNG")
            self.assertEqual(image.size, (72, 48))
            image.verify()
        self.assertIn("边缘占比", json.loads(response.headers["X-Stats"]))

    def test_samples_and_invalid_images(self):
        for sample in app.SAMPLES:
            with self.subTest(sample=sample):
                response = self.client.post("/api/process", data={"sample": sample, "method": "Canny"})
                self.assertEqual(response.status_code, 200)
        for bad in ({"sample": "unknown"}, {"sample": "lake", "params": "{"},
                    {"sample": "lake", "params": "[]"}, {"file": (BytesIO(b"bad"), "x.jpg")}):
            self.assert_error(self.client.post("/api/process", data={"method": "Canny", **bad}), 400)
        with patch.dict(app.app.config, MAX_CONTENT_LENGTH=256):
            data = {"method": "Canny", "file": (BytesIO(b"x" * 512), "x.png")}
            self.assert_error(self.client.post("/api/process", data=data), 413)


class RetrievalTests(OfflineTest):
    def test_weak_edge_requires_connection_even_with_incomplete_selection(self):
        self.chat.side_effect = None
        self.chat.return_value = "1,4"
        result = self.kb.answer("Ｃａｎｎｙ 的弱边缘何时保留？")
        self.assertEqual(result["mode"], "model")
        self.assertIn("与强边缘连通", result["answer"])
        self.assertIn("低阈值", result["answer"])

    def test_comparison_cites_both_sources_in_order(self):
        result = self.kb.answer("Sobel 和 Canny 有何区别？")
        self.assertEqual([s["title"] for s in result["sources"]], ["Sobel", "Canny"])
        for index, paragraph in enumerate(result["answer"].split("\n\n"), 1):
            self.assertTrue(paragraph.endswith(f"[{index}]"))

    def test_unsupported_questions_do_not_generate_answers(self):
        for question in ("明天天气如何？", "Canny 是哪年提出的？"):
            result = self.kb.answer(question)
            self.assertEqual(result["mode"], "refuse")
            self.assertEqual(result["sources"], [])
        self.chat.assert_not_called()

    def test_reject_invalid_model_output(self):
        self.chat.side_effect = None
        for reply in ("", "1，999", "0", "任意文本", "1,2,3,4,5"):
            with self.subTest(reply=reply):
                self.chat.return_value = reply
                result = self.kb.answer("降采样如何减少混叠？")
                self.assertEqual(result["mode"], "extract")
                self.assertIn("低通", result["answer"])

    def test_dense_index_is_cached_and_invalid_vectors_fall_back(self):
        self.embed.side_effect = lambda texts: [[1, 0] for _ in texts]
        for _ in range(2):
            self.assertEqual(self.kb.search("椒盐噪声")[1], "hybrid")
        self.assertEqual(self.embed.call_count, 3)  # one document batch plus two queries
        self.embed.side_effect = lambda texts: [[0, 0] for _ in texts]
        self.assertEqual(self.kb.search("椒盐噪声")[1], "lexical")


class PlanTests(OfflineTest):
    def test_split_preserves_budget(self):
        for total in range(1, 481):
            for blocks in {1, min(4, total), total, (total + 1) // 2}:
                chunks = agent.split_time(total, blocks)
                self.assertEqual(len(chunks), blocks)
                self.assertGreaterEqual(min(chunks), 1)
                self.assertEqual(sum(chunks), total)
                self.assertLessEqual(max(chunks) - min(chunks), 1)
        for invalid in [(0, 1), (481, 4), (30, True), (10.0, 4), (3, 4), (5, 0)]:
            with self.assertRaises(ValueError):
                agent.split_time(*invalid)

    def test_minutes_rounds_and_tool_trace(self):
        payload = {"mode": "复习计划", "question": "复习降采样，二十三分钟分四轮"}
        response = self.client.post("/review", json=payload)
        self.assertEqual(response.status_code, 200)
        plan = response.get_json()
        self.assertEqual([s["minutes"] for s in plan["schedule"]], [6, 6, 6, 5])
        self.assertEqual([s["tool"] for s in plan["trace"]], ["look_up", "split_time"])
        self.assertEqual(plan["trace"][1]["output"], [6, 6, 6, 5])

    def test_hour_and_a_half(self):
        for budget in ("一小时半", "一个半小时", "1小时30分钟"):
            with self.subTest(budget=budget):
                plan = agent.agent("复习锐化 " + budget + " 三轮", self.kb)
                self.assertEqual([r["minutes"] for r in plan["schedule"]], [30, 30, 30])

    def test_invalid_budgets(self):
        for budget in ("-1分钟", "2.5分钟", "0分钟", "5分钟分6轮", "2分钟分0轮", "9小时", "15分钟30分钟"):
            with self.subTest(budget=budget):
                payload = {"mode": "复习计划", "question": "复习锐化，" + budget}
                self.assertEqual(self.client.post("/review", json=payload).status_code, 400)

    def test_no_time_or_no_topic(self):
        no_time = agent.agent("复习 Canny", self.kb)
        self.assertFalse(no_time["schedule"])
        self.assertIn("[1]", no_time["answer"])
        unknown = agent.agent("学习法语 30分钟", self.kb)
        self.assertEqual(unknown["mode"], "refuse")
        self.assertFalse(unknown["schedule"])

    def test_model_plan_requires_consistent_fields(self):
        self.chat.side_effect = None
        good = {"topic": "Canny", "minutes": 30, "blocks": 3}
        for change in ({}, {"topic": "Sobel"}, {"minutes": 300}, {"blocks": "3"}):
            with self.subTest(change=change):
                self.chat.return_value = json.dumps({**good, **change})
                plan = agent.agent("复习 Canny 半小时三轮", self.kb)
                self.assertEqual(plan["mode"], "extract" if change else "model")
                self.assertEqual(plan["topic"], "Canny")
                self.assertEqual([r["minutes"] for r in plan["schedule"]], [10, 10, 10])

import unittest
from unittest.mock import patch
from io import BytesIO

import app
import coach
import lab
from PIL import Image


class CoachTest(unittest.TestCase):
    def setUp(self):
        self.client = app.app.test_client()
        guard = patch("course_model.embed", side_effect=RuntimeError)
        guard.start()
        self.addCleanup(guard.stop)

    def call(self, text, method="Canny"):
        return self.client.post("/api/experiment", json={"question": text, "method": method})

    def test_all_recipes_are_valid_and_vary_one_variable(self):
        buf = BytesIO()
        Image.new("RGB", (50, 37), "#fff").save(buf, format="PNG")
        self.assertEqual({s["method"] for s in coach.TOOLS}, set(lab.METHODS))
        for spec in coach.TOOLS:
            self.assertNotIn(spec["key"], spec["fixed"])
            self.assertEqual(len(set(spec["values"])), 3)
            for v in spec["values"]:
                png, _ = lab.process(buf.getvalue(), spec["method"], {**spec["fixed"], spec["key"]: v})
                self.assertTrue(png.startswith(b"\x89PNG"))

    @patch("course_model.chat", return_value="4")
    def test_model_selects_supported_tool(self, _):
        x = self.call("怎么减少椒盐噪声？").get_json()
        self.assertEqual((x["mode"], x["spec"]["key"], x["source"]["title"]), ("model", "ksize", "中值滤波"))

    @patch("course_model.chat", return_value="9")
    def test_cannot_substitute_irrelevant_method(self, _):
        x = self.call("Canny 高阈值").get_json()
        self.assertEqual((x["mode"],x["spec"]["key"]), ("rule", "high"))

    @patch("course_model.chat", side_effect=RuntimeError)
    def test_offline_recovery(self, _):
        for text, target in [("降低阈值会留下更多边缘吗",1),("混叠和缩小",8),("改变噪声比例",5)]:
            self.assertEqual(self.call(text).get_json()["spec"]["id"], target)
        for method in lab.METHODS:
            self.assertEqual(self.call("",method).get_json()["spec"]["method"],method)

    def test_no_match_and_bad_payload(self):
        for bad in ["查询天气", "文"*181, None, []]:
            self.assertEqual(self.call(bad).status_code,400)
        self.assertEqual(self.call("","新方法").status_code,400)
        self.assertEqual(self.client.post("/api/experiment",data=b"x"*5000).status_code,413)

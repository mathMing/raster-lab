import unittest
from unittest.mock import patch

from evidence import answer_parts, checked_quotes
from rag import KnowledgeBase


class TestParts(unittest.TestCase):
    def setUp(self):
        self.kb = KnowledgeBase()
        for name in ("embed", "chat"):
            fake = patch("course_model." + name, side_effect=RuntimeError("no model"))
            fake.start()
            self.addCleanup(fake.stop)

    def ask(self, question):
        return answer_parts(self.kb, question)

    def test_partial(self):
        result = self.ask("Canny 的弱边缘怎么处理？默认值是什么？PSNR 的单位是什么？")
        self.assertEqual(result["mode"], "partial")
        self.assertEqual([p["source_ids"] for p in result["parts"]], [[1], [], [2]])
        self.assertIn("与强边缘连通", result["parts"][0]["answer"])
        self.assertIn("分贝", result["parts"][2]["answer"])
        self.assertEqual(result["parts"][1]["quotes"], [])

    def test_follow_up_uses_only_last_unambiguous_source(self):
        parts = self.ask("Sobel 的 Gx 对什么边缘敏感？把导数存成无符号数呢？")["parts"]
        self.assertEqual(parts[1]["inherited"], "Sobel")
        self.assertIn("截断负梯度", parts[1]["answer"])
        for first in ("Sobel 和 Canny 有什么区别", "SSIM 公式是什么"):
            self.assertEqual(self.ask(first + "？它的优缺点呢？")["parts"][1]["inherited"], "")

    def test_deduplication_keeps_global_order(self):
        result = self.ask("高斯平滑有什么用？Sobel 和高斯平滑有什么区别？再说说 Canny。")
        self.assertEqual([p["source_ids"] for p in result["parts"]], [[1], [2, 1], [3]])
        for part in result["parts"]:
            for quote in part["quotes"]:
                self.assertIn(quote["text"], result["sources"][quote["source_id"] - 1]["body"])

    def test_missing_has_no_phantom_reference(self):
        result = self.ask("Canny 默认阈值是什么？谁发明了 Sobel？")
        self.assertEqual(result["mode"], "refuse")
        self.assertFalse(result["sources"])
        self.assertNotIn("[1]", result["answer"])

    def test_boundary_checked_before_model(self):
        with patch.object(self.kb, "answer") as answer:
            with self.assertRaisesRegex(ValueError, "6"):
                self.ask("Canny？" * 7)
            answer.assert_not_called()
        self.assertEqual(len(self.ask("PSNR？" * 6)["parts"]), 6)

    def test_decimal_and_separators(self):
        result = self.ask("高斯平滑 σ=1.5 会怎样？\n\nPSNR 的单位是什么;   低通的用途？")
        self.assertEqual(len(result["parts"]), 3)
        self.assertIn("1.5", result["parts"][0]["question"])

    def test_non_contiguous_verbatim(self):
        s = {"title": "实验", "body": "甲。乙。丙。"}
        for text in ("甲。丙。 [1]", "乙。 [1]"):
            self.assertTrue(checked_quotes({"sources": [s], "answer": text}, [s]))
        for text in ("甲。甲。 [1]", "丙。甲。 [1]", "甲。 [2]", "乙 [1]", "甲。篡改。 [1]"):
            self.assertFalse(checked_quotes({"sources": [s], "answer": text}, [s]))

    def test_fabricated_text_cannot_be_served(self):
        fake = {"sources": [self.kb.sections[0]], "answer": "没有这句话。 [1]",
                "mode": "model", "retrieval": "hybrid"}
        with patch.object(self.kb, "answer", return_value=fake):
            result = self.ask("Canny 原理")
            self.assertEqual(result["mode"], "refuse")
            self.assertNotIn("没有这句话", result["answer"])

    def test_single_preserves_answer(self):
        text = "Canny 和 Sobel 有何区别？"
        expected = self.kb.answer(text)
        result = self.ask(text)
        self.assertEqual({k: result[k] for k in expected}, expected)

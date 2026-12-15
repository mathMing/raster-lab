"""Coverage for answer scope, subject ranking and the two-sentence limit."""
import unittest
from unittest.mock import patch

from rag import KnowledgeBase


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.kb = KnowledgeBase()
        vectors = patch("course_model.embed", side_effect=RuntimeError("offline"))
        vectors.start()
        self.addCleanup(vectors.stop)

    @patch("course_model.chat", return_value="1")
    def test_compound_question_retains_direction_and_signed_range(self, _chat):
        answer = self.kb.answer("Sobel 的 Gy 能找水平边缘吗，输出存成 uint8 可以吗？")["answer"]
        self.assertIn("水平边缘敏感", answer)
        self.assertIn("截断负梯度", answer)

    @patch("course_model.chat", return_value="1")
    def test_context_and_critical_conditions(self, _chat):
        examples = [
            ("二值掩码有孔洞，应该用哪种运算？", "形态学", "闭运算"),
            ("RGB 照片均衡化需要分通道处理吗？", "直方图均衡", "亮度通道"),
            ("举出两种边界延拓的方法", "边界填充", "镜像填充"),
            ("中值去噪时窗口过大有什么后果？", "中值滤波", "细线"),
        ]
        for query, title, fact in examples:
            with self.subTest(query=query):
                result = self.kb.answer(query)
                self.assertEqual(result["sources"][0]["title"], title)
                self.assertIn(fact, result["answer"])
                self.assertLessEqual(result["answer"].count("。"), 2)

    @patch("course_model.chat", side_effect=RuntimeError("offline"))
    def test_formula_scope(self, _chat):
        for query in ("高斯平滑的推导公式", "Sobel 函数签名", "SSIM 和 PSNR 的区别"):
            with self.subTest(query=query):
                result = self.kb.answer(query)
                self.assertEqual(result["mode"], "refuse")
                self.assertFalse(result["sources"])
        self.assertIn("log10", self.kb.answer("PSNR 公式是什么？")["answer"])

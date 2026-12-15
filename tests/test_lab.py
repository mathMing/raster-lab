"""Exercise actual PNG bytes, pixel measurements, and invalid request handling."""

from io import BytesIO
import json
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

import lab


def pack(array, fmt="PNG", **options):
    stream = BytesIO()
    Image.fromarray(array).save(stream, format=fmt, **options)
    return stream.getvalue()


def run_image(data, method, **settings):
    output, stats = lab.process(data, method, settings)
    with Image.open(BytesIO(output)) as image:
        return np.array(image), stats


class ImageExperiments(unittest.TestCase):
    def setUp(self):
        self.test_image = np.full((60, 80, 3), 230, np.uint8)
        self.test_image[:, 40:, :] = 35
        self.sample = pack(self.test_image)

    def test_default_and_slider_limits(self):
        for method, config in json.loads(json.dumps(lab.METHODS)).items():
            with self.subTest(method=method):
                result, stats = run_image(self.sample, method)
                self.assertGreater(result.size, 0)
                self.assertEqual(stats["输出尺寸"], f"{result.shape[1]} × {result.shape[0]}")
                self.assertTrue(all(isinstance(value, str) for value in stats.values()))
                for slider in config["params"]:
                    for limit in ["min", "max"]:
                        values = {slider["key"]: slider[limit]}
                        if method == "Canny":
                            values.update(low=0, high=255)
                            values[slider["key"]] = slider[limit]
                        run_image(self.sample, method, **values)

    def test_edge_coverage_and_signed_gradients(self):
        edges, stats = run_image(self.sample, "Canny")
        mask = edges[:, :, 0] == 255
        self.assertTrue(np.all(mask.sum(axis=1) == 1))
        self.assertEqual(stats["边缘占比"], "1.25%")
        down, _ = run_image(self.sample, "Sobel")
        up, _ = run_image(pack(255 - self.test_image), "Sobel")
        self.assertTrue(np.any(down > 0))
        np.testing.assert_array_equal(up, down)

    def test_median_repeats_noise_and_recovers_constant_background(self):
        flat = np.full_like(self.test_image, 88)
        before, _ = run_image(pack(flat), "中值滤波", noise=10, ksize=1)
        repeat, _ = run_image(pack(flat), "中值滤波", noise=10, ksize=1)
        after, _ = run_image(pack(flat), "中值滤波", noise=10, ksize=3)
        np.testing.assert_array_equal(before, repeat)
        self.assertLess(np.count_nonzero(after != flat), np.count_nonzero(before != flat))

    def test_nearest_sample_and_antialiasing(self):
        stripe = np.zeros((61, 81), np.uint8)
        stripe[:, 1::2] = 255
        raw, _ = run_image(pack(stripe), "降采样", factor=2, sigma=0)
        smooth, _ = run_image(pack(stripe), "降采样", factor=2, sigma=2)
        self.assertEqual(raw.shape[:2], (31, 41))
        self.assertEqual(raw.max(), 0)
        self.assertLess(abs(smooth.mean() - 127.5), 2)

    def test_blur_and_equalization(self):
        blurred, _ = run_image(self.sample, "高斯平滑")
        self.assertLess(blurred.std(), self.test_image.std())
        gray, _ = run_image(self.sample, "直方图均衡", strength=0)
        equalized, _ = run_image(self.sample, "直方图均衡", strength=100)
        np.testing.assert_array_equal(gray, self.test_image[:, :, 0])
        self.assertGreater(equalized.std(), gray.std())

    def test_exif_orientation_and_thumbnail(self):
        meta = Image.Exif()
        meta[274] = 6
        large = np.full((800, 1600), 10, np.uint8)
        data = pack(large, "JPEG", exif=meta)
        output, _ = run_image(data, "Sobel")
        self.assertEqual(output.shape, (1400, 700))
        transparent = np.zeros((12, 16, 4), dtype=np.uint8)
        white, _ = run_image(pack(transparent), "直方图均衡", strength=0)
        self.assertTrue(np.all(white == 255))

    def test_reject_invalid_files_and_pixel_budget(self):
        for data in (b"", b"ABC", self.sample[:50], pack(self.test_image, "BMP"), None):
            with self.subTest(data=repr(data)[:20]), self.assertRaises(ValueError):
                lab.process(data, "Sobel", {})
        with patch.object(lab, "MAX_PIXELS", 4700), self.assertRaises(ValueError):
            lab.process(self.sample, "Sobel", {})
        with patch.object(lab, "MAX_BYTES", 10), self.assertRaises(ValueError):
            lab.process(self.sample, "Sobel", {})
        animated = pack(self.test_image, save_all=True,
                        append_images=[Image.fromarray(255 - self.test_image)])
        with self.assertRaisesRegex(ValueError, "静态"):
            lab.process(animated, "Canny", {})

    def test_reject_invalid_settings(self):
        for method, params in [
            ("Canny", {"low": 100, "high": 100}),
            ("Canny", {"low": 255}), ("Canny", {"high": -2}),
            ("Canny", {"low": "5"}), ("Sobel", {"gain": True}),
            ("Sobel", {"gain": float("nan")}), ("中值滤波", {"ksize": 4}),
            ("降采样", {"factor": 2.5}), ("降采样", {"x": 0}),
            ("other", {}), ([], {}), ("Canny", None),
        ]:
            with self.subTest(method=method, params=params), self.assertRaises(ValueError):
                lab.process(self.sample, method, params)

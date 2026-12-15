"""Stateless image experiments. All metrics refer to the oriented working image."""

from io import BytesIO

import cv2
import numpy as np
from PIL import Image, ImageOps


MAX_BYTES = 8 * 1024 * 1024
MAX_PIXELS = 16_000_000
MAX_EDGE = 1400


class _ImageLimit(ValueError):
    """Displayable validation error, separate from a decoder's internal errors."""


def _slider(key, label, minimum, maximum, default, step=1):
    return dict(key=key, label=label, min=minimum, max=maximum, step=step, default=default)


METHODS = {
    "Canny": {
        "description": "用双阈值找出连续的轮廓。",
        "params": [
            _slider("low", "低阈值", 0, 254, 45),
            _slider("high", "高阈值", 1, 255, 105),
        ],
        "hint": "固定高阈值，逐步降低低阈值，观察与强边缘相连的细线是否变长。",
    },
    "Sobel": {
        "description": "用水平和垂直梯度显示亮度变化。",
        "params": [_slider("gain", "显示增益", 1, 8, 1)],
        "hint": "调高增益，看看暗处的细节何时变清晰，哪些强边缘开始变成同样的白色。",
    },
    "中值滤波": {
        "description": "加入固定分布的椒盐噪声，再用邻域中位数去噪。",
        "params": [
            _slider("ksize", "窗口边长", 1, 11, 3, 2),
            _slider("noise", "椒盐噪声 (%)", 0, 30, 3),
        ],
        "hint": "先用 1 查看加噪图，再试 3 和 5。对比噪点与细线的变化。误差以干净原图为参照。",
    },
    "高斯平滑": {
        "description": "用高斯加权平均抑制高频细节。",
        "params": [_slider("sigma", "标准差 σ", 1, 10, 2)],
        "hint": "增大标准差，观察细小纹理和轮廓附近的亮度过渡。",
    },
    "降采样": {
        "description": "先做可调的低通滤波，再按指定倍数抽取像素。",
        "params": [
            _slider("factor", "缩小倍数", 2, 8, 2),
            _slider("sigma", "预平滑 σ", 0, 6, 1),
        ],
        "hint": "在窗格或条纹处试试预平滑 0 和 2，比较摩尔纹和细节损失。",
    },
    "直方图均衡": {
        "description": "按累积直方图重新分配灰度，调整整体反差。",
        "params": [_slider("strength", "均衡强度 (%)", 0, 100, 100)],
        "hint": "从 0 开始加大强度，观察暗部细节和噪点是否同时增强。",
    },
}


def _parameters(method, params):
    if not isinstance(method, str) or method not in METHODS:
        raise ValueError("请选择支持的图像处理方法。")
    sliders = METHODS[method]["params"]
    if not isinstance(params, dict) or params.keys() - {s["key"] for s in sliders}:
        raise ValueError("参数与所选实验不匹配。")
    values = {}
    for slider in sliders:
        key = slider["key"]
        value = params.get(key, slider["default"])
        if (type(value) not in (int, float)
                or not slider["min"] <= value <= slider["max"]
                or (value - slider["min"]) % slider["step"]):
            raise ValueError(f"{slider['label']}超出范围或步长不正确。")
        values[key] = int(value)
    if method == "Canny" and values["low"] >= values["high"]:
        raise ValueError("低阈值必须小于高阈值。")
    return values


def _read_image(data):
    if not isinstance(data, bytes) or not data or len(data) > MAX_BYTES:
        raise ValueError("请选择大小不超过 8 MB 的非空图片。")
    try:
        with Image.open(BytesIO(data), formats=("JPEG", "PNG", "WEBP")) as image:
            if min(image.size) < 2 or image.width * image.height > MAX_PIXELS or max(image.size) > 16384:
                raise _ImageLimit("图像每边须为 2 至 16384 像素，总像素不超过 1600 万。")
            if getattr(image, "is_animated", False):
                raise _ImageLimit("请从动图中选择一帧静态图片。")
            image.thumbnail((MAX_EDGE, MAX_EDGE), Image.Resampling.LANCZOS)
            oriented = ImageOps.exif_transpose(image)
            if "A" in oriented.getbands() or "transparency" in oriented.info:
                layer = oriented.convert("RGBA")
                oriented = Image.new("RGB", layer.size, "white")
                oriented.paste(layer, mask=layer.getchannel("A"))
            return np.asarray(oriented.convert("RGB"))
    except _ImageLimit:
        raise
    except (Image.DecompressionBombError, OSError, SyntaxError, IndexError,
            OverflowError, TypeError, ValueError) as exc:
        raise ValueError("无法读取图片，请使用完整的静态 JPEG、PNG 或 WebP 图片。") from exc


def _median(rgb, size, noise):
    noisy = rgb.copy()
    if noise:
        random = np.random.default_rng(2026).random(rgb.shape[:2], dtype=np.float32)
        noisy[random < noise / 200] = 0
        noisy[random >= 1 - noise / 200] = 255
    filtered = cv2.medianBlur(noisy, size) if size > 1 else noisy
    return filtered, {"平均绝对误差": f"{cv2.absdiff(filtered, rgb).mean():.2f}"}


def _apply(rgb, method, p):
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    if method == "Canny":
        blurred = cv2.GaussianBlur(gray, (3, 3), 0.9)
        edges = cv2.Canny(blurred, p["low"], p["high"], L2gradient=True)
        colors = np.array([[16, 21, 31], [255, 255, 255]], dtype=np.uint8)
        return colors[edges // 255], {"边缘占比": f"{np.count_nonzero(edges) / edges.size:.2%}"}
    if method == "Sobel":
        dx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
        dy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
        magnitude = cv2.magnitude(dx, dy)
        output = cv2.convertScaleAbs(magnitude, alpha=p["gain"] / 4)
        return output, {"平均梯度幅值": f"{magnitude.mean():.2f}"}
    if method == "中值滤波":
        return _median(rgb, p["ksize"], p["noise"])
    if method == "高斯平滑":
        output = cv2.GaussianBlur(rgb, (0, 0), p["sigma"])
        return output, {"平均绝对变化": f"{cv2.absdiff(output, rgb).mean():.2f}"}
    if method == "降采样":
        smoothed = cv2.GaussianBlur(rgb, (0, 0), p["sigma"]) if p["sigma"] else rgb
        factor = p["factor"]
        output = smoothed[::factor, ::factor]
        return output, {"保留像素比例": f"{output.size / rgb.size:.2%}"}
    strength = p["strength"] / 100
    output = cv2.addWeighted(gray, 1 - strength, cv2.equalizeHist(gray), strength, 0)
    return output, {"灰度标准差": f"{output.std():.2f}"}


def process(image_bytes: bytes, method: str, params: dict) -> tuple[bytes, dict[str, str]]:
    """Apply a validated slider configuration and return a lossless preview and metrics."""
    settings = _parameters(method, params)
    rgb = _read_image(image_bytes)
    output, stats = _apply(rgb, method, settings)
    height, width = output.shape[:2]
    stats["输出尺寸"] = f"{width} × {height}"
    buffer = BytesIO()
    Image.fromarray(output).save(buffer, format="PNG", compress_level=2)
    return buffer.getvalue(), stats

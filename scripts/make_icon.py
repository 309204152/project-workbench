"""生成应用图标 assets/app.ico（紫底 + 白色柱状图）。"""
from __future__ import annotations

import os

from PIL import Image, ImageDraw

SIZE = 256
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "assets", "app.ico")


def make():
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # 渐变底：从上到下 #6E6EE8 -> #4A4AC2
    for y in range(SIZE):
        t = y / (SIZE - 1)
        r = int(110 + (74 - 110) * t)
        g = int(110 + (74 - 110) * t)
        b = int(232 + (194 - 232) * t)
        d.line([(0, y), (SIZE, y)], fill=(r, g, b, 255))

    # 圆角遮罩
    mask = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(mask).rounded_rectangle([6, 6, SIZE - 6, SIZE - 6], radius=58, fill=255)
    img.putalpha(mask)

    d = ImageDraw.Draw(img)
    # 三根柱子
    bars = [(64, 150, 96, 196), (112, 116, 144, 196), (160, 78, 192, 196)]
    for x0, y0, x1, y1 in bars:
        d.rounded_rectangle([x0, y0, x1, y1], radius=8, fill=(255, 255, 255, 242))
    # 底部基线
    d.rounded_rectangle([56, 200, 200, 210], radius=5, fill=(255, 255, 255, 120))
    # 上升趋势折线
    d.line([(72, 132), (120, 96), (176, 58)], fill=(255, 255, 255, 255), width=7,
           joint="curve")
    d.ellipse([168, 50, 186, 68], fill=(255, 255, 255, 255))

    img.save(OUT, sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
    print("icon ->", OUT)


if __name__ == "__main__":
    make()

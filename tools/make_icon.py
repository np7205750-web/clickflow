# -*- coding: utf-8 -*-
"""生成应用图标 assets/clickflow.ico（多尺寸）。

只在仓库里跑一次，生成物直接提交，构建流水线不需要 Pillow。
    python3 tools/make_icon.py
"""
import os

from PIL import Image, ImageDraw

GREEN = (47, 122, 90, 255)
DARK = (26, 66, 49, 255)
AMBER = (255, 209, 102, 255)

S = 1024          # 先在大画布上画，再缩下去，边缘干净
RADIUS = 220

# 光标箭头（相对坐标，0~1）
ARROW = [(0.34, 0.20), (0.34, 0.76), (0.47, 0.64), (0.56, 0.84),
         (0.66, 0.79), (0.57, 0.60), (0.73, 0.58)]


def draw(size):
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # 底部阴影层，缩到 256 时看起来不糊
    d.rounded_rectangle([40, 56, S - 40, S - 24], radius=RADIUS, fill=DARK)
    d.rounded_rectangle([40, 40, S - 40, S - 40], radius=RADIUS, fill=GREEN)

    pts = [(40 + x * (S - 80), 40 + y * (S - 80)) for x, y in ARROW]
    d.polygon(pts, fill=(255, 255, 255, 255))

    # 点击反馈：两圈由大到小的琥珀色圆环
    cx, cy = 40 + 0.74 * (S - 80), 40 + 0.30 * (S - 80)
    for r, w in ((86, 22), (52, 18)):
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=AMBER, width=w)
    d.ellipse([cx - 20, cy - 20, cx + 20, cy + 20], fill=AMBER)

    return img.resize((size, size), Image.LANCZOS)


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_dir = os.path.join(root, "assets")
    os.makedirs(out_dir, exist_ok=True)
    sizes = [16, 24, 32, 48, 64, 128, 256]
    base = draw(256)
    ico = os.path.join(out_dir, "clickflow.ico")
    base.save(ico, sizes=[(s, s) for s in sizes])
    base.save(os.path.join(out_dir, "clickflow.png"))
    # 只用 ASCII 输出，避免 CI 控制台编码不是 UTF-8 时抛 UnicodeEncodeError
    print("icon written: %s" % ico)


if __name__ == "__main__":
    main()

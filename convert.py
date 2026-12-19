"""按 files\\ADD_ELEM.SH 的描述, 把 ICN/ANI 裸数据 (RGB565 小端) 转成 PNG/GIF。

ADD_ELEM.SH 每行:
  静态图: add 2 编号 0 x y 宽 高 文件号 名称
  动画:   add 3 编号 0 x y 宽 高 1 文件号 帧数 每帧毫秒 名称
"""
import os
import re

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "files")
DST = os.path.join(HERE, "images")


def frame(raw, w, h):
    v = np.frombuffer(raw, "<u2").reshape(h, w).astype(np.uint32)
    r, g, b = v >> 11, (v >> 5) & 63, v & 31
    rgb = np.dstack([r * 255 // 31, g * 255 // 63, b * 255 // 31]).astype(np.uint8)
    return Image.fromarray(rgb, "RGB")


def main():
    os.makedirs(DST, exist_ok=True)
    thumbs = []
    text = open(os.path.join(SRC, "ADD_ELEM.SH"), "rb").read().decode("utf-8", "replace")
    for line in text.splitlines():
        p = line.split()
        if len(p) < 9 or p[0] != "add" or p[1] not in ("2", "3"):
            continue
        w, h = int(p[6]), int(p[7])
        if p[1] == "2":
            fid, n, ms, prefix = int(p[8]), 1, 0, "ICN"
            label = " ".join(p[9:])
        elif len(p) >= 12:
            fid, n, ms, prefix = int(p[9]), int(p[10]), int(p[11]), "ANI"
            label = " ".join(p[12:])
        else:
            continue
        path = os.path.join(SRC, "%s%04d.BIN" % (prefix, fid))
        if not os.path.exists(path):
            print("缺少文件:", os.path.basename(path), label)
            continue
        raw = open(path, "rb").read()
        size = w * h * 2
        if len(raw) < size * n:     # 文件偏短时只转完整的帧
            print("大小不符:", os.path.basename(path), len(raw), "<", size * n)
            n = len(raw) // size
            if n == 0:
                continue
        frames = [frame(raw[i * size:(i + 1) * size], w, h) for i in range(n)]
        safe = re.sub(r'[\\/:*?"<>|]', "_", label)
        name = "%s%04d_%s" % (prefix, fid, safe)
        if n == 1:
            frames[0].save(os.path.join(DST, name + ".png"))
        else:
            frames[0].save(os.path.join(DST, name + ".gif"), save_all=True,
                           append_images=frames[1:], duration=ms, loop=0)
        thumbs.append(("%s%04d %s" % (prefix, fid, label), frames[n // 2]))
        print("%-28s %dx%d  %d 帧" % (name, w, h, n))

    # 总览图
    cols, cw, ch = 5, 330, 266
    rows = (len(thumbs) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cw, rows * ch), (90, 90, 90))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 16)
    for i, (label, img) in enumerate(thumbs):
        x, y = i % cols * cw + 5, i // cols * ch + 2
        draw.text((x, y), label, font=font, fill="white")
        sheet.paste(img, (x, y + 22))
    sheet.save(os.path.join(HERE, "overview.png"))
    print("共 %d 个, 总览图 overview.png" % len(thumbs))


if __name__ == "__main__":
    main()

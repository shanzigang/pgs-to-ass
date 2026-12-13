# -*- coding: utf-8 -*-
"""Diagnostic: render identical subtitles with BorderStyle 1 / 3 / 4 and check
whether libass draws an opaque box (BackColour C8C8C8) behind each."""
import os
import subprocess

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
FFMPEG = r"C:\Users\user\AppData\Roaming\FFmpeg\bin\ffmpeg.exe"

TEST_ASS = r"""[Script Info]
Title: bs test
ScriptType: v4.00+
WrapStyle: 0
ScaledBorderAndShadow: yes
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: BS1,Arial,60,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00C8C8C8,0,0,0,0,100,100,0,0,1,2,0,5,0,0,0,1
Style: BS3,Arial,60,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00C8C8C8,0,0,0,0,100,100,0,0,3,2,0,5,0,0,0,1
Style: BS4,Arial,60,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00C8C8C8,0,0,0,0,100,100,0,0,4,2,0,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.00,0:00:09.00,BS1,,0,0,0,,{\an5\pos(500,250)}BOX TEST BORDERSTYLE 1
Dialogue: 0,0:00:01.00,0:00:09.00,BS3,,0,0,0,,{\an5\pos(500,540)}BOX TEST BORDERSTYLE 3
Dialogue: 0,0:00:01.00,0:00:09.00,BS4,,0,0,0,,{\an5\pos(500,830)}BOX TEST BORDERSTYLE 4
"""

ass_path = os.path.join(HERE, "_bs_test.ass")
with open(ass_path, "w", encoding="utf-8-sig") as f:
    f.write(TEST_ASS)

out_raw = os.path.join(HERE, "_bs_test.raw")
# ass filter needs the path; use forward slashes and escape
vf = "setpts=PTS+2/TB,ass='_bs_test.ass',format=rgb24"
cmd = [FFMPEG, "-y", "-f", "lavfi", "-i", "color=c=0x404040:s=1920x1080:d=0.1",
       "-vf", vf, "-frames:v", "1", "-f", "rawvideo", out_raw]
r = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True)
if not os.path.exists(out_raw):
    print("RENDER FAILED:\n", r.stderr[-1500:])
    raise SystemExit(1)
a = np.frombuffer(open(out_raw, "rb").read(), np.uint8).reshape(1080, 1920, 3)
os.remove(out_raw)
Image.fromarray(a).save(os.path.join(HERE, "_bs_test.png"))

BG = np.array([0x40, 0x40, 0x40])
BOX = np.array([0xC8, 0xC8, 0xC8])
WHITE = np.array([0xFF, 0xFF, 0xFF])


def region_report(y0, y1, label):
    reg = a[y0:y1].astype(int)
    # count pixels close to each reference color
    def near(ref, tol=40):
        return int((np.abs(reg - ref).max(axis=2) <= tol).sum())
    bg_n, box_n, white_n = near(BG), near(BOX), near(WHITE)
    total = reg.shape[0] * reg.shape[1]
    print(f"  {label}: bg={bg_n}  boxC8={box_n}  white={white_n}  (total={total})")
    return box_n


print("Region color census (does a C8C8C8 box appear?):")
b1 = region_report(180, 320, "BorderStyle=1 (y180-320)")
b3 = region_report(470, 610, "BorderStyle=3 (y470-610)")
b4 = region_report(760, 900, "BorderStyle=4 (y760-900)")
print()
print("Conclusion: BorderStyle=3 box drawn:", b3 > 500)
print("            BorderStyle=4 box drawn:", b4 > 500)
print("saved _bs_test.png")
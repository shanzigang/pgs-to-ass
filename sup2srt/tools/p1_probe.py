# -*- coding: utf-8 -*-
"""Probe: ASS \\p1 vector drawing — is it 1:1 pixels, or scaled by Fontsize?

Draws three 400x100 rectangles with different event Fontsizes and measures the
rendered pixel bbox. If all render 400x100 -> \\p1 is pixel-based (safe to use
for full-width card rects). If sizes scale with Fontsize -> must compensate.
Also renders one semi-transparent fill to confirm BackColour/PrimaryColour alpha.
"""
import os
import subprocess

import numpy as np

WS = r"C:\Users\user\Documents\Strata\Workspace"
FFMPEG = r"C:\Users\user\AppData\Roaming\FFmpeg\bin\ffmpeg.exe"
TOOLS = os.path.join(WS, "sup2srt", "tools")

STYLE_FMT = ("Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
             "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
             "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
             "Alignment, MarginL, MarginR, MarginV, Encoding")


def style(name, fs, primary):
    return (f"Style: {name},Arial,{fs},{primary},{primary},&H00000000,"
            f"&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1")


def build_ass():
    L = ["[Script Info]", "Title: p1probe", "ScriptType: v4.00+",
         "PlayResX: 1920", "PlayResY: 1080", "",
         "[V4+ Styles]", "Format: " + STYLE_FMT,
         style("A", 32, "&H0000FF00"),     # opaque green
         style("B", 64, "&H0000FF00"),     # opaque green
         style("C", 128, "&H0000FF00"),    # opaque green
         style("D", 64, "&H80FF0000"),     # 50%-transparent blue
         "",
         "[Events]",
         "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
         r"Dialogue: 0,0:00:00.00,0:00:01.00,A,,0,0,0,,{\an7\pos(100,100)\p1}m 0 0 l 400 0 400 100 0 100",
         r"Dialogue: 0,0:00:00.00,0:00:01.00,B,,0,0,0,,{\an7\pos(100,300)\p1}m 0 0 l 400 0 400 100 0 100",
         r"Dialogue: 0,0:00:00.00,0:00:01.00,C,,0,0,0,,{\an7\pos(100,600)\p1}m 0 0 l 400 0 400 100 0 100",
         r"Dialogue: 0,0:00:00.00,0:00:01.00,D,,0,0,0,,{\an7\pos(700,300)\p1}m 0 0 l 200 0 200 80 0 80",
         "",
         ]
    return "\r\n".join(L) + "\r\n"


def main():
    ass_path = os.path.join(TOOLS, "_p1probe.ass")
    with open(ass_path, "w", encoding="utf-8-sig", newline="") as f:
        f.write(build_ass())
    out = os.path.join(TOOLS, "_p1probe.raw")
    cmd = [FFMPEG, "-y", "-f", "lavfi",
           "-i", "color=c=0xFF00FF:s=1920x1080:d=0.1",
           "-vf", "ass=_p1probe.ass,format=rgb24",
           "-frames:v", "1", "-f", "rawvideo", out]
    r = subprocess.run(cmd, cwd=TOOLS, capture_output=True, text=True)
    if not os.path.exists(out):
        print("RENDER FAIL:", r.stderr[-800:])
        return
    a = np.frombuffer(open(out, "rb").read(), np.uint8).reshape(1080, 1920, 3).astype(int)
    os.remove(out)
    os.remove(ass_path)
    # background is magenta (255,0,255); anything not ~magenta is drawn ink
    ink = ~((a[:, :, 0] > 200) & (a[:, :, 1] < 60) & (a[:, :, 2] > 200))

    def bbox(y0, y1, x0, x1):
        m = np.zeros(a.shape[:2], bool)
        m[y0:y1, x0:x1] = ink[y0:y1, x0:x1]
        ys, xs = np.where(m)
        if xs.size == 0:
            return "none"
        return (f"x[{xs.min()},{xs.max()}] y[{ys.min()},{ys.max()}] "
                f"w={xs.max()-xs.min()+1} h={ys.max()-ys.min()+1} px={int(m.sum())}")

    print("A fs=32  rect 400x100 @ (100,100):", bbox(0, 250, 0, 650))
    print("B fs=64  rect 400x100 @ (100,300):", bbox(250, 550, 0, 650))
    print("C fs=128 rect 400x100 @ (100,600):", bbox(550, 800, 0, 650))
    print("D fs=64  semi 200x80 @ (700,300):", bbox(250, 550, 650, 1000))
    # sample D centre colour (expect blue blended ~50% over magenta)
    cy, cx = 340, 800
    print("D centre px RGB:", a[cy, cx].tolist())


if __name__ == "__main__":
    main()
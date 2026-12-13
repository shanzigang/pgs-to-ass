# -*- coding: utf-8 -*-
"""为指定时刻生成 orig/ass 上下对比图, 覆盖 effect_compare 中对应文件。"""
import os
import subprocess
import sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
WS = os.path.dirname(ROOT)
import numpy as np
from PIL import Image
from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
import src.ass_pipeline as ap

FFMPEG = r"C:\Users\user\AppData\Roaming\FFmpeg\bin\ffmpeg.exe"
SUP = os.path.join(WS, "The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup")
ASS_REL = "The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.ass"
OUT = os.path.join(WS, "effect_compare")

JOBS = [(88352, "T088_00088_352")]

ds = parse_sup_file(SUP)
tracks, defs = build_tracks(ds)
snaps = ap.build_palette_snaps(ds)
cache = ap._PixelCache()

def orig_frame(seg):
    info = ap.analyze_segment(None, seg, cache, snaps, ds) if False else None
    return None

for tr in tracks:
    for seg in tr.segments:
        end_ms = seg.end_ms if seg.end_ms is not None else tr.end_ms or 10**12
        for T, name in JOBS:
            if seg.start_ms <= T < end_ms:
                info = ap.analyze_segment(tr, seg, cache, snaps, ds)
                pix, pal = info["rep_pix"], info["rep_pal"]
                canvas = Image.new("RGB", (1920, 1080), (0, 0, 0))
                if pix is not None:
                    rgba = ap.ycc2rgb(pix, None) if False else None
                    # composite: build RGB from palette
                    h, w = pix.shape
                    rgb = np.zeros((h, w, 3), dtype=np.uint8)
                    al = np.zeros((h, w), dtype=np.uint8)
                    for idx in np.unique(pix[pix != 0]):
                        e = pal.get(int(idx))
                        if e is None:
                            continue
                        c = ap.ycc2rgb(e[0], e[1], e[2])
                        m = pix == idx
                        rgb[m] = c
                        al[m] = e[3]
                    arr = np.array(canvas)
                    x0, y0 = int(seg.x), int(seg.y)
                    cw2 = min(w, 1920 - x0)
                    ch2 = min(h, 1080 - y0)
                    a = (al[:ch2, :cw2].astype(float) / 255.0)[..., None]
                    sub = arr[y0:y0 + ch2, x0:x0 + cw2]
                    arr[y0:y0 + ch2, x0:x0 + cw2] = (
                        sub * (1 - a) + rgb[:ch2, :cw2] * a).astype(np.uint8)
                    region = Image.fromarray(arr)
                # ass render
                t = T / 1000.0
                ass_rel = f"sup2srt/tools/_ass_{name}.png"
                subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f",
                                "lavfi", "-i",
                                "color=c=black:s=1920x1080:d=0.1:r=1000",
                                "-vf", f"setpts=PTS+{t}/TB,ass={ASS_REL}",
                                "-frames:v", "1", ass_rel],
                               check=True, cwd=WS)
                ass_png = os.path.join(WS, ass_rel)
                ass_im = Image.open(ass_png).convert("RGB")
                cmp_im = Image.new("RGB", (1920, 2160), (0, 0, 0))
                cmp_im.paste(region.crop((0, 0, 1920, 1080)), (0, 0))
                cmp_im.paste(ass_im, (0, 1080))
                cmp_im.save(os.path.join(OUT, f"{name}_cmp.png"))
                region.save(os.path.join(OUT, f"{name}_orig.png"))
                ass_im.save(os.path.join(OUT, f"{name}_ass.png"))
                print("saved", name)
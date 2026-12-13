# -*- coding: utf-8 -*-
"""Analyze the user's playback screenshot + reference renders.
Locate cards (light strip + teal panel), black bars, and report geometry."""
import os
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))


def load(name):
    p = os.path.join(HERE, name)
    return np.array(Image.open(p).convert("RGB")).astype(int)


def bbox(mask):
    ys, xs = np.where(mask)
    if len(xs) == 0:
        return None
    return (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()), int(mask.sum()))


def classify(img, tag):
    H, W, _ = img.shape
    R, G, B = img[:, :, 0], img[:, :, 1], img[:, :, 2]
    print(f"\n===== {tag}  ({W}x{H}) =====")

    # near-black bars
    dark = (R < 25) & (G < 25) & (B < 25)
    col_dark = dark.mean(axis=0)
    row_dark = dark.mean(axis=1)
    # columns that are >90% dark => vertical bar
    vbars = np.where(col_dark > 0.9)[0]
    hbars = np.where(row_dark > 0.9)[0]
    def ranges(idx):
        if len(idx) == 0:
            return []
        out = []
        s = idx[0]; p = idx[0]
        for v in idx[1:]:
            if v == p + 1:
                p = v
            else:
                out.append((s, p)); s = v; p = v
        out.append((s, p))
        return out
    print(" vertical dark-bar col ranges:", ranges(vbars)[:12])
    print(" horizontal dark-bar row ranges:", ranges(hbars)[:12])

    # teal panel: G,B notably > R, mid brightness
    teal = (G > R + 25) & (B > R + 20) & (G > 60) & (G < 200) & (B > 60) & (B < 210)
    print(" teal bbox:", bbox(teal))

    # light strip: bright, low saturation (max-min small), value>150
    mx = img.max(axis=2); mn = img.min(axis=2)
    light = (mn > 150) & ((mx - mn) < 40)
    print(" light-strip bbox (whole img):", bbox(light))
    return img


def region_report(img, x0, y0, x1, y1, tag):
    sub = img[y0:y1, x0:x1]
    R, G, B = sub[:, :, 0], sub[:, :, 1], sub[:, :, 2]
    mx = sub.max(axis=2); mn = sub.min(axis=2)
    teal = (G > R + 25) & (B > R + 20) & (G > 60) & (G < 210)
    light = (mn > 140) & ((mx - mn) < 45)
    print(f"  [{tag}] x[{x0},{x1}] y[{y0},{y1}]  teal_bbox={bbox(teal)}  light_bbox={bbox(light)}")
    # sample some colors
    if teal.sum() > 0:
        ty, tx = np.where(teal)
        cy, cx = ty[len(ty)//2], tx[len(tx)//2]
        print(f"    teal sample @({x0+cx},{y0+cy}) = {tuple(sub[cy, cx])}")
    if light.sum() > 0:
        ly, lx = np.where(light)
        cy, cx = ly[len(ly)//2], lx[len(lx)//2]
        print(f"    light sample @({x0+cx},{y0+cy}) = {tuple(sub[cy, cx])}")


if __name__ == "__main__":
    pb = load("_user_playback.png")
    classify(pb, "_user_playback")
    # top-left card region
    region_report(pb, 0, 0, 900, 320, "playback top-left")
    # bottom-center region (korean card)
    region_report(pb, 150, 420, 1300, 660, "playback bottom-center")

    if os.path.exists(os.path.join(HERE, "_vtw_ass.png")):
        a = load("_vtw_ass.png")
        classify(a, "_vtw_ass (ffmpeg)")
        region_report(a, 0, 100, 900, 380, "ass top-left card")
    if os.path.exists(os.path.join(HERE, "_vtw_pgs.png")):
        g = load("_vtw_pgs.png")
        classify(g, "_vtw_pgs (PGS truth)")
        region_report(g, 0, 100, 900, 380, "pgs top-left card")
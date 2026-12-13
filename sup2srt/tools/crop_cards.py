# -*- coding: utf-8 -*-
"""Crop+magnify the card from playback, PGS-truth, and ASS-render for side-by-side."""
import os
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))


def crop_save(src, box, out, scale=2):
    im = Image.open(os.path.join(HERE, src)).convert("RGB")
    c = im.crop(box)
    c = c.resize((c.width * scale, c.height * scale), Image.NEAREST)
    c.save(os.path.join(HERE, out))
    print(f"{out}: src={src} box={box} -> {c.size}")


# playback card (816-tall, squashed): strip ~y100-158, panel ~y158-261
crop_save("_user_playback.png", (0, 80, 870, 280), "_z_pb_card.png", 2)
# _card_compare panels: PGS y46..326, ASS y380..660, x0..866
crop_save("_card_compare.png", (0, 46, 866, 326), "_z_cc_pgs.png", 1)
crop_save("_card_compare.png", (0, 380, 866, 660), "_z_cc_ass.png", 1)
# fresh full-frame ASS render card region (1080)
if os.path.exists(os.path.join(HERE, "_vtw_ass.png")):
    crop_save("_vtw_ass.png", (0, 100, 866, 380), "_z_ass_card.png", 1)
if os.path.exists(os.path.join(HERE, "_vtw_pgs.png")):
    crop_save("_vtw_pgs.png", (0, 100, 866, 380), "_z_pgs_card.png", 1)
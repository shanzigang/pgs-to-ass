# -*- coding: utf-8 -*-
"""Analyze the delivered ASS: styles, BorderStyle distribution, \\p1 cards, boxes."""
import os
from collections import Counter, defaultdict

ASS = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   "..", "..",
                                   "The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.ass"))

# Style field indices (see ass_writer._STYLE_FORMAT):
# 0 Name,1 Font,2 Fontsize,3 Primary,4 Secondary,5 OutlineColour,6 BackColour,
# 7 Bold,8 Italic,9 Underline,10 StrikeOut,11 ScaleX,12 ScaleY,13 Spacing,
# 14 Angle,15 BorderStyle,16 Outline,17 Shadow,18 Alignment,...
styles = {}
events = []
with open(ASS, encoding="utf-8-sig") as f:
    section = None
    for line in f:
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            section = s
            continue
        if section == "[V4+ Styles]" and s.startswith("Style:"):
            p = s[len("Style:"):].split(",")
            styles[p[0].strip()] = {
                "font": p[1].strip(), "fs": p[2].strip(),
                "back": p[6].strip(), "border": p[15].strip(),
                "outline": p[16].strip(),
            }
        elif section == "[Events]" and s.startswith("Dialogue:"):
            p = s[len("Dialogue:"):].split(",", 9)
            if len(p) >= 10:
                events.append({"start": p[1].strip(), "end": p[2].strip(),
                               "style": p[3].strip(), "text": p[9]})

print(f"styles={len(styles)}  events={len(events)}")

bs = Counter(styles[n]["border"] for n in styles)
print("\nBorderStyle distribution over STYLES:", dict(bs))

ev_bs = Counter(styles.get(e["style"], {}).get("border", "?") for e in events)
print("BorderStyle distribution over EVENTS:", dict(ev_bs))

# Box events = style BackColour not fully transparent black
def has_box(e):
    b = styles.get(e["style"], {}).get("back", "&H00000000")
    return b not in ("&H00000000", "&H00000000")
box_ev = [e for e in events if has_box(e)]
print(f"\nEvents whose style has a non-null BackColour: {len(box_ev)}")
# Of those, how many are BorderStyle 3/4 vs 1
bb = Counter(styles[e["style"]]["border"] for e in box_ev)
print("  their BorderStyle:", dict(bb))

# Show the BorderStyle values present among box-ish styles
bs4 = [n for n in styles if styles[n]["border"] == "4"]
bs3 = [n for n in styles if styles[n]["border"] == "3"]
print(f"\nStyles BorderStyle=4: {len(bs4)} -> {sorted(bs4, key=lambda x:int(x[1:]))[:30]}")
print(f"Styles BorderStyle=3: {len(bs3)} -> {sorted(bs3, key=lambda x:int(x[1:]))[:30]}")

# Distinct BackColour alpha values among styles that have a back
alphas = Counter(styles[n]["back"][:4] for n in styles if styles[n]["back"] != "&H00000000")
print("\nBackColour AA-prefix distribution (styles with a back):", dict(alphas))

# Sample a BorderStyle=4 or boxed event
print("\nSample events with a BackColour box (first 10):")
n = 0
for e in events:
    st = styles.get(e["style"], {})
    if st.get("back", "&H00000000") != "&H00000000":
        print(f"  {e['start']}->{e['end']} {e['style']:>5} bs={st['border']} "
              f"back={st['back']} fs={st['fs']} text={e['text'][:34]!r}")
        n += 1
        if n >= 10:
            break
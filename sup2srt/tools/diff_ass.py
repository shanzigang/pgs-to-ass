# -*- coding: utf-8 -*-
"""对比新 .ass 与 .bak_pretwoband: 确认只有双层卡相关事件改变。

提取两边 Dialogue 事件的 (start, end, text), 作为多重集比较;
把 "仅旧有" / "仅新有" 的事件按时间聚类, 检查是否都落在双层卡
时间窗 (2383s / 3595-3598s / 5381-5386s) 附近。
"""
import os
import re
from collections import Counter

WS = r"C:\Users\user\Documents\Strata\Workspace"
NEW = os.path.join(WS, "The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.ass")
OLD = os.path.join(WS, "The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.ass.bak_pretwoband")

# 双层卡时间窗 (秒), 各放宽 +-3s
TWOBAND_WINDOWS = [(2380, 2387), (3592, 3601), (5378, 5389)]


def parse_dialogues(path):
    evs = []
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            if not line.startswith("Dialogue:"):
                continue
            parts = line.rstrip("\r\n").split(",", 9)
            if len(parts) < 10:
                continue
            # parts: [Layer, Start, End, Style, Name, ML, MR, MV, Effect, Text]
            start, end, style, text = parts[1], parts[2], parts[3], parts[9]
            evs.append((start, end, style, text))
    return evs


def to_ms(t):
    h, m, s = t.split(":")
    s, cs = s.split(".")
    return ((int(h) * 3600 + int(m) * 60 + int(s)) * 1000) + int(cs) * 10


def in_window(ev):
    st = to_ms(ev[0]) / 1000.0
    return any(a - 1 <= st <= b + 1 for a, b in TWOBAND_WINDOWS)


def main():
    new = parse_dialogues(NEW)
    old = parse_dialogues(OLD)
    print(f"旧事件数: {len(old)}   新事件数: {len(new)}")

    cn = Counter((e[0], e[1], e[3]) for e in new)   # (start,end,text)
    co = Counter((e[0], e[1], e[3]) for e in old)

    only_old = list((co - cn).elements())
    only_new = list((cn - co).elements())
    print(f"仅旧有: {len(only_old)}   仅新有: {len(only_new)}")

    # 检查这些差异事件是否都落在双层卡窗口
    bad_old = [e for e in only_old if not in_window(e)]
    bad_new = [e for e in only_new if not in_window(e)]
    print(f"\n差异中不在双层卡窗口的: 仅旧 {len(bad_old)}  仅新 {len(bad_new)}")
    for e in bad_old[:20]:
        print(f"  [仅旧] {e[0]}..{e[1]} {e[3][:40]!r}")
    for e in bad_new[:20]:
        print(f"  [仅新] {e[0]}..{e[1]} {e[3][:40]!r}")

    # 样式块差异
    def styles(path):
        out = []
        with open(path, encoding="utf-8-sig") as f:
            for line in f:
                if line.startswith("Style:"):
                    out.append(line.rstrip("\r\n"))
        return out
    sn, so = styles(NEW), styles(OLD)
    print(f"\n样式数: 旧 {len(so)}  新 {len(sn)}")
    cs_n, cs_o = Counter(sn), Counter(so)
    added = list((cs_n - cs_o).elements())
    removed = list((cs_o - cs_n).elements())
    print(f"新增样式 {len(added)}, 移除样式 {len(removed)}")

    # 忽略样式名, 只比较定义 (font,size,colors,border...) 的多重集:
    # 若差异仅是重新编号, 定义多重集应只相差双层卡相关样式。
    def defs(path):
        out = []
        for line in styles(path):
            body = line.split(":", 1)[1]          # 去掉 "Style"
            fields = body.split(",")
            out.append(",".join(fields[1:]))      # 丢掉样式名
        return out
    dn, do = Counter(defs(NEW)), Counter(defs(OLD))
    d_added = list((dn - do).elements())
    d_removed = list((do - dn).elements())
    print(f"\n忽略名称后 — 定义新增 {len(d_added)}, 定义移除 {len(d_removed)}")
    print("  (这些应是双层卡矩形/文字样式 + 被替换的旧单底块样式)")
    for d in d_added[:12]:
        print(f"    + {d}")
    for d in d_removed[:12]:
        print(f"    - {d}")

    if not bad_old and not bad_new:
        print("\n结论: 所有差异都落在双层卡时间窗内 — 其余字幕未受影响。 PASS")
    else:
        print("\n结论: 存在双层卡窗口之外的改动 — 需要检查。")


if __name__ == "__main__":
    main()
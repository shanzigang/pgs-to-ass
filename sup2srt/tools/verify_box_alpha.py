"""验证半透明底色: 新旧 ASS 在同一灰底 (0x808080) 上渲染同一时刻,
对比底块区域像素值。

目标 1 — 华城市 (01:03:25.676, PGS alpha=105, 新旧文件都有底块):
  旧 BackColour AA=0x00 不透明 -> 底块像素 = 232
  新 AA = 255-105 = 150 (0x96) -> 底块 = 232*(105/255)+128*(150/255) ≈ 170.8
目标 2 — 裴先生 (01:29:41.250, PGS alpha=124, 旧文件漏检底块):
  旧: 无底块 (白色文字+黑描边, 背景 128 为主)
  新 AA = 255-124 = 131 (0x83) -> 底块 = 232*(124/255)+128*(131/255) ≈ 178.6
"""
import os
import subprocess

import numpy as np

WS = r"C:\Users\user\Documents\Strata\Workspace"
NEW = os.path.join(WS, "The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.ass")
OLD = os.path.join(WS, "The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.ass.bak_pre_alpha")
FFMPEG = r"C:\Users\user\AppData\Roaming\FFmpeg\bin\ffmpeg.exe"
W, H = 1920, 1080
TMP = os.path.join(WS, "sup2srt", "tools")


def read_lines(path):
    return open(path, "rb").read().decode("utf-8-sig").split("\r\n")


def parse_styles(lines):
    styles = {}
    for line in lines:
        if line.startswith("Style:"):
            rest = line[len("Style:"):].strip()   # 去掉 "Style:" 后的前导空格
            parts = rest.split(",")
            styles[parts[0]] = parts
    return styles


def structural_check(path):
    lines = read_lines(path)
    n_style = sum(1 for l in lines if l.startswith("Style:"))
    n_ev = sum(1 for l in lines if l.startswith("Dialogue:"))
    i_vs = lines.index("[V4+ Styles]")
    i_ev = lines.index("[Events]")
    i_first_style = min(i for i, l in enumerate(lines)
                        if l.startswith("Style:"))
    assert i_vs < i_first_style < i_ev, "节顺序错误"
    styles = parse_styles(lines)
    semi = []
    for name, p in styles.items():
        aa = int(p[6][2:4], 16)          # BackColour = &HAABBGGRR, AA=[2:4]
        if 8 < aa < 248:
            semi.append((name, p[6]))
    print(f"[结构] {os.path.basename(path)}: 样式 {n_style}, 事件 {n_ev}, "
          f"节顺序 OK, 半透明底色样式 {len(semi)}")
    return styles


def hhmmss_to_sec(t):
    h, m, s = t.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def find_events(styles, aa_hex, time_prefix):
    out = []
    for line in read_lines(NEW):
        if not line.startswith("Dialogue:"):
            continue
        parts = line.split(",", 9)
        st = styles.get(parts[3])
        if st is None:
            continue
        if st[6][2:4].upper() == aa_hex.upper() \
                and parts[1].startswith(time_prefix):
            out.append((parts[1], parts[2], parts[3], line))
    return out


def render_frame(ass_path, t_sec, out_raw):
    # 滤镜图里 ':' 是选项分隔符, 绝对路径的盘符冒号会被拆散 ->
    # 用相对工作区根目录的相对路径, 并以工作区为 cwd 运行
    rel = os.path.relpath(ass_path, WS).replace("\\", "/")
    vf = f"setpts=PTS+{t_sec}/TB,ass={rel},format=rgb24"
    cmd = [FFMPEG, "-y", "-f", "lavfi",
           "-i", f"color=c=0x808080:s={W}x{H}:d=0.5:r=10",
           "-vf", vf, "-frames:v", "1", "-f", "rawvideo", out_raw]
    r = subprocess.run(cmd, capture_output=True, cwd=WS)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode("utf-8", "replace")[-800:])


def ab_compare(styles, aa_hex, prefix, label, t_target,
               expect_new, expect_old):
    cands = find_events(styles, aa_hex, prefix)
    print(f"\n{'='*66}\n[{label}] AA={aa_hex} 前缀={prefix!r}: "
          f"{len(cands)} 个事件")
    if not cands:
        print("  未找到!")
        return
    best = min(cands, key=lambda c: abs(hhmmss_to_sec(c[0]) - t_target))
    start, end, styname, line = best
    st = styles[styname]
    t_mid = hhmmss_to_sec(start) + 0.5 * (
        hhmmss_to_sec(end) - hhmmss_to_sec(start))
    print(f"  事件 {start}->{end} style={styname} fs={st[2]} "
          f"BackColour={st[6]} BorderStyle={st[15]}")
    print(f"  渲染时刻 {t_mid:.3f}s (灰底 0x808080)")

    raw_new = os.path.join(TMP, "v_new.raw")
    raw_old = os.path.join(TMP, "v_old.raw")
    render_frame(NEW, t_mid, raw_new)
    render_frame(OLD, t_mid, raw_old)
    a = np.fromfile(raw_new, dtype=np.uint8).reshape(H, W, 3).astype(int)
    b = np.fromfile(raw_old, dtype=np.uint8).reshape(H, W, 3).astype(int)
    diff = np.abs(a - b).max(axis=2)
    mask = diff > 10
    n = int(mask.sum())
    print(f"  diff 像素: {n}")
    if n == 0:
        print("  无差异 — 异常!")
        return
    ys, xs = np.where(mask)
    print(f"  diff bbox: x[{xs.min()},{xs.max()}] y[{ys.min()},{ys.max()}]")
    for tag, arr, expect in (("新", a, expect_new), ("旧", b, expect_old)):
        g = arr[mask]
        med = np.median(g[:, 0])
        vals, cnts = np.unique(g[:, 0], return_counts=True)
        mode = vals[cnts.argmax()]
        print(f"  {tag} 文件 diff 区: 中位灰度={med:.0f} 众数={mode} "
              f"(期望 ≈{expect})")
    os.remove(raw_new)
    os.remove(raw_old)


def main():
    styles = structural_check(NEW)
    structural_check(OLD)
    # 目标 1: 华城市 — 新旧都有底块, 直接对比不透明 vs 半透明
    ab_compare(styles, "96", "1:03:2", "华城市 01:03:25.676",
               3806.09, 171, 232)
    # 目标 2: 裴先生 — 旧文件漏检底块 (白字+描边), 新文件应为半透明白板
    ab_compare(styles, "83", "1:29:4", "裴先生 01:29:41.250",
               5381.375, 179, "128(背景为主)")


if __name__ == "__main__":
    main()
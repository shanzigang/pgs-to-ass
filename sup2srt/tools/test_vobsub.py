"""test_vobsub.py — VobSub 解析器实证测试 (madmax_de 样本)。

用法: .venv\\Scripts\\python.exe tools\\test_vobsub.py [条目数]
输出: 解析诊断 + 前 N 条字幕的 ASCII 渲染 + 与 reference_de.srt 对照。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.vobsub_parser import (  # noqa: E402
    _assemble_spus, parse_idx, render_spu,
)

IDX = os.path.join(ROOT, "dist_test", "vobsub", "madmax_de.idx")
SUB = os.path.join(ROOT, "dist_test", "vobsub", "madmax_de.sub")
REF = os.path.join(ROOT, "dist_test", "vobsub", "reference_de.srt")


def fmt_ms(ms):
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def ascii_art(img, width=110):
    """灰度图 -> 终端 ASCII (黑字白底: 暗像素显示为 #)。"""
    h, w = img.shape
    # 内容裁剪已在 render 里做过; 这里按宽度缩放
    step_x = max(1, w // width)
    step_y = max(1, step_x // 2)  # 字符高宽比 ~2:1
    chars = " .:-=+*#%@"
    lines = []
    for y in range(0, h, step_y):
        row = []
        for x in range(0, w, step_x):
            block = img[y:y + step_y, x:x + step_x]
            v = int(block.mean())
            # 白底(255) -> 空格, 黑字(0) -> #
            row.append(chars[min(9, (255 - v) * 10 // 256)])
        lines.append("".join(row))
    return "\n".join(lines)


def load_ref(path, limit=6):
    if not os.path.isfile(path):
        return []
    with open(path, "r", encoding="utf-8-sig") as f:
        content = f.read()
    import re
    blocks = re.split(r"\n\s*\n", content.strip())
    out = []
    for b in blocks:
        lines = [l for l in b.strip().splitlines() if l.strip()]
        # 兼容带序号行的 SRT: 找到含 "-->" 的行作为时间轴
        ti = next((i for i, l in enumerate(lines) if "-->" in l), None)
        if ti is None:
            continue
        try:
            s, e = lines[ti].split(" --> ")
            out.append((fmt_ms_ref(s.strip()), fmt_ms_ref(e.strip()),
                        " ".join(lines[ti + 1:])))
        except Exception:
            pass
    return out[:limit]


def fmt_ms_ref(s):
    h, m, rest = s.split(":")
    sec, ms = rest.replace(".", ",").split(",")
    return ((int(h) * 60 + int(m)) * 60 + int(sec)) * 1000 + int(ms)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    n_show = int(args[0]) if args else 4
    ocr_n = 0
    if "--ocr" in sys.argv:
        i = sys.argv.index("--ocr")
        ocr_n = int(sys.argv[i + 1]) if i + 1 < len(sys.argv) else 8

    entries, palette, size = parse_idx(IDX)
    print(f"idx: {len(entries)} 条, size={size}, palette={'有' if palette else '无'}")
    for e in entries[:3]:
        print(f"  {fmt_ms(e.start_ms)}  filepos={e.filepos:#x}" if e.filepos is not None
              else f"  {fmt_ms(e.start_ms)}")

    with open(SUB, "rb") as f:
        sub = f.read()
    print(f"sub: {len(sub):,} 字节")

    timed = _assemble_spus(sub, entries, print)
    print(f"组装出 {len(timed)} 条 SPU")
    if not timed:
        print("!! 无结果")
        return 1

    ok_delay = sum(1 for _s, spu in timed if spu.delay_ms)
    print(f"含 StopDisplay 时长: {ok_delay}/{len(timed)}")

    ref = load_ref(REF)
    print(f"\n参考 SRT 前 {len(ref)} 条: ")
    for s, e, t in ref:
        print(f"  [{fmt_ms(s)} --> {fmt_ms(e)}] {t}")

    for i, (start_ms, spu) in enumerate(timed[:n_show]):
        print(f"\n=== SPU #{i + 1}  start={fmt_ms(start_ms)}  "
              f"size={spu.size} ctrl={spu.control_start} delay={spu.delay_ms}ms  "
              f"area=({spu.start_col},{spu.start_row})-({spu.end_col},{spu.end_row})  "
              f"addr=({spu.addr_top},{spu.addr_bottom})  "
              f"pmap={spu.palette_map} alpha={spu.alpha} pts={spu.pts}")
        img = render_spu(spu, palette)
        if img is None:
            print("  渲染: None")
            continue
        print(f"  渲染: {img.shape[1]}x{img.shape[0]}")
        print(ascii_art(img))

    # 时长分布抽查
    durs = [spu.delay_ms for _s, spu in timed if spu.delay_ms]
    if durs:
        durs.sort()
        print(f"\ndelay 分布: min={durs[0]} p50={durs[len(durs)//2]} max={durs[-1]}")

    # OCR 端到端验证
    if ocr_n:
        print(f"\n===== OCR 端到端验证 (前 {ocr_n} 条) =====")
        from src.ocr_engine import OcrEngine
        eng = OcrEngine(log=print)
        for i, (start_ms, spu) in enumerate(timed[:ocr_n]):
            img = render_spu(spu, palette)
            if img is None:
                print(f"#{i + 1} [{fmt_ms(start_ms)}] 渲染失败")
                continue
            text, score = eng.recognize(img)
            reftxt = ref[i][2] if i < len(ref) else "(无参考)"
            print(f"#{i + 1} [{fmt_ms(start_ms)}] score={score:.2f}")
            print(f"    OCR: {text!r}")
            print(f"    参考: {reftxt!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())